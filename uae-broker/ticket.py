#!/usr/bin/env python3
"""Order ticket preparation and simulated paper fills ONLY.

This pack has no broker connection and never will ask for credentials.
It prints a plain ticket you can type into your own broker app, and can
record a simulated paper fill in trader-ae/portfolio.json after you
explicitly confirm that exact ticket."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def ticket_text(order, cfg):
    exchange, sym = uc.split_symbol(order["symbol"])
    value = order["shares"] * order["entry"]
    one_side = uc.charges_aed(value, exchange, cfg)
    lines = [
        "=" * 52,
        f"ORDER TICKET ({'PAPER' if cfg['paper'] else 'MANUAL ENTRY ONLY'})",
        "=" * 52,
        f"  {order.get('side', 'buy').upper()} {order['shares']} x {sym} ({exchange})",
        f"  Limit price : {order['entry']:.3f} AED",
        f"  Stop-loss   : {order['stop']:.3f} AED",
        f"  Target      : {order['target']:.3f} AED" if order.get("target") else "  Target      : -",
        f"  Order value : {uc.fmt_aed(value)}",
        f"  Est. charges: {uc.fmt_aed(one_side)} one side incl. VAT",
        f"  Flat by     : {cfg['flat_by']} GST (pre-close auction 14:45)",
        "  Settlement  : T+2. Selling the same day is allowed for shares",
        "                you bought today; unsettled-sale rules vary by",
        "                broker, confirm yours before relying on it.",
        "=" * 52,
        "No order has been sent anywhere. Place it yourself in your",
        "broker app only if you decide to, after uae-risk says PASS.",
    ]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--confirm-paper", action="store_true",
                    help="record a simulated paper fill for this exact ticket")
    ap.add_argument("--exit-price", type=float,
                    help="with --confirm-paper: close the paper trade at this price")
    ap.add_argument("--config")
    ap.add_argument("--now")
    args = ap.parse_args(argv)
    cfg = uc.load_config(args.config)
    order = uc.read_json(uc.state_path("orders.json"))
    if not order:
        ap.error("no trader-ae/orders.json; run uae-exit and uae-budget first")
    print(ticket_text(order, cfg))
    if args.confirm_paper:
        if not cfg["paper"]:
            print("\nRefusing: config paper=false, but this tool has no broker "
                  "connection. It can only simulate paper fills.")
            return 1
        now = uc.parse_now(args.now)
        portfolio = uc.read_json(uc.state_path("portfolio.json"),
                                 {"trades": [], "open": []})
        exchange, _ = uc.split_symbol(order["symbol"])
        if args.exit_price:
            pnl = (order["shares"] * (args.exit_price - order["entry"])
                   - uc.round_trip_charges_aed(order["shares"] * order["entry"],
                                                order["shares"] * args.exit_price,
                                                exchange, cfg))
            portfolio["trades"].append({
                "date": now.date().isoformat(), "symbol": order["symbol"],
                "shares": order["shares"], "entry": order["entry"],
                "exit": args.exit_price, "pnl_aed": round(pnl, 2),
                "paper": True})
            print(f"\nPaper trade closed: PnL {uc.fmt_aed(pnl)} after charges.")
        else:
            portfolio["open"].append({
                "date": now.date().isoformat(), "symbol": order["symbol"],
                "shares": order["shares"], "entry": order["entry"],
                "stop": order["stop"], "target": order.get("target"),
                "paper": True})
            print("\nPaper fill recorded in trader-ae/portfolio.json.")
        uc.write_json(uc.state_path("portfolio.json"), portfolio)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
