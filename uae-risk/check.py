#!/usr/bin/env python3
"""Risk gate: PASS or BLOCK with every reason listed. Checks session
clock, entry window, order caps, max loss incl. charges, reward:risk,
daily trade/loss limits, blocked list and today's price limits."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbol", nargs="?")
    ap.add_argument("--shares", type=int)
    ap.add_argument("--entry", type=float)
    ap.add_argument("--stop", type=float)
    ap.add_argument("--target", type=float)
    ap.add_argument("--side", default="buy")
    ap.add_argument("--prev-close", type=float)
    ap.add_argument("--order", action="store_true",
                    help="check trader-ae/orders.json")
    ap.add_argument("--config")
    ap.add_argument("--now")
    args = ap.parse_args(argv)
    cfg = uc.load_config(args.config)
    if args.order:
        order = uc.read_json(uc.state_path("orders.json"))
        if not order:
            ap.error("no trader-ae/orders.json; run uae-budget first")
    else:
        if not args.symbol:
            ap.error("give a symbol or --order")
        order = {"symbol": uc.normalize_symbol(args.symbol), "side": args.side,
                 "shares": args.shares, "entry": args.entry,
                 "stop": args.stop, "target": args.target}
    portfolio = uc.read_json(uc.state_path("portfolio.json"), {"trades": []})
    passed, reasons = uc.risk_check(order, cfg, now=uc.parse_now(args.now),
                                    portfolio=portfolio,
                                    prev_close=args.prev_close)
    if passed:
        print(f"PASS: {order['shares']} x {order['symbol']} fits your rules. "
              "A pass means the trade is sized safely, not that it will win.")
        return 0
    print("BLOCK:")
    for reason in reasons:
        print(f"  - {reason}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
