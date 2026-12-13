#!/usr/bin/env python3
"""Fundamentals snapshot for UAE symbols from TradingView scanner fields
(TTM revenue, net income, EPS, P/E, dividend yield, market cap).
Honest limit: this is a trailing-twelve-month snapshot, not quarterly
XBRL results. For official financials use DFM efsah / ADX disclosures.
Snapshots are saved to trader-ae/metrics.json so changes can be diffed."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc

COLUMNS = ["name", "description", "exchange", "close", "sector",
           "market_cap_basic", "price_earnings_ttm", "dividends_yield_current",
           "total_revenue_ttm", "net_income_ttm",
           "earnings_per_share_diluted_ttm", "price_52_week_high",
           "price_52_week_low", "RSI", "SMA20", "SMA50"]


def fmt_big(value):
    if value is None:
        return "-"
    for unit, scale in (("bn", 1e9), ("m", 1e6), ("k", 1e3)):
        if abs(value) >= scale:
            return f"AED {value/scale:,.2f}{unit}"
    return f"AED {value:,.0f}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbols", nargs="+")
    ap.add_argument("--offline", help="scanner JSON fixture, no network")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)
    symbols = [uc.normalize_symbol(s) for s in args.symbols]
    rows = uc.scanner_query(columns=COLUMNS, tickers=symbols,
                            offline=args.offline)
    previous = uc.read_json(uc.state_path("metrics.json"), {})
    snapshot = dict(previous)
    for row in rows:
        symbol = row["symbol"]
        print(f"\n{symbol} - {row.get('description')} ({row.get('sector')})")
        print(f"  Price {row.get('close')} AED | market cap "
              f"{fmt_big(row.get('market_cap_basic'))} | P/E (TTM) "
              f"{row.get('price_earnings_ttm') and round(row['price_earnings_ttm'], 2)} | "
              f"dividend yield {row.get('dividends_yield_current') and round(row['dividends_yield_current'], 2)}%")
        print(f"  Revenue TTM {fmt_big(row.get('total_revenue_ttm'))} | "
              f"net income TTM {fmt_big(row.get('net_income_ttm'))} | "
              f"EPS diluted TTM {row.get('earnings_per_share_diluted_ttm')}")
        print(f"  52w {row.get('price_52_week_low')} - {row.get('price_52_week_high')} | "
              f"RSI {row.get('RSI') and round(row['RSI'], 1)} | "
              f"SMA20 {row.get('SMA20') and round(row['SMA20'], 3)} | "
              f"SMA50 {row.get('SMA50') and round(row['SMA50'], 3)}")
        old = previous.get(symbol)
        if old and old.get("net_income_ttm") and row.get("net_income_ttm"):
            change = (row["net_income_ttm"] / old["net_income_ttm"] - 1) * 100
            print(f"  Net income TTM vs your last snapshot: {change:+.1f}%")
        snapshot[symbol] = {k: row.get(k) for k in COLUMNS}
    print("\nTTM snapshot from unofficial free data; confirm results on the "
          "official DFM/ADX disclosure pages before relying on them.")
    if not args.no_write:
        uc.write_json(uc.state_path("metrics.json"), snapshot)
        print("Saved snapshot to trader-ae/metrics.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
