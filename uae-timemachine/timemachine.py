#!/usr/bin/env python3
"""Time Machine: replay the opening-range breakout rule on the stock's own
recent 5-minute bars, day by day, gross and net of DFM/ADX charges, then
bootstrap the outcomes 10,000 times. Honest odds before risking a dirham.
Past replay is not a promise; UAE names can gap to the price limit."""
import argparse
import datetime as dt
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def replay_day(day_bars, exchange, cfg, rr=2.0, shares=100):
    """ORB long: enter at first completed 5m close above the 10:00-10:15
    high (from 10:15), stop at range low, target rr x risk, flat at the
    14:40 bar close. Returns trade dict or None."""
    completed = sorted(day_bars, key=lambda b: b["ts"])
    rng = uc.opening_range(completed, minutes=15)
    if not rng or rng["high"] <= rng["low"]:
        return None
    entry = stop = None
    for bar in completed:
        t = dt.datetime.fromtimestamp(bar["ts"], uc.GST).time()
        if t < dt.time(10, 15):
            continue
        if entry is None:
            if bar["c"] > rng["high"]:
                entry = bar["c"]
                stop = rng["low"]
                target = entry + rr * (entry - stop)
            continue
        if bar["l"] <= stop:
            exit_price, why = stop, "stop"
            break
        if bar["h"] >= target:
            exit_price, why = target, "target"
            break
        if t >= uc.parse_hhmm(cfg["flat_by"]):
            exit_price, why = bar["c"], "flat-by"
            break
    else:
        return None
    if entry is None:
        return None
    gross = shares * (exit_price - entry)
    charges = uc.round_trip_charges_aed(shares * entry, shares * exit_price,
                                        exchange, cfg)
    return {"entry": entry, "stop": stop, "target": round(target, 3),
            "exit": exit_price, "exit_reason": why, "shares": shares,
            "gross_aed": round(gross, 2), "charges_aed": round(charges, 2),
            "net_aed": round(gross - charges, 2)}


def bootstrap(net_outcomes, runs=10000, trades_per_run=20, seed=42):
    if not net_outcomes:
        return None
    rng = random.Random(seed)
    totals = []
    for _ in range(runs):
        totals.append(sum(rng.choice(net_outcomes) for _ in range(trades_per_run)))
    totals.sort()
    return {"runs": runs, "trades_per_run": trades_per_run,
            "median_aed": round(totals[len(totals) // 2], 2),
            "p10_aed": round(totals[len(totals) // 10], 2),
            "p90_aed": round(totals[9 * len(totals) // 10], 2),
            "pct_profitable": round(100.0 * sum(1 for t in totals if t > 0) / runs, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbol")
    ap.add_argument("--rr", type=float, default=2.0)
    ap.add_argument("--shares", type=int, default=500, help="position size for replay (default 500; DFM fixed fee punishes tiny sizes)")
    ap.add_argument("--bars", type=int, default=1500,
                    help="5m bars of history (~26 sessions at 1500)")
    ap.add_argument("--config")
    ap.add_argument("--offline", help="5m bars JSON fixture, no network")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)
    cfg = uc.load_config(args.config)
    symbol = uc.normalize_symbol(args.symbol)
    exchange, _ = uc.split_symbol(symbol)
    bars = uc.fetch_bars(symbol, "5", bars=args.bars, offline=args.offline)
    days = uc.bars_by_day(bars)
    trades = []
    for day in sorted(days):
        if not uc.is_trading_day(day):
            continue
        trade = replay_day(days[day], exchange, cfg, args.rr, args.shares)
        if trade:
            trade["date"] = day.isoformat()
            trades.append(trade)
    nets = [t["net_aed"] for t in trades]
    summary = {
        "symbol": symbol, "rule": "opening-range breakout (10:00-10:15 GST)",
        "sessions_replayed": len(days), "trades": len(trades),
        "win_rate_pct": round(100.0 * sum(1 for n in nets if n > 0) / len(nets), 1) if nets else None,
        "total_net_aed": round(sum(nets), 2),
        "total_charges_aed": round(sum(t["charges_aed"] for t in trades), 2),
        "bootstrap": bootstrap(nets),
        "trades_detail": trades,
    }
    print(json.dumps({k: v for k, v in summary.items() if k != "trades_detail"},
                     indent=2))
    if trades:
        print(f"\n{len(trades)} ORB trades in {len(days)} sessions at "
              f"{args.shares} shares: net {uc.fmt_aed(summary['total_net_aed'])} "
              f"after {uc.fmt_aed(summary['total_charges_aed'])} of charges.")
    else:
        print("\nThe rule never triggered in the replayed sessions. "
              "No trades is also an answer.")
    print("Replay uses free unofficial bars and assumes fills at bar prices; "
          "real fills, spreads and limit-locks will differ.")
    if not args.no_write:
        uc.write_json(uc.state_path("timemachine.json"), summary)
        print("Wrote trader-ae/timemachine.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
