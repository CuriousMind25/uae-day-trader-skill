---
name: uae-broker
description: >-
  Order ticket preparation for UAE day trades: prints a plain ticket (symbol, shares, limit, stop, target, value, estimated charges, flat-by) from trader-ae/orders.json and records simulated paper fills in trader-ae/portfolio.json only after the user explicitly confirms that exact ticket. No broker connection exists; it never sends orders and never asks for credentials. Use when the user asks for a ticket or to paper-trade.
---

# UAE Broker (ticket only)

```bash
python3 ${CLAUDE_SKILL_DIR}/ticket.py                    # print ticket
python3 ${CLAUDE_SKILL_DIR}/ticket.py --confirm-paper    # simulate fill
python3 ${CLAUDE_SKILL_DIR}/ticket.py --confirm-paper --exit-price 15.02
```

- Safety rule: show the ticket, get the user's explicit yes for that
  exact order, only then record a paper fill. A yes to a different
  price or size is not a yes to this ticket.
- Only run after /uae-risk PASS in the same session.
- If config paper=false, the tool refuses paper fills and still cannot
  send real orders: there is no broker integration in this pack. The
  user places any real order themselves in their broker app.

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
