---
name: uae-entry
description: >-
  Entry timer for UAE day trades: watches completed 5-minute bars and calls WAITING, TRIGGERED or EXPIRED on the first close above the 10:00-10:15 GST opening-range high or a given level, respecting the configured entry window (default 10:15-14:30 GST). Use when the user asks when to get in, whether a DFM/ADX stock broke out, or to watch a level.
---

# UAE Entry

```bash
python3 ${CLAUDE_SKILL_DIR}/entry.py DFM:EMAAR
python3 ${CLAUDE_SKILL_DIR}/entry.py ADX:FAB --level 22.60
```

- Only completed 5-minute bars count; a wick above the level is not a
  trigger. The opening range is 10:00-10:15 GST because the first
  minutes after the pre-open auction are jumpy on UAE names.
- EXPIRED after the configured no-entries-after time (default 14:30):
  late entries run into the 14:45 pre-close auction with no time to work.
- On TRIGGERED, go to /uae-exit, /uae-budget, /uae-risk in that order.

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
