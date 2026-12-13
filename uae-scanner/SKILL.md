---
name: uae-scanner
description: >-
  Chart scanner for UAE stocks (DFM and ADX). Scans the most active listed equities for opening-range breakouts on 5-minute bars (10:00-10:15 GST range) and daily setups (20-day closing-high breakout, bull flag, reclaimed 20-day average, oversold, oversold bounce), filters by price and traded value, flags nothing as a buy, and writes trader-ae/watchlist.json for uae-news and uae-entry. Free unofficial TradingView data. Use when the user says scan DFM, scan ADX, scan the UAE market, find setups, what is breaking out, opening range breakouts, pre-market scan, build my watchlist, or at the start of a UAE trading day before /uae-news.
---

# UAE Scanner

```bash
python3 ${CLAUDE_SKILL_DIR}/scan.py daily                 # pre-market, daily closes
python3 ${CLAUDE_SKILL_DIR}/scan.py intraday              # ORB scan, needs session bars
python3 ${CLAUDE_SKILL_DIR}/scan.py daily --symbols DFM:EMAAR,ADX:FAB --no-write
python3 ${CLAUDE_SKILL_DIR}/scan.py daily --limit 100     # wider universe slice
```

- Universe is the most active DFM/ADX names from the TradingView UAE
  scanner (about 190 rows incl. ETFs/funds), filtered by
  `min_price_aed` (0.50) and `min_turnover_aed` (AED 1m) from config.
  Many UAE names trade thinly; the liquidity filter is doing real work.
- Intraday mode only counts completed 5-minute bars and the
  10:00-10:15 GST opening range; entries before 10:15 are noise.
- Exit code 1 with "No setups" is a normal answer, not an error.
- Next step after a hit: /uae-news SYMBOL, then /uae-entry. Never skip
  straight to a ticket.

## Ground rules (whole pack)

- Run tool commands from the folder that should hold `trader-ae/` state
  (config, watchlist, plan, orders, prices, portfolio). Paper trading is
  the default and there is **no broker connection**: never ask for broker
  passwords, OTPs or API keys, and never place an order. The user places
  any real order themselves in their own broker app.
- Data is free and **unofficial** (TradingView scanner/chart endpoints,
  Google News RSS). It can lag, break or disappear. Say so when it matters.
  Official alternatives: DFM MCP (sign-in) and ADX MCP (subscription).
- UAE session, Mon-Fri GST (UTC+4): pre-open 09:30, continuous
  10:00-14:45, pre-close auction 14:45-14:55, trade-at-last to 15:00.
  Settlement T+2. Default flat-by is 14:40, before the closing auction.
- Symbols are `DFM:EMAAR` / `ADX:FAB` form. Amounts are AED.
- This is education and tooling, not financial advice. Most day traders
  lose money; on DFM the fixed AED 10/order fee plus 0.275% makes small
  frequent trades especially expensive. Never present a scan hit,
  simulation or headline as a recommendation.
