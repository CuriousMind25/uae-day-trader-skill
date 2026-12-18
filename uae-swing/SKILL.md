---
name: uae-swing
description: >-
  Swing trading mode for UAE stocks (DFM and ADX), holding days to weeks on daily bars: 20/50-day breakouts, pullbacks to rising averages, bull flags and oversold bounces, with an entry zone, ATR or swing-low stop loss, a take-profit ladder (partial at 1R, partial at 2R, trailing stop after), expected hold in trading days, a time stop, and sizing from max loss including UAE charges. Includes a check mode for saved plans in trader-ae/swing.json and a replay of the breakout rule on daily history, net of charges. Use when the user asks about swing trading a DFM/ADX stock, holding for days or weeks, or reviewing an open swing position. Paper/ticket only, unofficial data, not financial advice.
---

# UAE Swing

```bash
python3 ${CLAUDE_SKILL_DIR}/swing.py scan --symbols DFM:EMAAR,ADX:FAB,ADX:ALDAR
python3 ${CLAUDE_SKILL_DIR}/swing.py plan DFM:EMAAR
python3 ${CLAUDE_SKILL_DIR}/swing.py check
python3 ${CLAUDE_SKILL_DIR}/swing.py replay DFM:EMAAR
```

- This is the multi-day counterpart to the day-trading skills: no
  opening range, no flat-by. Positions stay open overnight and over
  weekends, so always state the gap risk and that a stop cannot execute
  while a stock is locked limit-down (temporary -5% limit).
- Present the whole plan together: entry zone, stop and its basis,
  take-profit ladder with fractions, trailing stop, expected hold,
  time stop, and max loss including charges. A target without its stop
  and timeframe is half a plan.
- Before any entry, run `uae-disclosures` on the symbol: results,
  dividend or board-meeting dates inside the hold window change the
  risk. Verify dates on DFM efsah / ADX disclosures.
- `check` is the daily review: price vs entry/stop/targets in R,
  sessions held, time-stop status, trailing-stop suggestion (only ever
  move it up). If the time stop or max hold triggers, say so plainly.
- `replay` shows the breakout rule on the stock's own daily history,
  gross and net of charges. Quote the net number and the win rate;
  never present a replay as a forecast or an edge.
- Example limits (swing max loss AED 400) are examples only. Ask for
  the user's own numbers before sizing anything real; settings live
  under `"swing"` in `trader-ae/config.json`.

- `check` ends with an explicit verdict: add (only on a fresh setup
  with risk headroom freed by the trailing stop, capped by the
  original max loss, conditional on a fresh scorecard), hold,
  sell-down (ladder portion, realised profit net of charges,
  remainder levels) or exit. Adding below entry without a fresh
  setup is averaging down and is blocked.

## Ground rules (whole pack)

- Run tool commands from the folder that should hold `trader-ae/` state
  (config, watchlist, plan, orders, prices, portfolio, swing,
  value-portfolio). Paper trading is the default and there is
  **no broker connection**: never ask for broker passwords, OTPs or API
  keys, and never place an order. The user places any real order
  themselves in their own broker app.
- Data is free and **unofficial** (TradingView scanner/chart endpoints,
  Google News RSS). It can lag, break or disappear. Say so when it matters.
  Official alternatives: DFM MCP (sign-in) and ADX MCP (subscription).
- UAE session, Mon-Fri GST (UTC+4): pre-open 09:30, continuous
  10:00-14:45, pre-close auction 14:45-14:55, trade-at-last to 15:00.
  Settlement T+2. The day-trading skills flat-by 14:40; swing and value
  holds deliberately stay open overnight, so gap risk applies.
- Symbols are `DFM:EMAAR` / `ADX:FAB` form. Amounts are AED.
- This is education and tooling, not financial advice. Most day traders
  lose money; on DFM the fixed AED 10/order fee plus 0.275% makes small
  frequent trades especially expensive. Never present a scan hit,
  simulation or headline as a recommendation.
