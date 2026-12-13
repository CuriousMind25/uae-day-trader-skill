#!/usr/bin/env python3
"""UAE disclosure watcher (the local equivalent of an insiders tracker).

Honest limit: there is no free structured feed of DFM/ADX disclosures or
insider trades that this pack can rely on, so this tool searches Google
News RSS for disclosure-type headlines (results, dividends, board
meetings, capital actions) and classifies them. Treat every hit as a
pointer to verify on the official pages: DFM efsah (dfm.ae) and ADX
disclosures (adx.ae). Nothing here is the disclosure itself."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("symbols", nargs="*", help="e.g. DFM:EMAAR ADX:FAB")
    ap.add_argument("--watchlist", action="store_true")
    ap.add_argument("--limit", type=int, default=8)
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
    for symbol in symbols:
        name = names.get(symbol, symbol.split(":")[-1])
        query = (f'"{name}" (disclosure OR results OR dividend OR '
                 f'"board" OR "general assembly")')
        items = uc.google_news(query, limit=args.limit, offline=args.offline)
        print(f"\n{symbol} ({name}) - disclosure-type headlines")
        if not items:
            print("  (none found; check the official disclosure page)")
        for item in items:
            label = uc.classify_disclosure(item["title"])
            print(f"  [{label}] {item['title']}")
            print(f"      {item['source']} | {item['published']}")
    print("\nVerify on DFM efsah / ADX disclosures before acting. "
          "Headlines lag and sometimes misstate the filing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
