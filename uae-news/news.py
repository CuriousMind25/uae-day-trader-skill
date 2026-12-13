#!/usr/bin/env python3
"""Headlines for UAE symbols via Google News RSS (English, UAE edition).
Unofficial aggregation; always confirm material news on the exchange
disclosure pages (DFM efsah / ADX disclosures) before acting."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbols", nargs="*", help="e.g. DFM:EMAAR ADX:FAB")
    ap.add_argument("--watchlist", action="store_true",
                    help="use symbols from trader-ae/watchlist.json")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--offline", help="RSS XML fixture, no network")
    args = ap.parse_args(argv)
    symbols = [uc.normalize_symbol(s) for s in args.symbols]
    if args.watchlist:
        wl = uc.read_json(uc.state_path("watchlist.json"), {"hits": []})
        symbols += [h["symbol"] for h in wl.get("hits", [])]
    if not symbols:
        ap.error("give symbols or --watchlist")
    names = {}
    if not args.offline:
        try:
            for row in uc.scanner_query(tickers=symbols):
                names[row["symbol"]] = row.get("description") or row["symbol"]
        except Exception:
            pass
    seen = set()
    for symbol in symbols:
        name = names.get(symbol, symbol.split(":")[-1])
        query = f'"{name}" OR {symbol.split(":")[-1]} DFM ADX shares'
        items = uc.google_news(query, limit=args.limit, offline=args.offline)
        print(f"\n{symbol} ({name})")
        shown = 0
        for item in items:
            if item["title"] in seen:
                continue
            seen.add(item["title"])
            shown += 1
            print(f"  - {item['title']}")
            print(f"    {item['source']} | {item['published']}")
        if not shown:
            print("  (no fresh headlines found)")
    print("\nHeadlines are context, not a signal. Confirm anything material "
          "on the official DFM/ADX disclosure pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
