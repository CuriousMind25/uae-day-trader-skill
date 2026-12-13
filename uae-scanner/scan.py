#!/usr/bin/env python3
"""UAE chart scanner (DFM + ADX) on free unofficial TradingView data.

daily:    pre-market scan of daily closes (breakout, flag, reclaim, oversold)
intraday: opening-range breakout scan on 5-minute bars (10:00-10:15 GST range)

A scan is a list of charts matching a rule, not a list of stocks to buy.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def universe_rows(limit, offline=None):
    rows = uc.scanner_query(limit=limit, offline=offline)
    # keep listed equities on the two exchanges; drop index/derivative rows
    return [r for r in rows if r.get("exchange") in uc.EXCHANGES and r.get("close")]


def liquid(row, cfg):
    price = row.get("close") or 0
    turnover = price * (row.get("volume") or 0)
    return price >= cfg["min_price_aed"] and turnover >= cfg["min_turnover_aed"]


def scan_daily(args, cfg):
    if args.symbols:
        symbols = [uc.normalize_symbol(s) for s in args.symbols.split(",")]
        rows = uc.scanner_query(tickers=symbols, offline=args.offline_scanner)
    else:
        rows = universe_rows(args.limit, offline=args.offline_scanner)
    hits, scanned, fetched = [], 0, 0
    for row in rows:
        if not args.symbols and not liquid(row, cfg):
            continue
        scanned += 1
        bars = uc.fetch_bars(row["symbol"], "1D", bars=90,
                             offline=args.offline_bars)
        if bars:
            fetched += 1
        setups = uc.daily_setups(bars)
        if setups:
            hits.append({"symbol": row["symbol"], "name": row.get("description"),
                         "close": row.get("close"), "change_pct": row.get("change"),
                         "volume": row.get("volume"), "setups": setups,
                         "prev_close": bars[-2]["c"] if len(bars) > 1 else None})
        if not args.offline_bars:
            time.sleep(args.pause)
    return hits, scanned, fetched, len(rows)


def scan_intraday(args, cfg):
    if args.symbols:
        symbols = [uc.normalize_symbol(s) for s in args.symbols.split(",")]
        rows = uc.scanner_query(tickers=symbols, offline=args.offline_scanner)
    else:
        rows = universe_rows(args.limit, offline=args.offline_scanner)
    today = uc.parse_now(args.now).date()
    hits, scanned, fetched = [], 0, 0
    for row in rows:
        if not args.symbols and not liquid(row, cfg):
            continue
        scanned += 1
        bars = uc.fetch_bars(row["symbol"], "5", bars=120,
                             offline=args.offline_bars)
        if bars:
            fetched += 1
        day_bars = uc.bars_by_day(bars).get(today, [])
        # completed bars only: drop a bar that started <5 min ago
        now = uc.parse_now(args.now)
        day_bars = [b for b in day_bars if b["ts"] + 300 <= now.timestamp()]
        rng = uc.opening_range(day_bars, minutes=15)
        if not rng or len(day_bars) < 4:
            continue
        last = day_bars[-1]
        if last["c"] > rng["high"]:
            hits.append({"symbol": row["symbol"], "name": row.get("description"),
                         "close": last["c"], "change_pct": row.get("change"),
                         "volume": row.get("volume"),
                         "setups": [{"setup": "opening-range breakout (10:00-10:15)",
                                     "level": rng["high"]}],
                         "or_low": rng["low"]})
        if not args.offline_bars:
            time.sleep(args.pause)
    return hits, scanned, fetched, len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["daily", "intraday"])
    ap.add_argument("--symbols", help="comma list, e.g. DFM:EMAAR,ADX:FAB")
    ap.add_argument("--limit", type=int, default=60,
                    help="universe slice by volume (default 60 most active)")
    ap.add_argument("--config")
    ap.add_argument("--now", help="'YYYY-MM-DD HH:MM' GST, for testing")
    ap.add_argument("--pause", type=float, default=0.3,
                    help="seconds between bar fetches (be polite)")
    ap.add_argument("--offline-scanner", help="scanner JSON fixture, no network")
    ap.add_argument("--offline-bars", help="bars JSON fixture, no network")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    cfg = uc.load_config(args.config)
    now = uc.parse_now(args.now)
    phase, trading = uc.session_phase(now)
    fn = scan_daily if args.mode == "daily" else scan_intraday
    hits, scanned, fetched, universe = fn(args, cfg)
    if args.json:
        print(json.dumps({"mode": args.mode, "hits": hits}, indent=2))
    else:
        print(f"{args.mode.capitalize()} scan, {now:%a %Y-%m-%d %H:%M} GST "
              f"({phase}; TradingView free data, unofficial, can lag).")
        print(f"Universe rows {universe}, passed liquidity filter {scanned}, "
              f"charts fetched {fetched}.")
        if not hits:
            print("No setups.")
        for hit in hits:
            setups = "; ".join(f"{s['setup']} @ {s['level']}" for s in hit["setups"])
            print(f"  {hit['symbol']:<16} {hit['close']:>9} AED  "
                  f"{(hit['change_pct'] or 0):+.2f}%  {setups}")
        print("A scan is a list of charts that match a rule, not a list of "
              "stocks to buy. Next: pick one chart, then /uae-news SYMBOL.")
    if not args.no_write:
        uc.write_json(uc.state_path("watchlist.json"),
                      {"generated": now.isoformat(), "mode": args.mode,
                       "hits": hits})
        print("Wrote trader-ae/watchlist.json")
    return 0 if hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
