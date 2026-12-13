---
name: uae-alerts
description: >-
  Price alerts for UAE day trades: checks open paper trades against stop, target, flat-by time (14:40 GST), the 10:00 bell and near-limit moves, ringing once per alert and writing trader-ae/prices.json. Use when the user says alert me when a DFM/ADX stock hits a level, or on a schedule during the session.
---

# UAE Alerts

```bash
python3 ${CLAUDE_SKILL_DIR}/alerts.py
```

- This is a poller, not a stream: run it every few minutes during
  10:00-15:00 GST (cron/scheduler) for it to be useful. Prices come from
  the unofficial scanner snapshot and can lag.
- Alerts fire once per day per type; state is in
  trader-ae/alerts-state.json. Delete that file to re-arm.
- A stop alert means the plan says exit; do not talk the user into
  widening the stop after the fact.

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
