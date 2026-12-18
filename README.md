# UAE Trader Skill Pack — Day, Swing and Value (DFM + ADX)

Thirteen paper-first trading skills (v0.2.0) for UAE stocks, for Claude-style
skill runners and plain terminal use. Scan the most active DFM and ADX
charts, check the news and disclosures, time the entry, plan the exit,
replay the odds, size in dirhams after real UAE charges, pass a risk
gate, and only then print an order ticket — which you place yourself, in
your own broker app, if you decide to.

> **Paper trading by default. No broker connection. Not financial advice.**
> Most day traders lose money. UAE trading costs (DFM: 0.275% + AED 10
> per order, each way, plus VAT) make frequent small trades expensive.
> This pack is education and tooling to slow decisions down, not a
> signal service.

Inspired by the architecture of
[Jakeschincariol/day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill)
(US, MIT) and
[niftytrader36/india-day-trader-skill](https://github.com/niftytrader36/india-day-trader-skill)
(India, MIT). The code here is an original implementation for the UAE
markets. Yahoo Finance does not cover DFM/ADX symbols, which is why this
pack exists at all — and why its data layer looks different (see
[Data](#data-read-this)).

## The 13 skills

| Skill | What it does |
|---|---|
| `uae-scanner` | Daily setups + intraday opening-range breakout scan of the most active DFM/ADX names; writes `trader-ae/watchlist.json` |
| `uae-news` | Headlines for watched symbols (Google News, UAE edition) |
| `uae-entry` | WAITING / TRIGGERED / EXPIRED on completed 5-minute closes above the 10:00–10:15 GST opening range or your level |
| `uae-exit` | Stop/target before entry, tick-rounded per exchange, checked against today's price limits; flat-by 14:40 GST |
| `uae-timemachine` | Replays the ORB rule on the stock's own recent 5-minute bars, net of charges, plus a 10,000-run bootstrap |
| `uae-budget` | Position sizing in AED by budget and max loss including charges and VAT |
| `uae-risk` | PASS/BLOCK gate: session clock, entry window, caps, daily limits, price limits, long-only |
| `uae-broker` | Ticket preparation + simulated paper fills **only**. Never sends orders, never asks for credentials |
| `uae-alerts` | Stop/target/flat-by/bell/near-limit alerts for open paper trades (poll on a schedule) |
| `uae-analyst` | TTM fundamentals snapshot (revenue, net income, EPS, P/E, yield) saved for diffing |
| `uae-disclosures` | Disclosure-type headline watcher (results, dividends, board, capital actions) — verify on DFM efsah / ADX |
| `uae-swing` | Swing mode (hold days to weeks): daily setups, fundamental+technical confluence scorecard with vetoes and NO-TRADE verdicts, entry zone, stop, take-profit ladder (partial 1R/2R, trailing remainder), hold timeframe, time stop, sizing incl. charges, add/hold/sell-down/exit reviews, daily replay net of charges |
| `uae-value` | Long-term value hold (months to years): quality+valuation+timing scorecard with vetoes, value screen vs the scanned universe, staged tranches, portfolio weight caps, take-profit bands from P/E scenarios with trim rules and quarterly/annual reviews, thesis-break vs price stops, add/hold/sell-down/exit portfolio reviews |

Workflow:

```
uae-scanner -> uae-news -> uae-entry -> uae-exit -> uae-timemachine
            -> uae-budget -> uae-risk -> uae-broker (ticket)
uae-alerts runs while a paper trade is open.
uae-analyst and uae-disclosures are research.
uae-swing (days to weeks) and uae-value (months to years) are the
multi-day modes: both require fundamental and technical agreement
before a plan is produced, print a scorecard with actual numbers,
veto weak names with a clear NO-TRADE, and end every review with
add, hold, sell-down or exit. No strategy is bulletproof and this
pack never claims to be; confluence and vetoes only refuse weak
trades. Ground rules: docs/STRATEGY-GROUND-RULES.md.
```

## Install

Claude Code (plugin):

```
/plugin marketplace add CuriousMind25/uae-day-trader-skill
/plugin install uae-day-trader-skill
```

Or copy any `uae-*` folder into your skills directory — each skill is
self-contained (its tool plus a copy of `uae_common.py`). Or just clone
and run the tools directly; they need only Python 3.9+ standard library,
no pip installs:

```bash
git clone https://github.com/CuriousMind25/uae-day-trader-skill.git
cd uae-day-trader-skill
python3 uae-scanner/scan.py daily --symbols DFM:EMAAR,ADX:FAB --no-write
```

Run tools from the folder that should hold state; they read/write
`trader-ae/` there (`config.json`, `watchlist.json`, `plan.json`,
`orders.json`, `prices.json`, `portfolio.json`, `swing.json`,
`value-portfolio.json`, plus a response cache).

First, set your own limits — the shipped defaults are **examples only**
(AED 20,000 budget, AED 200 max loss per trade):

```bash
mkdir -p trader-ae
cp uae-budget/config.example.json trader-ae/config.json
# edit trader-ae/config.json: budget, max loss, charges for your broker
```

## A trading day (GST, UTC+4)

| Time | What |
|---|---|
| 09:30 | Pre-open auction (orders in, no continuous trading) |
| before 10:00 | `uae-scanner daily`, `uae-news`, `uae-disclosures` on the watchlist |
| 10:00–10:15 | Opening range forms; do nothing |
| 10:15–14:30 | Entry window: `uae-entry`, then exit plan, budget, risk, ticket |
| 14:40 | Default flat-by: be out before the closing auction |
| 14:45–14:55 | Pre-close auction |
| 14:55–15:00 | Trade at last price; market closes 15:00 |

Monday–Friday. Settlement T+2.

## UAE market rules encoded

Checked 2026-12-13 against DFM/ADX circulars and published broker fee
schedules. Rules change; the config file is the place to update them.

- **Ticks** — DFM (from 28 Sep 2026): below AED 1 → 0.001; 1–1.995 →
  0.005; 2–9.99 → 0.01; 10–49.98 → 0.02; 50–99.95 → 0.05; 100+ → 0.10.
  ADX: same except no 0.005 band (1–9.99 → 0.01).
- **Daily price limits** — normally **+15% / −10%** vs previous close.
  Since 4 Mar 2026, after a 1–3 Mar closure, both exchanges temporarily
  set the lower limit to **−5%**; no lifting announcement was found as of
  Dec 2026. Defaults are `limit_up_pct: 15`, `limit_down_pct: 5` in
  config — change them when the exchanges do.
- **Charges** — DFM: **0.275% + AED 10 per order** (broker 0.125, market
  0.05, regulator 0.05, depository 0.05), 5% VAT on all but the
  regulator's share. ADX: typically **0.15%** (broker 0.125 + market
  0.025) + VAT; at least one broker charges 0.05% total. Edit
  `charges` in config to match your broker.
- **Holidays** — 2026 DFM securities-market calendar is built in
  (New Year, Eid Al Fitr 19–21 Mar, Arafah/Eid Al Adha 26–29 May, Hijri
  New Year 16 Jun, Prophet's Birthday 25 Aug, National Day 2–3 Dec;
  Islamic dates tentative). Extend or override with
  `trader-ae/holidays.json` (`{"2027-03-10": "Eid Al Fitr"}`), and note
  session hours can differ during Ramadan.
- **Long-only by default.** Retail short selling in the UAE needs a
  regulated securities-lending arrangement; `allow_short` defaults to
  false and the risk gate enforces it. No margin, no options.
- Foreign-ownership caps apply to some names and are not checked by
  this pack; your broker will reject orders that breach them.

## Data (read this)

There is no free official intraday feed for DFM/ADX, and Yahoo Finance /
Stooq do not carry UAE symbols at all. This pack therefore uses
**TradingView's unofficial public endpoints** (the UAE scanner for
universe/quotes/fundamentals and the chart websocket for 5-minute and
daily bars) plus Google News RSS. Consequences, honestly:

- It can lag, break, rate-limit or disappear without notice. It is not
  exchange data and must not be redistributed as such.
- Responses are cached under `trader-ae/cache/` and requests are kept
  polite (one scanner request per scan; bar fetches sequential with
  pauses). Keep it that way.
- Every tool accepts `--offline <fixture.json>` so you can feed bars or
  scanner rows from your own source (e.g. exported CSV converted to the
  documented JSON shape) instead.

Official alternatives, if you want exchange-grade data: **DFM MCP**
(mcp.dfm.ae, sign-in with a DFM account) and **ADX MCP** (mcp.adx.ae,
subscription plans from free to AED 49.99/month at time of writing).
This pack does not integrate credentials for either; use them alongside
it in your AI client if you subscribe.

`uae-analyst` is a trailing-twelve-month snapshot, not quarterly XBRL,
and `uae-disclosures` reads headlines, not filings — there is no free
structured disclosure/insider feed to build on. Verify results,
dividends and dates on DFM efsah (dfm.ae) and ADX disclosures (adx.ae).

## Safety

- `paper: true` by default; `uae-broker` only prints tickets and records
  simulated fills after an explicit yes to that exact ticket. With
  `paper: false` it still cannot send orders — there is no broker
  integration in this pack, by design.
- Never share broker passwords, OTPs or API keys with an AI assistant or
  paste them into config files. Nothing here needs them.
- A scanner hit is a chart matching a rule. A time-machine replay
  assumes fills at bar prices; real spreads, partial fills and
  limit-locks make live results worse. A risk PASS means the trade fits
  your rules, not that it will win.

## Tests

Offline, no network, standard library only:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
```

## Contributing

Issues and PRs welcome — especially holiday-calendar updates, tick/limit
changes from new circulars, and broker charge schedules. Please keep the
pack stdlib-only, paper-first and credential-free.

## License

MIT. See [LICENSE](LICENSE).
