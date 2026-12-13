---
name: uae-disclosures
description: >-
  Disclosure watcher for UAE stocks, the local equivalent of an insiders tracker: searches headlines for results, dividends, board meetings and capital actions on DFM/ADX names and classifies them. No free structured disclosure or insider feed exists for this pack, so hits are pointers to verify on DFM efsah / ADX disclosures. Use when the user asks about disclosures, dividends, results dates or board meetings for a UAE stock.
---

# UAE Disclosures

```bash
python3 ${CLAUDE_SKILL_DIR}/disclosures.py DFM:EMAAR ADX:FAB
python3 ${CLAUDE_SKILL_DIR}/disclosures.py --watchlist
```

- Be explicit about the limit: this reads headlines, not filings. The
  disclosure itself is on dfm.ae (efsah) or adx.ae; verify dates,
  amounts and record dates there before repeating them as fact.
- Dividend headlines often mix announcement, ex-date and payment date;
  separate them or say which one the headline actually states.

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
