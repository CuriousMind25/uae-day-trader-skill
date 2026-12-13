---
name: uae-risk
description: >-
  Risk manager for UAE day trades: checks every order against max loss including charges, daily loss and trade-count limits, reward:risk, entry window and session clock, blocked list, long-only rule and today's DFM/ADX price limits, returning PASS or BLOCK with every reason. Use before any ticket, and when the user asks whether a trade is allowed or safe to take.
---

# UAE Risk

```bash
python3 ${CLAUDE_SKILL_DIR}/check.py --order
python3 ${CLAUDE_SKILL_DIR}/check.py DFM:EMAAR --shares 300 --entry 14.50 --stop 14.20 --target 15.10 --prev-close 14.22
```

- BLOCK is final for that order as written. Do not help reword, split or
  resize an order just to slip past a limit the user set; resizing to fit
  max loss via /uae-budget is the legitimate path.
- A PASS means the trade is sized within the user's rules, not that it
  will win. Say exactly that.
- Price-limit checks need --prev-close; ask for it or fetch it via the
  scanner rather than skipping the check silently.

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
