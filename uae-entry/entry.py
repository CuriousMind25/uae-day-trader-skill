#!/usr/bin/env python3
"""Entry timer: has a completed 5-minute bar closed above the level?
Default level is the 10:00-10:15 GST opening-range high. Calls WAITING,
TRIGGERED or EXPIRED. It never places an order."""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def evaluate(bars, level, now, cfg):
    today = now.date()
    day_bars = uc.bars_by_day(bars).get(today, [])
    completed = [b for b in day_bars if b["ts"] + 300 <= now.timestamp()]
    if level is None:
        rng = uc.opening_range(completed, minutes=15)
        if not rng:
            return {"status": "WAITING", "reason": "opening range not formed yet",
                    "level": None}
        level = rng["high"]
    t = now.time()
    if t > uc.parse_hhmm(cfg["no_entries_after"]):
        return {"status": "EXPIRED", "level": level,
                "reason": f"past your no-entries-after time {cfg['no_entries_after']} GST"}
    after_or = [b for b in completed
                if dt.datetime.fromtimestamp(b["ts"], uc.GST).time() >= dt.time(10, 15)]
    for bar in after_or:
        if bar["c"] > level:
            when = dt.datetime.fromtimestamp(bar["ts"], uc.GST)
            return {"status": "TRIGGERED", "level": level, "close": bar["c"],
                    "reason": f"5m bar closing {when:%H:%M} GST closed at "
                              f"{bar['c']} above {level}"}
    last = completed[-1]["c"] if completed else None
    return {"status": "WAITING", "level": level, "close": last,
            "reason": f"no completed 5m close above {level} yet (last {last})"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbol", help="DFM:EMAAR or ADX:FAB")
    ap.add_argument("--level", type=float, help="trigger level (default: OR high)")
    ap.add_argument("--config")
    ap.add_argument("--now")
    ap.add_argument("--offline", help="bars JSON fixture, no network")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    cfg = uc.load_config(args.config)
    now = uc.parse_now(args.now)
    symbol = uc.normalize_symbol(args.symbol)
    bars = uc.fetch_bars(symbol, "5", bars=120, offline=args.offline)
    result = evaluate(bars, args.level, now, cfg)
    result["symbol"] = symbol
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{symbol}: {result['status']} - {result['reason']}")
        if result["status"] == "TRIGGERED":
            print("Next: /uae-exit for stop/target, then /uae-budget and "
                  "/uae-risk before any ticket.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
