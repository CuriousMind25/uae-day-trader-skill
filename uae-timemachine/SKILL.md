---
name: uae-timemachine
description: >-
  Time Machine for UAE day trades: replays the opening-range breakout rule on a DFM/ADX stock's own recent 5-minute bars session by session, gross and net of UAE charges (DFM 0.275% + AED 10, ADX 0.15%, plus VAT), then bootstraps outcomes 10,000 times. Use when the user asks for the odds, to backtest or simulate a UAE trade, or whether a setup works on a name.
---

# UAE Time Machine

```bash
python3 ${CLAUDE_SKILL_DIR}/timemachine.py DFM:EMAAR
python3 ${CLAUDE_SKILL_DIR}/timemachine.py ADX:FAB --shares 500 --rr 1.5
```

- Report net figures first; on DFM, charges alone can eat a small edge.
  If the rule loses after charges, say so plainly.
- Replay assumes fills at bar prices. Real spreads on UAE names, partial
  fills and limit-locks make live results worse, not better.
- Few triggered trades (under ~10) means the bootstrap is decoration;
  say the sample is too small to conclude anything.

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
