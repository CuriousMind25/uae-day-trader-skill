#!/usr/bin/env python3
"""Long-term value hold mode for DFM/ADX: build a portfolio over months
to years, with staged entries, take-profit bands and two kinds of stop.

Subcommands:
  screen            rank liquid names by cheapness (P/E, P/B), dividend
                    yield, distance from 52-week high and trend, with
                    plain-language flags. Candidates, never buys.
  snapshot SYMBOL   value snapshot: TTM revenue/net income/EPS, P/E, P/B,
                    yield, ROE, debt/equity, market cap, 52-week range,
                    moving averages (unofficial scanner fields).
  plan SYMBOL       staged-entry tranches, position size as % of a stated
                    portfolio, take-profit bands from P/E re-rating
                    scenarios (scenarios, not forecasts), trim rules,
                    review cadence, thesis-break and price stops.
  add SYMBOL        record a paper holding (tranches, average cost) in
                    trader-ae/value-portfolio.json
  check             portfolio review: weights vs guardrails, gain/loss
                    incl. estimated exit charges, distance to take-profit
                    bands and stops, next review date.

Paper/ticket only: nothing here places an order or asks for credentials.
Data is TradingView's unofficial free endpoints; TTM figures are a
snapshot, not audited quarterly results - verify on DFM efsah / ADX
disclosures. Not financial advice. A low P/E can mean cheap, or can mean
the market expects earnings to fall; this tool shows both readings.
"""
import argparse
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc

COLUMNS = ["name", "description", "exchange", "close", "sector",
           "market_cap_basic", "price_earnings_ttm", "price_book_ratio",
           "dividends_yield_current", "total_revenue_ttm", "net_income_ttm",
           "earnings_per_share_diluted_ttm", "return_on_equity",
           "debt_to_equity", "price_52_week_high", "price_52_week_low",
           "RSI", "SMA50", "SMA200", "Perf.Y", "Perf.1M", "volume",
           "average_volume_10d_calc", "change", "net_margin_ttm",
           "gross_margin_ttm", "return_on_assets", "current_ratio"]

# EXAMPLE defaults only; override under "value" in trader-ae/config.json.
VALUE_DEFAULTS = {
    "portfolio_aed": 100000,       # example only - state your own
    "target_weight_pct": 8,        # example: one stock's target weight
    "max_weight_pct": 12,          # trim guardrail per stock
    "max_sector_pct": 35,          # trim guardrail per sector
    "tranches": [0.4, 0.3, 0.3],   # staged entry fractions
    "tranche_dips_pct": [0, 7, 14],  # buy tranche 2/3 this far below first
    "trim_gain_pct": 40,           # consider trimming a third above this gain
    "price_stop_pct": 20,          # wide price stop below average cost
    "review_days": 90,             # quarterly results review cadence
    "thesis_review_days": 365,     # annual thesis re-underwrite
    "screen_max_pe": 15,
    "screen_min_yield_pct": 2.0,
    "screen_min_turnover_aed": 1000000,
    # Confluence gate: quality + valuation + timing must all contribute.
    "min_quality_pct": 50,
    "min_valuation_pct": 40,
    "min_timing_pct": 40,
    "min_combined_pct": 55,
    "yield_trap_pct": 12,         # above this, yield is a warning/veto
    "min_market_cap_aed": 500000000,
}

THESIS_BREAK_CHECKLIST = [
    "TTM net income down sharply vs your snapshot (check uae-analyst diff)",
    "dividend cut, skipped or paid from debt rather than earnings",
    "auditor change, qualified opinion, or late results disclosure",
    "large related-party deals, dilutive capital raise, governance flags",
    "sector thesis broken (e.g. property cycle, oil price, rate regime)",
    "If two or more are true: the thesis, not the price, says exit - "
    "regardless of where the price stop sits.",
]


def value_cfg(cfg):
    merged = dict(VALUE_DEFAULTS)
    merged.update(cfg.get("value") or {})
    return merged


def fmt_big(value):
    if value is None:
        return "-"
    for unit, scale in (("bn", 1e9), ("m", 1e6), ("k", 1e3)):
        if abs(value) >= scale:
            return f"AED {value/scale:,.2f}{unit}"
    return f"AED {value:,.0f}"


def turnover(row):
    return (row.get("close") or 0) * (row.get("average_volume_10d_calc") or 0)


def _factor(side, name, status, detail, points, maximum):
    return {"side": side, "factor": name, "status": status,
            "detail": detail, "points": points, "max": maximum}


def _median(values):
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return None
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def universe_medians(rows):
    """Medians from the scanned universe itself (liquid, profitable)."""
    pool = [r for r in rows if (r.get("net_income_ttm") or 0) > 0
            and turnover(r) >= 1000000]
    return {
        "pe": _median([r.get("price_earnings_ttm") for r in pool
                       if r.get("price_earnings_ttm")
                       and 0 < r["price_earnings_ttm"] < 60]),
        "pb": _median([r.get("price_book_ratio") for r in pool
                       if r.get("price_book_ratio")
                       and 0 < r["price_book_ratio"] < 10]),
        "yield": _median([r.get("dividends_yield_current") for r in pool]),
        "pool_size": len(pool),
    }


def confluence_scorecard(row, cfg, medians=None):
    """Quality + valuation + timing scorecard with hard vetoes.

    Unknowns score zero. Yield far above the universe is treated as a
    warning, not a bonus. Nothing here is bulletproof; the scorecard
    exists to surface avoidable mistakes before money is committed.
    """
    vcfg = value_cfg(cfg)
    medians = medians or {}
    close = row.get("close") or 0
    pe, pb, yld = (row.get("price_earnings_ttm"),
                   row.get("price_book_ratio"),
                   row.get("dividends_yield_current"))
    factors, vetoes = [], []

    # --- fundamental quality ---
    net_income = row.get("net_income_ttm")
    if net_income is None:
        factors.append(_factor("quality", "TTM earnings positive",
                               "unknown", "field unavailable", 0, 15))
    else:
        factors.append(_factor(
            "quality", "TTM earnings positive",
            "pass" if net_income > 0 else "fail",
            f"net income TTM {uc.fmt_aed(net_income)}",
            15 if net_income > 0 else 0, 15))
        if net_income <= 0:
            vetoes.append("negative TTM earnings: value mode veto "
                          "(override only with eyes open)")
    roe = row.get("return_on_equity")
    if roe is None:
        factors.append(_factor("quality", "return on equity", "unknown",
                               "field unavailable", 0, 10))
    else:
        factors.append(_factor(
            "quality", "return on equity",
            "pass" if roe >= 10 else "fail", f"ROE {roe:.1f}%",
            10 if roe >= 15 else (7 if roe >= 10 else (3 if roe > 0 else 0)),
            10))
    margin = row.get("net_margin_ttm")
    if margin is None:
        factors.append(_factor("quality", "net margin", "unknown",
                               "field unavailable", 0, 10))
    else:
        factors.append(_factor(
            "quality", "net margin", "pass" if margin > 5 else "fail",
            f"net margin TTM {margin:.1f}%",
            10 if margin > 15 else (7 if margin > 5 else 0), 10))
    eps = row.get("earnings_per_share_diluted_ttm")
    if yld and eps and eps > 0 and close:
        implied_payout = yld / 100 * close / eps * 100
        ok = implied_payout <= 90
        factors.append(_factor(
            "quality", "dividend sustainability (implied payout)",
            "pass" if ok else "fail",
            f"yield {yld:.2f}% implies payout about {implied_payout:.0f}% "
            "of EPS", 10 if ok else 0, 10))
        if implied_payout > 110:
            vetoes.append("implied dividend payout above 110% of EPS: "
                          "yield is likely unsustainable")
    else:
        factors.append(_factor("quality", "dividend sustainability",
                               "unknown", "yield/EPS unavailable", 0, 10))
    if yld and yld > vcfg["yield_trap_pct"]:
        vetoes.append(f"yield {yld:.1f}% above {vcfg['yield_trap_pct']}%: "
                      "yield trap until proven otherwise")
    debt = row.get("debt_to_equity")
    if debt is None:
        factors.append(_factor("quality", "leverage (debt/equity)",
                               "unknown", "field unavailable", 0, 5))
    else:
        # Banks/insurers naturally run high; sector labels are unreliable,
        # so this is scored softly and never a veto.
        factors.append(_factor(
            "quality", "leverage (debt/equity, soft for banks)",
            "pass" if debt <= 1.5 else "fail", f"debt/equity {debt:.2f}",
            5 if debt <= 1.0 else (3 if debt <= 1.5 else 0), 5))
    mcap = row.get("market_cap_basic")
    if not mcap:
        factors.append(_factor("quality", "market cap / liquidity size",
                               "unknown", "field unavailable", 0, 5))
    else:
        ok = mcap >= vcfg["min_market_cap_aed"]
        factors.append(_factor(
            "quality", "market cap minimum", "pass" if ok else "fail",
            f"market cap {uc.fmt_aed(mcap)}", 5 if ok else 0, 5))
    if turnover(row) < vcfg["screen_min_turnover_aed"]:
        vetoes.append("below turnover floor: illiquid for portfolio "
                      "building at size")

    # --- valuation vs universe medians ---
    for name, value, median, lower_better, fmt in (
            ("P/E vs universe median", pe, medians.get("pe"), True, "{:.2f}"),
            ("P/B vs universe median", pb, medians.get("pb"), True, "{:.2f}"),
            ("yield vs universe median", yld, medians.get("yield"),
             False, "{:.2f}%")):
        if value is None or median is None:
            factors.append(_factor("valuation", name, "unknown",
                                   "value or universe median unavailable",
                                   0, 10))
            continue
        better = value < median if lower_better else value > median
        ratio = value / median if median else 1
        if lower_better:
            pts = 10 if ratio <= 0.7 else (7 if ratio < 1 else
                                           (3 if ratio <= 1.3 else 0))
        else:
            pts = 10 if ratio >= 1.5 else (7 if ratio > 1 else
                                           (3 if ratio >= 0.7 else 0))
        factors.append(_factor(
            "valuation", name, "pass" if better else "fail",
            f"{fmt.format(value)} vs median {fmt.format(median)} "
            f"(pool {medians.get('pool_size', '?')} names)", pts, 10))
    high52, low52 = row.get("price_52_week_high"), row.get("price_52_week_low")
    if high52 and close:
        below = (1 - close / high52) * 100
        factors.append(_factor(
            "valuation", "distance below 52-week high",
            "pass" if below >= 10 else "fail",
            f"{below:.1f}% below high {high52}",
            10 if below >= 20 else (7 if below >= 10 else
                                    (3 if below >= 5 else 0)), 10))
    else:
        factors.append(_factor("valuation", "distance below 52-week high",
                               "unknown", "field unavailable", 0, 10))

    # --- technical timing ---
    sma200 = row.get("SMA200")
    if not sma200 or not close:
        factors.append(_factor("timing", "long trend vs 200-day average",
                               "unknown", "field unavailable", 0, 15))
    else:
        above = close > sma200
        factors.append(_factor(
            "timing", "long trend vs 200-day average",
            "pass" if above else "fail",
            f"close {close} vs SMA200 {sma200:.3f} "
            f"({(close / sma200 - 1) * 100:+.1f}%)",
            15 if above else (5 if close > 0.9 * sma200 else 0), 15))
        near_low = low52 and close <= low52 * 1.02
        perf1m = row.get("Perf.1M")
        if close < 0.75 * sma200 and near_low and (perf1m or 0) < -10:
            vetoes.append("price in freefall: far below 200-day average, "
                          "at 52-week lows and still falling fast; only a "
                          "deliberately staged tranche plan with override "
                          "belongs here")
    rsi = row.get("RSI")
    if rsi is None:
        factors.append(_factor("timing", "RSI timing zone", "unknown",
                               "field unavailable", 0, 10))
    else:
        ok = 35 <= rsi <= 65
        factors.append(_factor(
            "timing", "RSI timing zone (35-65 preferred)",
            "pass" if ok else "fail", f"RSI {rsi:.1f}",
            10 if ok else (5 if 25 <= rsi < 35 or 65 < rsi <= 75 else 0),
            10))
    perf1m = row.get("Perf.1M")
    if perf1m is None:
        factors.append(_factor("timing", "recent drawdown speed (1M)",
                               "unknown", "field unavailable", 0, 10))
    else:
        ok = perf1m > -10
        factors.append(_factor(
            "timing", "recent drawdown speed (1M)",
            "pass" if ok else "fail", f"1-month performance {perf1m:+.1f}%",
            10 if perf1m > 0 else (7 if ok else 0), 10))

    def pct(side):
        got = sum(f["points"] for f in factors if f["side"] == side)
        top = sum(f["max"] for f in factors if f["side"] == side)
        return round(100 * got / top, 1) if top else 0
    quality, valuation, timing = pct("quality"), pct("valuation"), pct("timing")
    combined = round(100 * sum(f["points"] for f in factors) /
                     sum(f["max"] for f in factors), 1)
    reasons = list(vetoes)
    for label, value, minimum in (
            ("quality", quality, vcfg["min_quality_pct"]),
            ("valuation", valuation, vcfg["min_valuation_pct"]),
            ("timing", timing, vcfg["min_timing_pct"]),
            ("combined", combined, vcfg["min_combined_pct"])):
        if value < minimum:
            reasons.append(f"{label} score {value}% below minimum {minimum}%")
    return {"factors": factors, "quality_pct": quality,
            "valuation_pct": valuation, "timing_pct": timing,
            "combined_pct": combined, "vetoes": vetoes,
            "verdict": "NO-TRADE" if reasons else "PLAN-ALLOWED",
            "reasons": reasons,
            "note": "Confluence and vetoes reduce avoidable mistakes. "
                    "Nothing here is bulletproof and no score guarantees "
                    "a return."}


def print_scorecard(card):
    print(f"  confluence: quality {card['quality_pct']}% | valuation "
          f"{card['valuation_pct']}% | timing {card['timing_pct']}% | "
          f"combined {card['combined_pct']}% -> {card['verdict']}")
    for f in card["factors"]:
        print(f"    [{f['status']:7}] {f['side']}: {f['factor']} "
              f"({f['points']}/{f['max']}) - {f['detail']}")
    for reason in card["reasons"]:
        print(f"    NO-TRADE reason: {reason}")
    print(f"  {card['note']}")


def screen(rows, cfg, limit=15):
    """Rank liquid, profitable, dividend-paying names. Returns candidate
    dicts with score and flags. A high score means 'worth researching',
    never 'buy this'."""
    vcfg = value_cfg(cfg)
    medians = universe_medians(rows)
    candidates = []
    for row in rows:
        pe, yld, close = (row.get("price_earnings_ttm"),
                          row.get("dividends_yield_current"), row.get("close"))
        if not close or not pe or pe <= 0 or pe > vcfg["screen_max_pe"]:
            continue
        if (yld or 0) < vcfg["screen_min_yield_pct"]:
            continue
        if turnover(row) < vcfg["screen_min_turnover_aed"]:
            continue
        if (row.get("net_income_ttm") or 0) <= 0:
            continue
        high52 = row.get("price_52_week_high") or close
        below_high_pct = (1 - close / high52) * 100 if high52 else 0
        above_200 = bool(row.get("SMA200") and close > row["SMA200"])
        # Transparent score: cheaper, higher yield, more room to the
        # 52-week high, and an intact long trend each add points.
        score = (max(0, vcfg["screen_max_pe"] - pe) * 2
                 + min(yld, 10) * 2
                 + min(below_high_pct, 40) * 0.5
                 + (10 if above_200 else 0)
                 + min(row.get("return_on_equity") or 0, 25) * 0.4)
        flags = []
        if pe < 5:
            flags.append("very low P/E: cheap, or earnings expected to fall - "
                         "read the last results before anything else")
        if not above_200:
            flags.append("below 200-day average: long trend is down; "
                         "falling-knife risk, stage entries wider")
        if below_high_pct < 5:
            flags.append("near 52-week high: little margin of safety left")
        if (row.get("debt_to_equity") or 0) > 1.5:
            flags.append("debt/equity above 1.5: check leverage in the "
                         "financial statements (normal for banks, not for all)")
        if turnover(row) < 3 * vcfg["screen_min_turnover_aed"]:
            flags.append("thin turnover: entering/exiting size will move "
                         "the price; keep tranches small")
        candidates.append({
            "symbol": row["symbol"], "description": row.get("description"),
            "sector": row.get("sector"), "close": close,
            "pe_ttm": round(pe, 2),
            "pb": round(row["price_book_ratio"], 2)
                  if row.get("price_book_ratio") else None,
            "yield_pct": round(yld, 2),
            "roe_pct": round(row["return_on_equity"], 1)
                       if row.get("return_on_equity") else None,
            "below_52w_high_pct": round(below_high_pct, 1),
            "above_sma200": above_200,
            "turnover_aed": round(turnover(row)),
            "score": round(score, 1), "flags": flags,
            "scorecard": confluence_scorecard(row, cfg, medians),
        })
    # Rank by confluence combined score; vetoed names sink to the bottom
    # and are labelled, never silently dropped or promoted.
    candidates.sort(key=lambda c: (bool(c["scorecard"]["vetoes"]),
                                   -c["scorecard"]["combined_pct"]))
    return candidates[:limit]


def make_plan(symbol, row, cfg, portfolio_aed=None, weight_pct=None,
              today=None, medians=None):
    """Staged-entry, take-profit and stop framework for one name."""
    vcfg = value_cfg(cfg)
    exchange, _ = uc.split_symbol(symbol)
    close, eps, pe = (row.get("close"),
                      row.get("earnings_per_share_diluted_ttm"),
                      row.get("price_earnings_ttm"))
    if not close:
        raise ValueError(f"no price for {symbol}")
    portfolio_aed = portfolio_aed or vcfg["portfolio_aed"]
    weight_pct = weight_pct or vcfg["target_weight_pct"]
    budget = portfolio_aed * weight_pct / 100.0
    tranches = []
    for fraction, dip in zip(vcfg["tranches"], vcfg["tranche_dips_pct"]):
        price = uc.round_to_tick(close * (1 - dip / 100.0), exchange, "down")
        amount = budget * fraction
        shares = int(amount // price)
        tranches.append({"fraction": fraction, "trigger_price": price,
                         "dip_below_first_pct": dip, "amount_aed": round(amount, 2),
                         "shares": shares,
                         "est_charges_aed": round(
                             uc.charges_aed(shares * price, exchange, cfg), 2)})
    bands = []
    if eps and eps > 0 and pe:
        for label, multiple in (("no re-rating (today's P/E)", round(pe, 1)),
                                ("mild re-rating (+2 P/E)", round(pe + 2, 1)),
                                ("strong re-rating (+4 P/E)", round(pe + 4, 1))):
            band = uc.round_to_tick(eps * multiple, exchange, "nearest")
            bands.append({"scenario": label, "pe_multiple": multiple,
                          "price": band,
                          "gain_vs_entry_pct": round((band / close - 1) * 100, 1)})
    today = today or uc.now_gst().date()
    return {
        "symbol": symbol, "mode": "value", "paper": True,
        "planned_on": today.isoformat(), "entry_ref": close,
        "pe_ttm": round(pe, 2) if pe else None, "eps_ttm": eps,
        "yield_pct": round(row["dividends_yield_current"], 2)
                     if row.get("dividends_yield_current") else None,
        "portfolio_aed": portfolio_aed, "target_weight_pct": weight_pct,
        "position_budget_aed": round(budget, 2),
        "tranches": tranches,
        "take_profit_bands": bands,
        "take_profit_rules": [
            f"Trim about a third if gain exceeds +{vcfg['trim_gain_pct']}% "
            "or the position grows past "
            f"{vcfg['max_weight_pct']}% of the portfolio; let the rest run.",
            "At the strong re-rating band, re-underwrite the thesis before "
            "holding for more: the cheapness you bought may be gone.",
            "Dividends: reinvest into the next tranche or the next "
            "candidate rather than spending them, if building is the goal.",
        ],
        "stops": {
            "thesis_break_checklist": THESIS_BREAK_CHECKLIST,
            "price_stop": uc.round_to_tick(
                close * (1 - vcfg["price_stop_pct"] / 100.0), exchange, "down"),
            "price_stop_pct": vcfg["price_stop_pct"],
            "note": "Two different tools. The thesis stop protects against "
                    "being wrong about the company; the wide price stop "
                    "protects against being wrong about everything. Tight "
                    "price stops fight long-term holding: normal UAE "
                    "volatility will shake you out of good positions.",
        },
        "guardrails": {"max_weight_pct": vcfg["max_weight_pct"],
                       "max_sector_pct": vcfg["max_sector_pct"]},
        "review": {
            "next_results_review": (today + dt.timedelta(
                days=vcfg["review_days"])).isoformat(),
            "next_thesis_review": (today + dt.timedelta(
                days=vcfg["thesis_review_days"])).isoformat(),
            "cadence": f"results every ~{vcfg['review_days']} days, full "
                       f"thesis re-underwrite every "
                       f"~{vcfg['thesis_review_days']} days; hold horizon "
                       "months to years, not days",
        },
        "scorecard": confluence_scorecard(row, cfg, medians),
        "notes": [
            "P/E bands are scenarios at today's EPS, not forecasts. If EPS "
            "falls, every band falls with it.",
            "Verify TTM figures against official DFM efsah / ADX "
            "disclosures; scanner sector labels can be wrong.",
            "Staged entries exist because nobody picks the bottom: if the "
            "price rises instead, you hold a smaller position in a working "
            "idea rather than none.",
        ],
    }


def holding_summary(holding, price, cfg, portfolio_value=None, today=None):
    """Weight, gain incl. estimated exit charges, stop/band distances."""
    vcfg = value_cfg(cfg)
    exchange, _ = uc.split_symbol(holding["symbol"])
    shares = sum(t["shares"] for t in holding["tranches"])
    cost = sum(t["shares"] * t["price"] for t in holding["tranches"])
    avg_cost = cost / shares if shares else 0
    value = shares * price
    exit_charges = uc.charges_aed(value, exchange, cfg)
    entry_charges = sum(t.get("charges_aed", 0) for t in holding["tranches"])
    gain = value - cost - exit_charges - entry_charges
    weight = (100 * value / portfolio_value) if portfolio_value else None
    actions = []
    if weight is not None and weight > vcfg["max_weight_pct"]:
        excess = value - portfolio_value * vcfg["max_weight_pct"] / 100.0
        actions.append(f"weight {weight:.1f}% above max "
                       f"{vcfg['max_weight_pct']}%: trim about "
                       f"{int(excess // price)} shares to restore guardrail")
    if avg_cost and (price / avg_cost - 1) * 100 >= vcfg["trim_gain_pct"]:
        actions.append(f"gain above +{vcfg['trim_gain_pct']}%: plan says "
                       "consider trimming about a third")
    price_stop = holding.get("price_stop") or uc.round_to_tick(
        avg_cost * (1 - vcfg["price_stop_pct"] / 100.0), exchange, "down")
    if price <= price_stop:
        actions.append(f"PRICE STOP HIT ({price_stop}): re-underwrite the "
                       "thesis today; holding past it needs a written reason")
    for band in holding.get("take_profit_bands", []):
        if price >= band["price"]:
            actions.append(f"take-profit band reached: {band['scenario']} "
                           f"at {band['price']}")
    next_review = holding.get("next_review")
    if next_review and today and today.isoformat() >= next_review:
        actions.append(f"review due ({next_review}): results + thesis checklist")
    if not actions:
        actions.append("hold: inside guardrails, no band or stop reached")
    # --- add / hold / sell-down / exit verdict (ground rules) ---
    def sell_down(sell, reason):
        sell = max(1, min(sell, shares))
        proceeds = sell * price
        sell_charges = uc.charges_aed(proceeds, exchange, cfg)
        alloc_entry = entry_charges * sell / shares if shares else 0
        return {"action": "sell-down", "reason": reason,
                "sell_shares": sell, "remaining_shares": shares - sell,
                "realised_profit_net_aed": round(
                    proceeds - sell * avg_cost - sell_charges
                    - alloc_entry, 2),
                "sell_charges_aed": round(sell_charges, 2),
                "avg_cost_unchanged": round(avg_cost, 3),
                "price_stop_for_remainder": price_stop}

    band_hit = any(price >= b["price"]
                   for b in holding.get("take_profit_bands", []))
    if price <= price_stop:
        verdict = {"action": "exit",
                   "reason": f"price stop {price_stop} hit; exit unless a "
                             "written thesis re-underwrite says otherwise"}
    elif weight is not None and weight > vcfg["max_weight_pct"]:
        excess = value - portfolio_value * vcfg["max_weight_pct"] / 100.0
        verdict = sell_down(int(excess // price),
                            f"weight {weight:.1f}% above max "
                            f"{vcfg['max_weight_pct']}% cap")
    elif band_hit or (avg_cost and
                      (price / avg_cost - 1) * 100
                      >= vcfg["trim_gain_pct"]):
        verdict = sell_down(shares // 3 or 1,
                            "take-profit band / trim-gain rule reached; "
                            "book profit on about a third, keep the rest")
    else:
        # Add only inside planned tranche zones and under the weight
        # cap; conditional on a fresh confluence scorecard passing.
        dips = vcfg.get("tranche_dips_pct") or [0]
        next_dip = dips[min(len(holding["tranches"]), len(dips) - 1)]
        trigger = avg_cost * (1 - next_dip / 100.0) if avg_cost else None
        room_aed = None
        if portfolio_value:
            room_aed = (portfolio_value * vcfg["max_weight_pct"] / 100.0
                        - value)
        if trigger and price <= trigger and room_aed and room_aed > price:
            verdict = {"action": "add",
                       "reason": f"price at/below next tranche trigger "
                                 f"{trigger:.3f} and weight under cap; "
                                 "conditional on a fresh quality+valuation"
                                 "+timing scorecard still passing "
                                 "(value.py plan)",
                       "add_shares_max": int(room_aed // price),
                       "max_weight_pct": vcfg["max_weight_pct"]}
        elif avg_cost and price < avg_cost:
            verdict = {"action": "hold",
                       "reason": "below average cost but not at a planned "
                                 "tranche trigger: adding here would be "
                                 "unplanned averaging down, blocked"}
        else:
            verdict = {"action": "hold",
                       "reason": "no add, sell-down or exit trigger fired"}
    return {"symbol": holding["symbol"], "shares": shares,
            "avg_cost": round(avg_cost, 3), "price": price,
            "value_aed": round(value, 2),
            "gain_aed_incl_charges": round(gain, 2),
            "gain_pct": round(100 * gain / cost, 2) if cost else None,
            "weight_pct": round(weight, 2) if weight is not None else None,
            "price_stop": price_stop, "actions": actions,
            "verdict": verdict}


def print_plan(plan):
    print(f"\n{plan['symbol']} value-hold plan (paper; price "
          f"{plan['entry_ref']}, P/E {plan['pe_ttm']}, EPS TTM "
          f"{plan['eps_ttm']}, yield {plan['yield_pct']}%)")
    print(f"  position budget {uc.fmt_aed(plan['position_budget_aed'])} = "
          f"{plan['target_weight_pct']}% of stated portfolio "
          f"{uc.fmt_aed(plan['portfolio_aed'])} (example unless you set it)")
    for i, t in enumerate(plan["tranches"], 1):
        print(f"  tranche {i}: {t['fraction']:.0%} at {t['trigger_price']} "
              f"({t['dip_below_first_pct']}% below first) = {t['shares']} "
              f"shares, {uc.fmt_aed(t['amount_aed'])}, est. charges "
              f"{uc.fmt_aed(t['est_charges_aed'])}")
    for band in plan["take_profit_bands"]:
        print(f"  take-profit scenario: {band['scenario']} -> {band['price']} "
              f"({band['gain_vs_entry_pct']:+.1f}% vs entry)")
    for rule in plan["take_profit_rules"]:
        print(f"  rule: {rule}")
    print(f"  price stop {plan['stops']['price_stop']} "
          f"(-{plan['stops']['price_stop_pct']}%); thesis-break checklist:")
    for item in plan["stops"]["thesis_break_checklist"]:
        print(f"    - {item}")
    print(f"  {plan['stops']['note']}")
    print(f"  guardrails: max {plan['guardrails']['max_weight_pct']}% per "
          f"stock, {plan['guardrails']['max_sector_pct']}% per sector")
    print(f"  reviews: results {plan['review']['next_results_review']}, "
          f"thesis {plan['review']['next_thesis_review']} "
          f"({plan['review']['cadence']})")
    for note in plan["notes"]:
        print(f"  ! {note}")
    if plan.get("scorecard"):
        print_scorecard(plan["scorecard"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("screen")
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--offline", help="scanner JSON fixture, no network")
    for name in ("snapshot", "plan"):
        p = sub.add_parser(name)
        p.add_argument("symbol")
        p.add_argument("--offline", help="scanner JSON fixture, no network")
    sub.choices["plan"].add_argument("--portfolio-aed", type=float)
    sub.choices["plan"].add_argument("--weight-pct", type=float)
    sub.choices["plan"].add_argument(
        "--override", action="store_true",
        help="produce the plan despite a NO-TRADE verdict (printed loudly)")
    p = sub.add_parser("add")
    p.add_argument("symbol")
    p.add_argument("--shares", type=int, required=True)
    p.add_argument("--price", type=float, required=True)
    p.add_argument("--date", help="YYYY-MM-DD, default today (GST)")
    p = sub.add_parser("check")
    p.add_argument("--offline", help="scanner JSON fixture, no network")
    args = ap.parse_args(argv)
    cfg = uc.load_config()
    vcfg = value_cfg(cfg)

    if args.cmd == "screen":
        rows = uc.scanner_query(columns=COLUMNS, limit=250, sort_by="volume",
                                offline=args.offline)
        found = screen(rows, cfg, limit=args.limit)
        print(f"Value screen: P/E <= {vcfg['screen_max_pe']}, yield >= "
              f"{vcfg['screen_min_yield_pct']}%, turnover >= "
              f"{uc.fmt_aed(vcfg['screen_min_turnover_aed'])}/day, "
              "profitable TTM. Ranked for research, not a buy list.")
        for c in found:
            print(f"\n{c['symbol']} {c['description']} ({c['sector']}) "
                  f"score {c['score']}")
            print(f"  price {c['close']} | P/E {c['pe_ttm']} | P/B {c['pb']} "
                  f"| yield {c['yield_pct']}% | ROE {c['roe_pct']}% | "
                  f"{c['below_52w_high_pct']}% below 52w high | above "
                  f"SMA200: {c['above_sma200']}")
            for flag in c["flags"]:
                print(f"  ! {flag}")
            card = c["scorecard"]
            print(f"  confluence quality {card['quality_pct']}% | "
                  f"valuation {card['valuation_pct']}% | timing "
                  f"{card['timing_pct']}% | combined "
                  f"{card['combined_pct']}% -> {card['verdict']}")
            for reason in card["reasons"]:
                print(f"  NO-TRADE reason: {reason}")
        if not found:
            print("No names pass the screen today. Loosen thresholds in "
                  "config under \"value\" if that is deliberate.")
        return 0

    if args.cmd in ("snapshot", "plan"):
        symbol = uc.normalize_symbol(args.symbol)
        rows = uc.scanner_query(columns=COLUMNS, tickers=[symbol],
                                offline=args.offline)
        if not rows:
            print(f"No scanner data for {symbol}")
            return 1
        row = rows[0]
        if args.cmd == "snapshot":
            print(f"\n{symbol} - {row.get('description')} ({row.get('sector')})")
            print(f"  price {row.get('close')} | market cap "
                  f"{fmt_big(row.get('market_cap_basic'))} | P/E TTM "
                  f"{row.get('price_earnings_ttm') and round(row['price_earnings_ttm'], 2)} "
                  f"| P/B {row.get('price_book_ratio') and round(row['price_book_ratio'], 2)} "
                  f"| yield {row.get('dividends_yield_current') and round(row['dividends_yield_current'], 2)}%")
            print(f"  revenue TTM {fmt_big(row.get('total_revenue_ttm'))} | "
                  f"net income TTM {fmt_big(row.get('net_income_ttm'))} | "
                  f"EPS {row.get('earnings_per_share_diluted_ttm')} | ROE "
                  f"{row.get('return_on_equity') and round(row['return_on_equity'], 1)}% "
                  f"| debt/equity {row.get('debt_to_equity') and round(row['debt_to_equity'], 2)}")
            print(f"  52w {row.get('price_52_week_low')}-"
                  f"{row.get('price_52_week_high')} | SMA50 "
                  f"{row.get('SMA50') and round(row['SMA50'], 3)} | SMA200 "
                  f"{row.get('SMA200') and round(row['SMA200'], 3)} | "
                  f"1y perf {row.get('Perf.Y') and round(row['Perf.Y'], 1)}%")
            print("  TTM snapshot from unofficial data; confirm on DFM "
                  "efsah / ADX disclosures.")
            return 0
        medians = None
        if not args.offline:
            try:
                universe = uc.scanner_query(columns=COLUMNS, limit=250,
                                            sort_by="volume")
                medians = universe_medians(universe)
            except Exception:
                medians = None
        plan = make_plan(symbol, row, cfg,
                         portfolio_aed=args.portfolio_aed,
                         weight_pct=args.weight_pct, medians=medians)
        card = plan["scorecard"]
        if card["verdict"] == "NO-TRADE" and not args.override:
            print(f"\n{symbol}: NO-TRADE. Quality, valuation and timing "
                  "confluence minimums not met; no plan generated.")
            print_scorecard(card)
            print("Re-run with --override only if you consciously accept "
                  "every reason above.")
            return 2
        if card["verdict"] == "NO-TRADE":
            print(f"\nWARNING: --override used despite NO-TRADE verdict "
                  f"for {symbol}. Reasons stand:")
            for reason in card["reasons"]:
                print(f"  ! {reason}")
        print_plan(plan)
        return 0

    if args.cmd == "add":
        symbol = uc.normalize_symbol(args.symbol)
        exchange, _ = uc.split_symbol(symbol)
        book = uc.read_json(uc.state_path("value-portfolio.json"),
                            {"holdings": []})
        fundamentals = {}
        try:
            rows = uc.scanner_query(columns=COLUMNS, tickers=[symbol])
            if rows:
                fundamentals = {k: rows[0].get(k) for k in (
                    "net_income_ttm", "earnings_per_share_diluted_ttm",
                    "dividends_yield_current", "price_earnings_ttm",
                    "net_margin_ttm", "return_on_equity")}
        except Exception:
            fundamentals = {}
        today = (dt.date.fromisoformat(args.date) if args.date
                 else uc.now_gst().date())
        tranche = {"date": today.isoformat(), "shares": args.shares,
                   "price": args.price,
                   "charges_aed": round(uc.charges_aed(
                       args.shares * args.price, exchange, cfg), 2)}
        for holding in book["holdings"]:
            if holding["symbol"] == symbol:
                holding["tranches"].append(tranche)
                if fundamentals and not holding.get("fundamentals_at_entry"):
                    holding["fundamentals_at_entry"] = fundamentals
                break
        else:
            book["holdings"].append({
                "symbol": symbol, "tranches": [tranche],
                "price_stop": uc.round_to_tick(
                    args.price * (1 - vcfg["price_stop_pct"] / 100.0),
                    exchange, "down"),
                "next_review": (today + dt.timedelta(
                    days=vcfg["review_days"])).isoformat(),
                "fundamentals_at_entry": fundamentals,
            })
        uc.write_json(uc.state_path("value-portfolio.json"), book)
        print(f"Recorded paper tranche {args.shares} x {symbol} @ "
              f"{args.price} in trader-ae/value-portfolio.json "
              "(record only; no order sent)")
        return 0

    if args.cmd == "check":
        book = uc.read_json(uc.state_path("value-portfolio.json"),
                            {"holdings": []})
        if not book["holdings"]:
            print("No holdings in trader-ae/value-portfolio.json. "
                  "Record one: value.py add DFM:EMAAR --shares 100 --price 14.48")
            return 0
        symbols = [h["symbol"] for h in book["holdings"]]
        rows = uc.scanner_query(columns=COLUMNS, tickers=symbols,
                                offline=args.offline)
        prices = {r["symbol"]: r.get("close") for r in rows}
        total = sum(sum(t["shares"] for t in h["tranches"]) *
                    (prices.get(h["symbol"]) or 0) for h in book["holdings"])
        cash = book.get("cash_aed", 0)
        portfolio_value = total + cash
        today = uc.now_gst().date()
        print(f"Portfolio value {uc.fmt_aed(portfolio_value)} "
              f"(holdings {uc.fmt_aed(total)} + cash {uc.fmt_aed(cash)})")
        for holding in book["holdings"]:
            price = prices.get(holding["symbol"])
            if not price:
                print(f"{holding['symbol']}: no price available")
                continue
            s = holding_summary(holding, price, cfg,
                                portfolio_value=portfolio_value, today=today)
            print(f"\n{s['symbol']}: {s['shares']} shares, avg cost "
                  f"{s['avg_cost']}, price {s['price']}, value "
                  f"{uc.fmt_aed(s['value_aed'])} ({s['weight_pct']}% weight), "
                  f"gain incl. charges {uc.fmt_aed(s['gain_aed_incl_charges'])} "
                  f"({s['gain_pct']:+.2f}%), price stop {s['price_stop']}")
            for action in s["actions"]:
                print(f"  {action}")
            print(f"  VERDICT: {s['verdict']['action'].upper()} - "
                  f"{s['verdict']['reason']}")
            entry_f = holding.get("fundamentals_at_entry") or {}
            now_row = next((r for r in rows
                            if r["symbol"] == holding["symbol"]), {})
            for label, key in (("net income TTM", "net_income_ttm"),
                               ("EPS TTM",
                                "earnings_per_share_diluted_ttm")):
                old, new = entry_f.get(key), now_row.get(key)
                if old and new:
                    change = (new / old - 1) * 100
                    flag = ("  THESIS CHECK: down sharply since entry"
                            if change <= -25 else "")
                    print(f"  {label} vs entry snapshot: {change:+.1f}%{flag}")
            old_y, new_y = (entry_f.get("dividends_yield_current"),
                            now_row.get("dividends_yield_current"))
            if old_y and new_y is not None and new_y < old_y * 0.6:
                print(f"  THESIS CHECK: yield {old_y:.2f}% -> {new_y:.2f}%: "
                      "possible dividend cut; verify on disclosures")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
