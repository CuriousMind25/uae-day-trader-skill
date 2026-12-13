#!/usr/bin/env python3
"""Position sizing in AED: shares limited by budget, position cap, order
cap and max loss per trade including DFM/ADX charges and VAT.
Writes trader-ae/orders.json. Example config defaults are examples only."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbol")
    ap.add_argument("--entry", type=float)
    ap.add_argument("--stop", type=float)
    ap.add_argument("--target", type=float)
    ap.add_argument("--plan", action="store_true",
                    help="take entry/stop/target from trader-ae/plan.json")
    ap.add_argument("--config")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)
    cfg = uc.load_config(args.config)
    symbol = uc.normalize_symbol(args.symbol)
    entry, stop, target = args.entry, args.stop, args.target
    if args.plan:
        plan = uc.read_json(uc.state_path("plan.json"))
        if not plan:
            ap.error("no trader-ae/plan.json; run uae-exit first")
        entry, stop, target = plan["entry"], plan["stop"], plan["target"]
    if not entry or not stop:
        ap.error("--entry and --stop are required (or --plan)")
    exchange, _ = uc.split_symbol(symbol)
    result = uc.size_position(entry, stop, target, exchange, cfg)
    order = {"symbol": symbol, "side": "buy", "entry": entry, "stop": stop,
             "target": target, **result, "paper": cfg["paper"]}
    print(json.dumps(order, indent=2))
    if result["shares"] == 0:
        print("Zero shares: the trade does not fit your limits. That is the "
              "system working, not a problem to fix by raising limits mid-day.")
    else:
        print(f"{result['shares']} shares of {symbol} = "
              f"{uc.fmt_aed(result['value_aed'])}, max loss "
              f"{uc.fmt_aed(result['max_loss_aed'])} incl. charges "
              f"(binding limit: {result['binding_limit']}).")
    if not args.no_write:
        uc.write_json(uc.state_path("orders.json"), order)
        print("Wrote trader-ae/orders.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
