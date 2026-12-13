---
name: uae-news
description: >-
  News monitor for UAE stocks: Google News headlines (UAE edition) for watched DFM/ADX tickers, deduplicated, with source and time. Use when the user asks for news on a UAE stock, why a DFM/ADX share moved, or for a pre-market UAE briefing. Headlines are unofficial aggregation; material news must be confirmed on DFM efsah / ADX disclosures.
---

# UAE News

```bash
python3 ${CLAUDE_SKILL_DIR}/news.py DFM:EMAAR ADX:FAB
python3 ${CLAUDE_SKILL_DIR}/news.py --watchlist
```

Summarise what is actually new and market-relevant (results, dividends,
contracts, rating actions, sector news). Say plainly when there is no
news; a move without news on a thin UAE name is often just thin trading.
Confirm anything material on the official disclosure pages.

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
