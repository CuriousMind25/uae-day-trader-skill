---
name: uae-value
description: >-
  Long-term value hold and portfolio-building mode for UAE stocks (DFM and ADX), holding months to years: a value screen ranking liquid names by P/E, P/B, dividend yield, distance from 52-week high and trend with plain-language flags; a fundamentals snapshot (TTM revenue, net income, EPS, ROE, debt/equity); staged-entry tranche plans sized as a percentage of a stated portfolio; take-profit bands from P/E re-rating scenarios with trim rules and review cadence; and two separate stops, a thesis-break checklist and a wide price stop. Tracks paper holdings in trader-ae/value-portfolio.json with weights, gains including charges and next review dates. Use when the user asks about long-term investing, building a UAE portfolio, value stocks, dividend holds, or when to take profit on a long-term position. Paper/ticket only, unofficial data, not financial advice.
---

# UAE Value

```bash
python3 ${CLAUDE_SKILL_DIR}/value.py screen
python3 ${CLAUDE_SKILL_DIR}/value.py snapshot DFM:EMAAR
python3 ${CLAUDE_SKILL_DIR}/value.py plan DFM:EMAAR --portfolio-aed 100000 --weight-pct 8
python3 ${CLAUDE_SKILL_DIR}/value.py add DFM:EMAAR --shares 100 --price 14.48
python3 ${CLAUDE_SKILL_DIR}/value.py check
```

- Screen output is a research list, never a buy list. Present each
  candidate with its numbers and its flags, including the unflattering
  reading: a very low P/E can mean cheap, or earnings about to fall.
  Below the 200-day average means falling-knife risk; say so.
- Always present entry, take-profit and stop together with timeframe:
  staged tranches, P/E re-rating bands labelled as scenarios at today's
  EPS (not forecasts), trim rules, quarterly results review and annual
  thesis review. Hold horizon is months to years.
- Keep the two stops separate in every explanation: the thesis-break
  checklist (earnings, dividend, governance, sector) and the wide price
  stop. Explain that tight price stops fight long-term holding.
- Portfolio size and weights are the user's to state; the shipped
  AED 100,000 portfolio and 8% target weight are examples only.
  Settings live under `"value"` in `trader-ae/config.json`.
- TTM figures are an unofficial snapshot, not audited results. Point to
  DFM efsah / ADX disclosures for the real financials, and compare
  valuation within sector (banks and developers are not comparable).
- `check` is the portfolio review: weight vs guardrails, gain including
  estimated charges, distance to bands and stops, review due dates.
  Suggest trims only as the plan's own rules state them.

- `check` ends with an explicit verdict per holding: add (only at a
  planned tranche trigger under the weight cap, conditional on a
  fresh scorecard), hold, sell-down (weight-cap excess, trim-gain or
  take-profit band portion, realised profit net of charges) or exit
  (price stop / thesis break). Unplanned averaging down is blocked.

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
