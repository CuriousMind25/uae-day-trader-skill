---
name: uae-analyst
description: >-
  Fundamentals snapshot for UAE stocks: trailing-twelve-month revenue, net income, EPS, P/E, dividend yield, market cap, 52-week range, RSI and moving averages from free unofficial scanner fields, saved to trader-ae/metrics.json for diffing. Use when the user asks how a DFM/ADX company's results or valuation look. It is a TTM snapshot, not quarterly XBRL; official financials live on DFM efsah / ADX disclosures.
---

# UAE Analyst

```bash
python3 ${CLAUDE_SKILL_DIR}/results.py DFM:EMAAR ADX:FAB
```

- Present TTM figures as a snapshot with the source caveat; do not
  annualise, forecast or turn P/E into a buy/sell call.
- Banks and insurers report differently from developers; compare within
  sector and say when a field is missing rather than guessing.
- For actual quarterly results, point to the company's disclosure on
  DFM efsah / ADX and summarise that document if the user provides it.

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
