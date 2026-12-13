---
name: uae-exit
description: >-
  Exit planner for UAE day trades: sets stop and target before entry from ATR, a percent or explicit levels, rounds to the DFM/ADX tick size (including the DFM 0.005 band for AED 1-1.995), warns when stop/target sit beyond today's price limits (+15% / temporarily -5%), sets flat-by 14:40 GST and writes trader-ae/plan.json. Use when the user asks where the stop or target should be.
---

# UAE Exit

```bash
python3 ${CLAUDE_SKILL_DIR}/exit.py DFM:EMAAR --entry 14.50 --prev-close 14.22
python3 ${CLAUDE_SKILL_DIR}/exit.py ADX:FAB --entry 22.40 --stop 22.10 --target 23.00
```

- No stop, no trade. If the user cannot name an invalidation level, the
  ATR default is a starting point to discuss, not an answer.
- Tick rounding is exchange-specific; a stop the exchange cannot accept
  is not a stop. Limit warnings matter: a stop below today's limit-down
  cannot execute if the stock locks there.
- Flat-by 14:40 GST keeps the exit in continuous trading, ahead of the
  14:45 pre-close auction.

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
