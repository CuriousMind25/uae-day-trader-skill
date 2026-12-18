# Strategy ground rules: swing mode and long-term value hold

Agreed with Shabbar on 13 Dec 2026. Status: implemented and tested 18 Dec 2026 as v0.2.0 (uae-swing + uae-value,
56 offline tests passing, live smoke tests run). Not yet published; publish only
after Shabbar approval.

## Honesty rule

No strategy is bulletproof and the pack must never claim to be. The aim is to refuse weak
trades: fundamental and technical analysis must agree before any plan is produced. Every plan
prints a scorecard with actual numbers, pass or fail per factor. Anything unknown counts
against the trade, never assumed to pass. Replay and backtest results are shown net of
charges with sample sizes. Nothing is labelled a buy. Not financial advice.

## Shared rules (both modes)

- Paper and ticket only. No credentials, no API keys, no order placement.
- Position size comes from a stated max loss, including DFM/ADX charges and VAT.
- Example limits in config are examples only, never the user's real limits.
- Unofficial free data (TradingView scanner and bars, Google News) can lag or break;
  material facts are verified on DFM efsah / ADX disclosures.
- Hard vetoes beat scores. A vetoed name gets a clear NO-TRADE with reasons.
- Liquidity floor: illiquid names are vetoed in both modes.
- Event check before entry: results, dividends, board meetings inside the hold window
  are flagged or vetoed (uae-disclosures).

## Swing mode (uae-swing): hold days to weeks

Technical score:
- Trend: price vs 20/50/200-day averages and average slope.
- Setup quality: 20/50-day breakout, pullback to rising average, bull flag, oversold bounce.
- RSI zone, volume confirmation vs 20-day average, relative strength where data allows.
- Stop distance vs ATR and charges: a stop too tight for volatility and costs is blocked.

Fundamental gate:
- TTM earnings positive and not collapsing (only fields verified available from the data).
- Valuation not extreme. Disclosure red flags checked. Market cap and liquidity minimums.

Plan output:
- Entry zone, stop loss (ATR and/or swing-low support, tick-rounded per exchange).
- Take-profit ladder: partial at 1R, partial at 2R, trailing stop after that (configurable).
- Expected hold timeframe in trading days, plus a time stop if no progress.
- Gap-risk warning for overnight and weekend holds, including price limits.
- Review mode for saved plans: price vs entry/stop/targets, days held, triggers hit,
  trailing stop update.
- Daily-history replay of the rule, gross and net of charges, with trade count.

## Long-term value hold (uae-value): hold months to years, build a portfolio

Three scores must agree:
- Fundamental quality: profitability, earnings stability, dividend sustainability.
  A suspiciously high yield is a warning (yield trap), not a bonus.
- Valuation: P/E and P/B (only if the field is verified available) and dividend yield
  measured against the scanned DFM/ADX universe itself; distance from 52-week high/low.
- Technical timing: long-term trend vs 200-day average, base-building vs falling knife,
  staged tranche triggers tied to price zones.

Hard vetoes:
- Negative TTM earnings (explicit override only, with warning).
- Illiquid names, yield traps, price in freefall making new lows far below the
  200-day average unless the tranche plan is explicitly staged for it with a warning.

Portfolio plan:
- Staged entry tranches, position size as a share of a user-stated portfolio amount.
- Diversification caps per stock and per sector (configurable examples).
- Take-profit bands from valuation scenarios, labelled scenarios, never forecasts.
- Review timeframe: quarterly results review, annual thesis review.
- Trim rules: partial profit booking at set gains or when a position exceeds max weight.
- Dividend reinvestment note.

Two stop losses, kept separate:
- Thesis-break stop: earnings deterioration, dividend cut, governance or disclosure
  red flags. A checklist tied to the same fundamental fields, so review mode can
  detect deterioration where data allows.
- Price stop: configurable percent below entry or below the 200-day average, with the
  honest note that tight price stops fight long-term holding.

Portfolio tracker (trader-ae/value-portfolio.json):
- Holdings with tranches and average cost, weight vs target, gain or loss including
  estimated charges, distance to take-profit bands and stops, next review date.

## Adding more, and selling down to book profit (both modes)

Every open plan and holding gets a standing answer to two questions at each review:
can more be added here, and should a portion be sold down to book profit? The answer
comes from the same scorecard, never from price movement alone.

Adding more (scaling in) is allowed only when all of these hold:
- The original thesis is intact on a fresh scorecard: fundamentals still pass, no new
  veto, no event or disclosure red flag since entry.
- Technicals still agree: swing adds only on a fresh setup (pullback to support or
  rising average, or a new breakout), value adds only inside the planned tranche zones.
- The add was planned or fits the plan: next tranche, or a defined add trigger. An
  unplanned add to rescue a losing position is blocked and labelled averaging down.
- Size after the add stays inside caps: max loss for swing (recomputed from the new
  average entry and the stop, including charges), max weight per stock and sector
  for value. If the add breaks a cap, the answer is no, however good it looks.
- The stop and take-profit levels are recalculated and written down before the add,
  not after. For swing, adding never widens the total money at risk beyond the
  original max loss unless the user explicitly restates a new max loss.

Selling down (partial profit booking) triggers:
- Swing: the take-profit ladder (partial at 1R, partial at 2R, trailing stop on the
  remainder), plus a trim if the position grows beyond its size cap after a fast move.
- Value: trim at take-profit bands, trim when weight exceeds the max cap, trim when
  valuation reaches the expensive end of its scenario range even if price targets
  were not set, and review-driven trims at quarterly or annual reviews.
- Both: selling down is also the first response when the scorecard weakens but the
  thesis is not yet broken (fundamentals slipping, trend rolling over). Full exit is
  for veto, stop hit, or thesis break; partial exit is for profit booking and for
  reducing risk while evidence is mixed.
- Every sell-down states what remains: remaining shares, new average cost effect,
  charges on the sale, realised profit, and the updated stop and targets for the rest.
- Tax and charges note: sale proceeds and realised profit are shown net of estimated
  DFM/ADX charges and VAT. No tax advice is given.

Review output therefore always ends with one of: add (with tranche size and new
levels), hold, sell down (with portion and reason), or exit (with reason). No silent
drift: if none of the triggers fire, the answer is hold, stated plainly.

## Roadmap beyond UAE (Shabbar, 13 Dec 2026)

Build and test the swing and value modes for the UAE market first. Then check whether
the Indian and crypto packs already have an equivalent swing plus long-term value mode
with the same ground rules (fundamental and technical confluence, vetoes, add-more and
sell-down reviews, take-profit timeframes, stop losses). Where they do not, create one
the same way: ground rules first, script and tests after, publish only with approval.

## Build and test plan (done 18 Dec 2026, publish pending approval)

- Stdlib-only Python, identical self-contained uae_common.py copy in each skill folder,
  Claude frontmatter in SKILL.md, state under trader-ae/, matching v0.1.0 conventions.
- Offline tests: scoring, vetoes, NO-TRADE output, scorecard, take-profit ladder,
  sizing including charges, value ranking, portfolio weights and trims, add-more
  eligibility and caps, sell-down portions and realised profit net of charges.
- Live read-only smoke tests on DFM and ADX names before any publish.
- Version 0.2.0, README and plugin metadata updated, publish only after Shabbar approval.
