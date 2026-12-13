---
name: uae-budget
description: >-
  Budget manager for UAE day trades: sizes a position in AED to the user budget and max loss per trade including DFM/ADX charges and VAT, naming the binding limit, and writes trader-ae/orders.json. Use when the user asks how many shares of a DFM/ADX stock to buy or how to size a trade. Example config defaults are examples only, never the user's real limits.
---

# UAE Budget

```bash
python3 ${CLAUDE_SKILL_DIR}/size.py DFM:EMAAR --plan
python3 ${CLAUDE_SKILL_DIR}/size.py ADX:FAB --entry 22.40 --stop 22.10 --target 23.00
```

- Sizing is driven by max loss including round-trip charges, not by how
  much cash is sitting idle. Zero shares is a valid, protective answer.
- If trader-ae/config.json does not exist, the tool uses clearly-marked
  EXAMPLE defaults (AED 20,000 budget, AED 200 max loss). Tell the user
  to set their own numbers; never treat examples as their limits.
- Next: /uae-risk must PASS before /uae-broker prints a ticket.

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
