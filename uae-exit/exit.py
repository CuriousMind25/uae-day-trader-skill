#!/usr/bin/env python3
"""Exit planner: set stop and target BEFORE entry, rounded to the
exchange tick size and checked against today's price limits.
Writes trader-ae/plan.json."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def plan(symbol, entry, stop=None, target=None, atr_mult=1.0, rr=2.0,
         bars=None, prev_close=None, cfg=None):
    cfg = cfg or uc.DEFAULT_CONFIG
    exchange, _ = uc.split_symbol(symbol)
    notes = []
    if stop is None:
        a = uc.atr(bars or [], 14)
        if not a:
            raise ValueError("no --stop given and not enough bars for ATR; pass --stop")
        stop = entry - atr_mult * a
        notes.append(f"stop from {atr_mult}x ATR14 ({a:.3f})")
    if target is None:
        target = entry + rr * (entry - stop)
        notes.append(f"target at {rr}:1 reward:risk before charges")
    stop = uc.round_to_tick(stop, exchange, "down")
    target = uc.round_to_tick(target, exchange, "up")
    entry = uc.round_to_tick(entry, exchange, "nearest")
    if prev_close:
        down, up = uc.price_limits(prev_close, cfg)
        if stop < down:
            notes.append(f"WARNING stop {stop} is below today's limit-down "
                         f"{down:.3f}; it cannot execute if the stock locks there")
        if target > up:
            notes.append(f"WARNING target {target} is above today's limit-up "
                         f"{up:.3f}; unreachable today")
    return {"symbol": symbol, "entry": entry, "stop": stop, "target": target,
            "tick": uc.tick_size(entry, exchange),
            "flat_by": cfg["flat_by"], "notes": notes}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbol")
    ap.add_argument("--entry", type=float, required=True)
    ap.add_argument("--stop", type=float)
    ap.add_argument("--target", type=float)
    ap.add_argument("--atr-mult", type=float, default=1.0)
    ap.add_argument("--rr", type=float, default=2.0)
    ap.add_argument("--prev-close", type=float)
    ap.add_argument("--config")
    ap.add_argument("--offline", help="daily bars JSON fixture, no network")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)
    cfg = uc.load_config(args.config)
    symbol = uc.normalize_symbol(args.symbol)
    bars = None
    if args.stop is None:
        bars = uc.fetch_bars(symbol, "1D", bars=60, offline=args.offline)
    result = plan(symbol, args.entry, args.stop, args.target,
                  args.atr_mult, args.rr, bars, args.prev_close, cfg)
    print(json.dumps(result, indent=2))
    print(f"Plan: buy {symbol} near {result['entry']}, stop {result['stop']}, "
          f"target {result['target']}, flat by {result['flat_by']} GST "
          f"(before the 14:45 pre-close auction).")
    if not args.no_write:
        uc.write_json(uc.state_path("plan.json"), result)
        print("Wrote trader-ae/plan.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
