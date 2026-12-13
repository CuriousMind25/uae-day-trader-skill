#!/usr/bin/env python3
"""Price alerts for open UAE paper trades: stop, target, flat-by time,
10:00 GST bell and near-limit moves. Rings once per alert (state kept in
trader-ae/alerts-state.json) and writes trader-ae/prices.json.
Run it on a schedule during the session; it does not stream."""
import argparse
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def evaluate(open_trades, prices, now, cfg, fired):
    """prices: {symbol: {close, prev_close}}. Returns (alerts, fired)."""
    alerts = []
    t = now.time()
    for trade in open_trades:
        symbol = trade["symbol"]
        quote = prices.get(symbol, {})
        close = quote.get("close")
        checks = []
        if close is not None and trade.get("stop") and close <= trade["stop"]:
            checks.append(("stop", f"{symbol} at {close} is at/below stop {trade['stop']}"))
        if close is not None and trade.get("target") and close >= trade["target"]:
            checks.append(("target", f"{symbol} at {close} reached target {trade['target']}"))
        if t >= uc.parse_hhmm(cfg["flat_by"]):
            checks.append(("flat_by", f"flat-by time {cfg['flat_by']} GST reached; "
                                      f"close {symbol} before the 14:45 pre-close auction"))
        prev = quote.get("prev_close")
        if close is not None and prev:
            down, up = uc.price_limits(prev, cfg)
            if close >= up * 0.99:
                checks.append(("limit_up", f"{symbol} near limit-up {up:.3f}"))
            if close <= down * 1.01:
                checks.append(("limit_down", f"{symbol} near limit-down {down:.3f}; "
                                             "exits may not execute if it locks"))
        for kind, message in checks:
            key = f"{now.date().isoformat()}:{symbol}:{kind}"
            if key not in fired:
                fired.append(key)
                alerts.append(message)
    if t >= dt.time(10, 0):
        key = f"{now.date().isoformat()}:bell"
        if key not in fired:
            fired.append(key)
            alerts.append("10:00 GST bell: continuous trading is open "
                          "(opening range forms until 10:15).")
    return alerts, fired


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config")
    ap.add_argument("--now")
    ap.add_argument("--offline", help="scanner JSON fixture, no network")
    args = ap.parse_args(argv)
    cfg = uc.load_config(args.config)
    now = uc.parse_now(args.now)
    portfolio = uc.read_json(uc.state_path("portfolio.json"), {"open": []})
    open_trades = portfolio.get("open", [])
    prices = {}
    if open_trades:
        rows = uc.scanner_query(tickers=[t["symbol"] for t in open_trades],
                                offline=args.offline)
        for row in rows:
            prev = None
            if row.get("close") is not None and row.get("change") is not None:
                prev = row["close"] / (1 + row["change"] / 100.0)
            prices[row["symbol"]] = {"close": row.get("close"), "prev_close": prev}
    state = uc.read_json(uc.state_path("alerts-state.json"), {"fired": []})
    alerts, fired = evaluate(open_trades, prices, now, cfg, state["fired"])
    uc.write_json(uc.state_path("alerts-state.json"), {"fired": fired})
    uc.write_json(uc.state_path("prices.json"),
                  {"generated": now.isoformat(), "prices": prices})
    if alerts:
        for alert in alerts:
            print(f"ALERT: {alert}")
    else:
        phase, _ = uc.session_phase(now)
        print(f"No alerts ({phase}, {now:%H:%M} GST, "
              f"{len(open_trades)} open paper trades).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
