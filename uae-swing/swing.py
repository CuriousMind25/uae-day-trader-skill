#!/usr/bin/env python3
"""Swing mode for DFM/ADX: hold days to weeks on daily bars.

Subcommands:
  plan SYMBOL     entry zone, ATR/swing-low stop, take-profit ladder
                  (partial at 1R, partial at 2R, trailing stop after),
                  expected hold in trading days, time stop, sizing from
                  max loss including charges. Saves trader-ae/swing.json.
  scan            swing setups across symbols (or the most active names)
  check           review saved plans: price vs entry/stop/targets, days
                  held, stop/target/time-stop status, trailing-stop update
  replay SYMBOL   replay the 20-day breakout swing rule on daily history,
                  gross and net of UAE charges. Honest odds, not a promise.

Paper/ticket only: nothing here places an order or asks for credentials.
Data is TradingView's unofficial free endpoints; it can lag or break.
A setup is a chart matching a rule, not a recommendation. Not financial
advice. Swing trades are held overnight and over weekends: gap risk is
real, and a stop cannot execute while a stock is locked limit-down
(currently -5% temporary limit; see README).
"""
import argparse
import datetime as dt
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uae_common as uc

# EXAMPLE defaults only; override under "swing" in trader-ae/config.json.
SWING_DEFAULTS = {
    "max_loss_aed": 400,          # example only
    "atr_stop_mult": 2.0,
    "tp1_r": 1.0, "tp1_fraction": 0.34,
    "tp2_r": 2.0, "tp2_fraction": 0.33,
    "trail_atr_mult": 2.0,        # trailing stop for the remainder
    "time_stop_sessions": 10,     # exit/review if no progress by then
    "max_hold_sessions": 30,
    "benchmark": "DFM:DFMGI",     # relative-strength benchmark (DFM index)
    # Confluence gate (fundamental AND technical must pass). Strict by
    # default; unknowns score zero, never assumed pass.
    "min_technical_pct": 60,
    "min_fundamental_pct": 50,
    "min_combined_pct": 60,
    "max_pe": 25,                 # above this the fundamental gate fails
    "min_market_cap_aed": 1000000000,
    "min_turnover_aed": 1000000,
}

FUND_COLUMNS = ["name", "description", "exchange", "close", "sector",
                "market_cap_basic", "price_earnings_ttm", "price_book_ratio",
                "dividends_yield_current", "net_income_ttm",
                "total_revenue_ttm", "net_margin_ttm", "return_on_equity",
                "debt_to_equity", "average_volume_10d_calc"]


def swing_cfg(cfg):
    merged = dict(SWING_DEFAULTS)
    merged.update(cfg.get("swing") or {})
    return merged


def bar_date(bar):
    return dt.datetime.fromtimestamp(bar["ts"], uc.GST).date()


def swing_setups(bars):
    """Daily-bar swing setups on the last bar. Rule matches, not advice."""
    if len(bars) < 55:
        return []
    closes = [b["c"] for b in bars]
    last, prev = bars[-1], bars[-2]
    found = []
    for period in (20, 50):
        prior_high = max(b["h"] for b in bars[-period - 1:-1])
        if last["c"] > prior_high:
            found.append({"setup": f"{period}-day closing-high breakout",
                          "level": round(prior_high, 3)})
    for period in (20, 50):
        avg = uc.sma(closes, period)
        avg_prev = uc.sma(closes[:-5], period)
        if avg and avg_prev and avg > avg_prev:  # rising average
            if prev["l"] <= avg * 1.01 and last["c"] > avg and last["c"] > prev["c"]:
                found.append({"setup": f"pullback to rising {period}-day average",
                              "level": round(avg, 3)})
    for hit in uc.daily_setups(bars):
        if "bull flag" in hit["setup"] or "oversold" in hit["setup"]:
            found.append(hit)
    return found


def relative_strength(bars, benchmark_bars, sessions=20):
    """Stock % return minus benchmark % return over `sessions` days."""
    if len(bars) <= sessions or len(benchmark_bars) <= sessions:
        return None
    stock = bars[-1]["c"] / bars[-1 - sessions]["c"] - 1
    bench = benchmark_bars[-1]["c"] / benchmark_bars[-1 - sessions]["c"] - 1
    return round((stock - bench) * 100, 2)


def _factor(side, name, status, detail, points, maximum):
    return {"side": side, "factor": name, "status": status,
            "detail": detail, "points": points, "max": maximum}


def confluence_scorecard(symbol, bars, cfg, fundamentals=None,
                         benchmark_bars=None, stop=None):
    """Fundamental + technical confluence scorecard with hard vetoes.

    Every factor is pass/fail/unknown with its actual numbers. Unknowns
    score zero. This reduces avoidable mistakes; it cannot make a trade
    safe or guarantee anything. Returns dict with factors, subscores,
    vetoes and verdict TRADE-PLAN-ALLOWED or NO-TRADE.
    """
    scfg = swing_cfg(cfg)
    closes = [b["c"] for b in bars]
    close = closes[-1]
    atr14 = uc.atr(bars, 14) or 0
    factors, vetoes = [], []

    # --- technical ---
    sma20, sma50 = uc.sma(closes, 20), uc.sma(closes, 50)
    sma200 = uc.sma(closes, 200) if len(closes) >= 200 else None
    trend_bits = [close > sma20, close > sma50, sma20 > sma50]
    if sma200:
        trend_bits.append(close > sma200)
    trend_pts = round(20 * sum(trend_bits) / len(trend_bits))
    factors.append(_factor(
        "technical", "trend (price vs 20/50/200-day averages)",
        "pass" if trend_pts >= 15 else "fail",
        f"close {close}, SMA20 {sma20:.3f}, SMA50 {sma50:.3f}"
        + (f", SMA200 {sma200:.3f}" if sma200 else ", SMA200 unavailable"),
        trend_pts, 20))
    setups = swing_setups(bars)
    factors.append(_factor(
        "technical", "setup quality",
        "pass" if setups else "fail",
        ", ".join(s["setup"] for s in setups) or "no swing setup today",
        15 if setups else 0, 15))
    rsi14 = uc.rsi(closes)
    if rsi14 is None:
        factors.append(_factor("technical", "RSI zone", "unknown",
                               "not enough bars", 0, 10))
    else:
        ok = 45 <= rsi14 <= 75
        factors.append(_factor(
            "technical", "RSI zone (45-75 preferred)",
            "pass" if ok else "fail", f"RSI14 {rsi14:.1f}",
            10 if ok else (5 if 35 <= rsi14 < 45 or 75 < rsi14 <= 82 else 0),
            10))
        if rsi14 > 85:
            vetoes.append(f"RSI14 {rsi14:.1f} above 85: chasing exhaustion")
    vols = [b["v"] for b in bars[-21:-1]]
    avg_vol = sum(vols) / len(vols) if vols else 0
    rel_vol = bars[-1]["v"] / avg_vol if avg_vol else None
    if rel_vol is None:
        factors.append(_factor("technical", "volume confirmation",
                               "unknown", "no volume data", 0, 10))
    else:
        factors.append(_factor(
            "technical", "volume vs 20-day average",
            "pass" if rel_vol >= 1.0 else "fail",
            f"last session {rel_vol:.2f}x average",
            10 if rel_vol >= 1.2 else (7 if rel_vol >= 1.0 else
                                       (4 if rel_vol >= 0.7 else 0)), 10))
    rs = relative_strength(bars, benchmark_bars) if benchmark_bars else None
    if rs is None:
        factors.append(_factor("technical", "relative strength 20d",
                               "unknown", "benchmark unavailable", 0, 10))
    else:
        factors.append(_factor(
            "technical", "relative strength 20d vs benchmark",
            "pass" if rs > 0 else "fail", f"{rs:+.2f}%",
            10 if rs > 2 else (7 if rs > 0 else 0), 10))
    if stop and atr14:
        dist_atr = (close - stop) / atr14
        exchange, _ = uc.split_symbol(symbol)
        charges = uc.round_trip_charges_aed(500 * close, 500 * stop,
                                            exchange, cfg)
        charge_share = charges / (500 * (close - stop)) * 100
        ok = dist_atr >= 1.0 and charge_share <= 25
        factors.append(_factor(
            "technical", "stop distance vs ATR and charges (cost rule)",
            "pass" if ok else "fail",
            f"stop {dist_atr:.2f}x ATR away; round-trip charges about "
            f"{charge_share:.1f}% of risk on 500 shares",
            10 if ok else 0, 10))
        if dist_atr < 0.8:
            vetoes.append("stop closer than 0.8x ATR: noise and charges "
                          "dominate the trade")
    else:
        factors.append(_factor("technical", "stop distance vs ATR",
                               "unknown", "no stop supplied", 0, 10))
    turnover = close * (sum(b["v"] for b in bars[-20:]) / 20)
    liquid = turnover >= scfg["min_turnover_aed"]
    factors.append(_factor(
        "technical", "liquidity (20-day avg turnover)",
        "pass" if liquid else "fail",
        f"about {uc.fmt_aed(turnover)}/day vs floor "
        f"{uc.fmt_aed(scfg['min_turnover_aed'])}",
        10 if liquid else 0, 10))
    if not liquid:
        vetoes.append("below turnover floor: exits will move the price")

    # --- fundamental ---
    row = fundamentals or {}
    net_income = row.get("net_income_ttm")
    if net_income is None:
        factors.append(_factor("fundamental", "TTM earnings positive",
                               "unknown", "no scanner fundamentals", 0, 15))
    else:
        factors.append(_factor(
            "fundamental", "TTM earnings positive",
            "pass" if net_income > 0 else "fail",
            f"net income TTM {uc.fmt_aed(net_income)}",
            15 if net_income > 0 else 0, 15))
        if net_income <= 0:
            vetoes.append("negative TTM earnings: swing long vetoed")
    margin = row.get("net_margin_ttm")
    if margin is None:
        factors.append(_factor("fundamental", "net margin (not collapsing)",
                               "unknown", "field unavailable", 0, 10))
    else:
        factors.append(_factor(
            "fundamental", "net margin (not collapsing)",
            "pass" if margin > 5 else "fail", f"net margin TTM {margin:.1f}%",
            10 if margin > 10 else (6 if margin > 5 else 0), 10))
    pe = row.get("price_earnings_ttm")
    if not pe or pe <= 0:
        factors.append(_factor("fundamental", "P/E not extreme", "unknown",
                               "P/E unavailable or negative earnings", 0, 10))
    else:
        factors.append(_factor(
            "fundamental", "P/E not extreme",
            "pass" if pe <= scfg["max_pe"] else "fail",
            f"P/E TTM {pe:.2f} vs cap {scfg['max_pe']}",
            10 if pe <= 15 else (6 if pe <= scfg["max_pe"] else 0), 10))
    mcap = row.get("market_cap_basic")
    if not mcap:
        factors.append(_factor("fundamental", "market cap minimum",
                               "unknown", "field unavailable", 0, 5))
    else:
        ok = mcap >= scfg["min_market_cap_aed"]
        factors.append(_factor(
            "fundamental", "market cap minimum", "pass" if ok else "fail",
            f"market cap {uc.fmt_aed(mcap)}", 5 if ok else 0, 5))
    factors.append(_factor(
        "fundamental", "event risk in hold window (results/dividend/board)",
        "unknown",
        "not checked by this tool: run uae-disclosures and verify dates "
        "on DFM efsah / ADX before entry; unknown scores zero", 0, 10))

    def pct(side):
        got = sum(f["points"] for f in factors if f["side"] == side)
        top = sum(f["max"] for f in factors if f["side"] == side)
        return round(100 * got / top, 1) if top else 0
    technical_pct, fundamental_pct = pct("technical"), pct("fundamental")
    combined = round(100 * sum(f["points"] for f in factors) /
                     sum(f["max"] for f in factors), 1)
    reasons = list(vetoes)
    if technical_pct < scfg["min_technical_pct"]:
        reasons.append(f"technical score {technical_pct}% below minimum "
                       f"{scfg['min_technical_pct']}%")
    if fundamental_pct < scfg["min_fundamental_pct"]:
        reasons.append(f"fundamental score {fundamental_pct}% below "
                       f"minimum {scfg['min_fundamental_pct']}%")
    if combined < scfg["min_combined_pct"]:
        reasons.append(f"combined score {combined}% below minimum "
                       f"{scfg['min_combined_pct']}%")
    return {"factors": factors, "technical_pct": technical_pct,
            "fundamental_pct": fundamental_pct, "combined_pct": combined,
            "vetoes": vetoes,
            "verdict": "NO-TRADE" if reasons else "PLAN-ALLOWED",
            "reasons": reasons,
            "note": "Confluence and vetoes reduce avoidable mistakes. "
                    "Nothing here is bulletproof and no score guarantees "
                    "a return."}


def print_scorecard(card):
    print(f"  confluence: technical {card['technical_pct']}% | "
          f"fundamental {card['fundamental_pct']}% | combined "
          f"{card['combined_pct']}% -> {card['verdict']}")
    for f in card["factors"]:
        print(f"    [{f['status']:7}] {f['side']}: {f['factor']} "
              f"({f['points']}/{f['max']}) - {f['detail']}")
    for reason in card["reasons"]:
        print(f"    NO-TRADE reason: {reason}")
    print(f"  {card['note']}")


def make_plan(symbol, bars, cfg, benchmark_bars=None, today=None,
              fundamentals=None):
    """Build a swing plan dict from daily bars (oldest first)."""
    scfg = swing_cfg(cfg)
    exchange, _ = uc.split_symbol(symbol)
    if len(bars) < 55:
        raise ValueError(f"need at least 55 daily bars for a swing plan, got {len(bars)}")
    closes = [b["c"] for b in bars]
    entry_ref = bars[-1]["c"]
    atr14 = uc.atr(bars, 14)
    if not atr14:
        raise ValueError("could not compute ATR from bars")
    tick = uc.tick_size(entry_ref, exchange)
    zone_low = uc.round_to_tick(entry_ref - 0.25 * atr14, exchange, "down")
    zone_high = uc.round_to_tick(entry_ref + 0.25 * atr14, exchange, "up")
    atr_stop = entry_ref - scfg["atr_stop_mult"] * atr14
    swing_low = min(b["l"] for b in bars[-10:])
    structure_stop = swing_low - tick
    # Tighter of the two, but never closer than 1 ATR (noise stops out).
    stop = max(atr_stop, structure_stop)
    if entry_ref - stop < atr14:
        stop = entry_ref - atr14
    stop = uc.round_to_tick(stop, exchange, "down")
    risk_per_share = round(entry_ref - stop, 3)
    if risk_per_share <= 0:
        raise ValueError("stop is not below entry; no swing plan")
    ladder = []
    for label, r_mult, fraction in (
            ("take-profit 1", scfg["tp1_r"], scfg["tp1_fraction"]),
            ("take-profit 2", scfg["tp2_r"], scfg["tp2_fraction"])):
        ladder.append({
            "label": label, "r_multiple": r_mult,
            "price": uc.round_to_tick(entry_ref + r_mult * risk_per_share,
                                      exchange, "up"),
            "sell_fraction": fraction,
        })
    remainder = round(1 - scfg["tp1_fraction"] - scfg["tp2_fraction"], 2)
    # Naive hold estimate: sessions for price to travel to TP2 if it moved
    # half an ATR per session in your favour. A planning ruler, not a forecast.
    travel = scfg["tp2_r"] * risk_per_share
    expected_hold = int(min(max(round(travel / (0.5 * atr14)), 3),
                            scfg["max_hold_sessions"]))
    sizing_cfg = dict(cfg)
    sizing_cfg["max_loss_per_trade_aed"] = scfg["max_loss_aed"]
    sizing = uc.size_position(entry_ref, stop, ladder[1]["price"], exchange,
                              sizing_cfg)
    shares = sizing["shares"]
    for rung in ladder:
        rung["shares"] = int(shares * rung["sell_fraction"])
    today = today or bar_date(bars[-1])
    notes = [
        "Held overnight/weekends: gap risk. A stop cannot execute while "
        f"the stock is locked limit-down (-{cfg['limit_down_pct']}% "
        "temporary limit); the fill can be well below the stop.",
        "Before entry, run uae-disclosures on this symbol: results, "
        "dividend or board-meeting dates inside the hold window change "
        "the risk. Verify dates on DFM efsah / ADX disclosures.",
        "Take-profit ladder is a discipline tool, not a forecast. The "
        "remainder rides a trailing stop; update it only upward.",
    ]
    return {
        "symbol": symbol, "mode": "swing", "paper": True,
        "planned_on": today.isoformat(),
        "last_close": entry_ref, "last_bar_date": bar_date(bars[-1]).isoformat(),
        "atr14": round(atr14, 3),
        "sma20": round(uc.sma(closes, 20), 3), "sma50": round(uc.sma(closes, 50), 3),
        "rsi14": round(uc.rsi(closes), 1) if uc.rsi(closes) else None,
        "setups": swing_setups(bars),
        "relative_strength_20d_pct": (relative_strength(bars, benchmark_bars)
                                      if benchmark_bars else None),
        "entry_zone": [zone_low, zone_high], "entry_ref": entry_ref,
        "stop": stop, "stop_basis": ("structure (10-day swing low)"
                                     if structure_stop >= atr_stop
                                     else f"{scfg['atr_stop_mult']}x ATR"),
        "risk_per_share_aed": risk_per_share,
        "take_profit_ladder": ladder,
        "remainder_fraction": remainder,
        "trailing_stop": {"atr_mult": scfg["trail_atr_mult"],
                          "initial": uc.round_to_tick(
                              entry_ref - scfg["trail_atr_mult"] * atr14,
                              exchange, "down")},
        "expected_hold_sessions": expected_hold,
        "time_stop_sessions": scfg["time_stop_sessions"],
        "max_hold_sessions": scfg["max_hold_sessions"],
        "sizing": sizing, "notes": notes,
        "scorecard": confluence_scorecard(symbol, bars, cfg,
                                          fundamentals=fundamentals,
                                          benchmark_bars=benchmark_bars,
                                          stop=stop),
    }


def review_plan(plan, bars, cfg, today=None):
    """Check a saved swing plan against the latest daily bars."""
    scfg = swing_cfg(cfg)
    exchange, _ = uc.split_symbol(plan["symbol"])
    today = today or bar_date(bars[-1])
    planned = dt.date.fromisoformat(plan["planned_on"])
    held_bars = [b for b in bars if bar_date(b) > planned]
    days_held = len(held_bars)
    price = bars[-1]["c"]
    atr14 = uc.atr(bars, 14) or plan["atr14"]
    highest_close = max([plan["entry_ref"]] + [b["c"] for b in held_bars])
    trail = uc.round_to_tick(highest_close - scfg["trail_atr_mult"] * atr14,
                             exchange, "down")
    status = []
    if price <= plan["stop"]:
        status.append("STOP HIT: price at/below stop; the plan says exit")
    for rung in plan["take_profit_ladder"]:
        if price >= rung["price"]:
            status.append(f"{rung['label'].upper()} REACHED at {rung['price']}: "
                          f"plan says sell {rung['sell_fraction']:.0%}")
    if days_held >= plan["time_stop_sessions"] and price <= plan["entry_ref"]:
        status.append(f"TIME STOP: {days_held} sessions held with no progress "
                      "above entry; plan says exit or formally re-underwrite")
    if days_held >= plan["max_hold_sessions"]:
        status.append(f"MAX HOLD: {days_held} sessions; plan says close or "
                      "convert to a value hold with a written thesis")
    if not status:
        status.append("holding: no stop, target or time-stop trigger")
    # --- add / hold / sell-down / exit verdict (ground rules) ---
    shares = (plan.get("sizing") or {}).get("shares") or 0
    trail_stop = max(trail, plan["stop"])
    verdict = {"action": "hold",
               "reason": "no add, sell-down or exit trigger fired"}
    reached = [r for r in plan["take_profit_ladder"] if price >= r["price"]]
    if price <= plan["stop"] or (
            days_held >= plan["time_stop_sessions"]
            and price <= plan["entry_ref"]) or \
            days_held >= plan["max_hold_sessions"]:
        verdict = {"action": "exit",
                   "reason": "; ".join(status)}
    elif reached and shares:
        rung = reached[-1]
        sell = max(1, int(shares * rung["sell_fraction"]))
        proceeds = sell * price
        sell_charges = uc.charges_aed(proceeds, exchange, cfg)
        entry_charges_alloc = uc.charges_aed(
            sell * plan["entry_ref"], exchange, cfg)
        verdict = {
            "action": "sell-down",
            "reason": f"{rung['label']} reached at {rung['price']}",
            "sell_shares": sell,
            "remaining_shares": shares - sell,
            "realised_profit_net_aed": round(
                proceeds - sell * plan["entry_ref"]
                - sell_charges - entry_charges_alloc, 2),
            "sell_charges_aed": round(sell_charges, 2),
            "updated_stop_for_remainder": trail_stop,
            "next_targets": [r["price"] for r in plan["take_profit_ladder"]
                             if r["price"] > price],
        }
    else:
        fresh = swing_setups(bars)
        # Adding never widens total money at risk beyond the original
        # max loss: headroom only exists once the trailing stop has
        # moved up and freed risk. Unplanned adds into weakness are
        # blocked and labelled averaging down.
        current_risk = shares * max(0.0, plan["entry_ref"] - trail_stop)
        headroom = scfg["max_loss_aed"] - current_risk
        per_share_risk = price - trail_stop
        add_shares = int(headroom // per_share_risk) \
            if per_share_risk > 0 and headroom > 0 else 0
        if fresh and price > plan["entry_ref"] and add_shares > 0:
            new_avg = ((shares * plan["entry_ref"] + add_shares * price)
                       / (shares + add_shares)) if shares else price
            verdict = {
                "action": "add",
                "reason": ("fresh setup (" + fresh[0]["setup"] + ") and "
                           "trailing stop has freed risk headroom; "
                           "conditional on a fresh fundamental+technical "
                           "scorecard still passing (swing.py plan)"),
                "add_shares_max": add_shares,
                "new_average_entry": round(new_avg, 3),
                "stop_unchanged": trail_stop,
                "total_risk_after_aed": round(
                    current_risk + add_shares * per_share_risk, 2),
                "max_loss_cap_aed": scfg["max_loss_aed"],
            }
        elif price < plan["entry_ref"]:
            verdict = {"action": "hold",
                       "reason": "below entry with no fresh setup: adding "
                                 "here would be averaging down, blocked"}
    return {
        "symbol": plan["symbol"], "price": price,
        "entry_ref": plan["entry_ref"],
        "gain_pct": round((price / plan["entry_ref"] - 1) * 100, 2),
        "r_multiple_now": round((price - plan["entry_ref"]) /
                                plan["risk_per_share_aed"], 2),
        "stop": plan["stop"], "days_held_sessions": days_held,
        "trailing_stop_suggestion": trail_stop,
        "status": status, "verdict": verdict,
    }


def replay(bars, exchange, cfg, shares=500):
    """Replay the 20-day breakout swing rule on daily history.

    Entry at next session open after a closing breakout; stop 2x ATR;
    exit at stop, +2R, or after the time stop. One position at a time,
    no look-ahead. Fills assume bar prices; real spreads/gaps are worse.
    """
    scfg = swing_cfg(cfg)
    trades, i = [], 55
    while i < len(bars) - 1:
        prior_high = max(b["h"] for b in bars[i - 20:i])
        if bars[i]["c"] <= prior_high:
            i += 1
            continue
        atr14 = uc.atr(bars[:i + 1], 14)
        entry = bars[i + 1]["o"]
        stop = entry - scfg["atr_stop_mult"] * atr14
        target = entry + scfg["tp2_r"] * (entry - stop)
        exit_price, reason, j = None, "time-stop", i + 1
        while j < min(i + 1 + scfg["max_hold_sessions"], len(bars)):
            bar = bars[j]
            if bar["l"] <= stop:      # stop checked first: pessimistic
                exit_price, reason = min(stop, bar["o"]), "stop"
                break
            if bar["h"] >= target:
                exit_price, reason = target, "target"
                break
            j += 1
        if exit_price is None:
            j = min(i + scfg["max_hold_sessions"], len(bars) - 1)
            exit_price = bars[j]["c"]
        gross = shares * (exit_price - entry)
        charges = uc.round_trip_charges_aed(shares * entry, shares * exit_price,
                                            exchange, cfg)
        trades.append({"entry_date": bar_date(bars[i + 1]).isoformat(),
                       "entry": round(entry, 3), "exit": round(exit_price, 3),
                       "sessions_held": j - i, "reason": reason,
                       "gross_aed": round(gross, 2),
                       "charges_aed": round(charges, 2),
                       "net_aed": round(gross - charges, 2)})
        i = j + 1
    if not trades:
        return {"trades": [], "summary": "no breakout entries in this history"}
    wins = [t for t in trades if t["net_aed"] > 0]
    return {"trades": trades, "summary": {
        "trades": len(trades), "shares_per_trade": shares,
        "win_rate_net_pct": round(100 * len(wins) / len(trades), 1),
        "gross_aed": round(sum(t["gross_aed"] for t in trades), 2),
        "charges_aed": round(sum(t["charges_aed"] for t in trades), 2),
        "net_aed": round(sum(t["net_aed"] for t in trades), 2),
        "avg_sessions_held": round(sum(t["sessions_held"] for t in trades)
                                   / len(trades), 1),
    }}


def _fetch(symbol, args, bars=320):
    return uc.fetch_bars(symbol, "1D", bars=bars, cache_ttl=3600,
                         offline=args.offline)


def print_plan(plan):
    print(f"\n{plan['symbol']} swing plan (paper; last close "
          f"{plan['last_close']} on {plan['last_bar_date']})")
    print(f"  ATR14 {plan['atr14']} | SMA20 {plan['sma20']} | SMA50 "
          f"{plan['sma50']} | RSI14 {plan['rsi14']}"
          + (f" | RS vs benchmark 20d {plan['relative_strength_20d_pct']:+.2f}%"
             if plan["relative_strength_20d_pct"] is not None else ""))
    print("  setups: " + (", ".join(s["setup"] for s in plan["setups"])
                          or "none today - plan is hypothetical"))
    print(f"  entry zone {plan['entry_zone'][0]}-{plan['entry_zone'][1]} | "
          f"stop {plan['stop']} ({plan['stop_basis']}) | risk/share "
          f"AED {plan['risk_per_share_aed']}")
    for rung in plan["take_profit_ladder"]:
        print(f"  {rung['label']} {rung['price']} (+{rung['r_multiple']}R): "
              f"sell {rung['sell_fraction']:.0%} ({rung['shares']} shares)")
    print(f"  remainder {plan['remainder_fraction']:.0%} rides trailing stop "
          f"({plan['trailing_stop']['atr_mult']}x ATR, starts "
          f"{plan['trailing_stop']['initial']})")
    print(f"  expected hold ~{plan['expected_hold_sessions']} sessions | "
          f"time stop {plan['time_stop_sessions']} sessions with no progress | "
          f"max hold {plan['max_hold_sessions']} sessions")
    s = plan["sizing"]
    print(f"  sizing: {s['shares']} shares, {uc.fmt_aed(s['value_aed'])}, "
          f"max loss incl. charges {uc.fmt_aed(s['max_loss_aed'] or 0)} "
          f"(binding: {s['binding_limit']})")
    for note in plan["notes"]:
        print(f"  ! {note}")
    if plan.get("scorecard"):
        print_scorecard(plan["scorecard"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "replay"):
        p = sub.add_parser(name)
        p.add_argument("symbol")
        p.add_argument("--offline", help="daily-bars JSON fixture, no network")
        p.add_argument("--no-write", action="store_true")
    sub.choices["replay"].add_argument("--shares", type=int, default=500)
    sub.choices["plan"].add_argument(
        "--override", action="store_true",
        help="produce the plan despite a NO-TRADE verdict (printed loudly)")
    sub.choices["plan"].add_argument(
        "--offline-fundamentals", help="scanner JSON fixture for fundamentals")
    p = sub.add_parser("scan")
    p.add_argument("--symbols", help="comma list; default most active names")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--offline", help="daily-bars JSON fixture (single symbol)")
    p = sub.add_parser("check")
    p.add_argument("--offline", help="daily-bars JSON fixture, no network")
    args = ap.parse_args(argv)
    cfg = uc.load_config()
    scfg = swing_cfg(cfg)

    if args.cmd == "plan":
        symbol = uc.normalize_symbol(args.symbol)
        bars = _fetch(symbol, args)
        benchmark = None
        if scfg.get("benchmark") and not args.offline:
            try:
                benchmark = uc.fetch_bars(scfg["benchmark"], "1D", bars=80,
                                          cache_ttl=3600)
            except Exception:
                benchmark = None
        fundamentals = None
        try:
            rows = uc.scanner_query(columns=FUND_COLUMNS, tickers=[symbol],
                                    offline=args.offline_fundamentals)
            fundamentals = rows[0] if rows else None
        except Exception as exc:
            print(f"fundamentals unavailable ({exc}); gate will score "
                  "them unknown, which counts against the plan")
        plan = make_plan(symbol, bars, cfg, benchmark_bars=benchmark,
                         fundamentals=fundamentals)
        card = plan["scorecard"]
        if card["verdict"] == "NO-TRADE" and not args.override:
            print(f"\n{symbol}: NO-TRADE. Fundamental and technical "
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
        if not args.no_write:
            saved = uc.read_json(uc.state_path("swing.json"), {"plans": []})
            saved["plans"] = [p for p in saved["plans"]
                              if p["symbol"] != symbol] + [plan]
            uc.write_json(uc.state_path("swing.json"), saved)
            print("Saved to trader-ae/swing.json (paper plan; no order sent)")
        return 0

    if args.cmd == "scan":
        if args.symbols:
            symbols = [uc.normalize_symbol(s) for s in args.symbols.split(",")]
        else:
            rows = uc.scanner_query(limit=args.limit, sort_by="volume")
            symbols = [r["symbol"] for r in rows
                       if r.get("close") and r["close"] >= cfg["min_price_aed"]
                       and (r.get("close") or 0) *
                       (r.get("average_volume_10d_calc") or 0)
                       >= cfg["min_turnover_aed"]]
        for symbol in symbols:
            try:
                bars = _fetch(symbol, args, bars=120)
            except Exception as exc:
                print(f"{symbol}: data error {exc}")
                continue
            hits = swing_setups(bars)
            if hits:
                print(f"{symbol} close {bars[-1]['c']}: " +
                      ", ".join(h["setup"] for h in hits))
            time.sleep(0.3)
        print("Rule matches on daily bars, not recommendations. "
              "Plan each with: swing.py plan SYMBOL")
        return 0

    if args.cmd == "check":
        saved = uc.read_json(uc.state_path("swing.json"), {"plans": []})
        if not saved["plans"]:
            print("No saved swing plans in trader-ae/swing.json. "
                  "Create one: swing.py plan DFM:EMAAR")
            return 0
        for plan in saved["plans"]:
            bars = _fetch(plan["symbol"], args, bars=120)
            review = review_plan(plan, bars, cfg)
            print(f"\n{review['symbol']}: price {review['price']} vs entry "
                  f"{review['entry_ref']} ({review['gain_pct']:+.2f}%, "
                  f"{review['r_multiple_now']:+.2f}R), held "
                  f"{review['days_held_sessions']} sessions, stop "
                  f"{review['stop']}, trailing-stop suggestion "
                  f"{review['trailing_stop_suggestion']}")
            for line in review["status"]:
                print(f"  {line}")
            print(f"  VERDICT: {review['verdict']['action'].upper()} - "
                  f"{review['verdict']['reason']}")
        return 0

    if args.cmd == "replay":
        symbol = uc.normalize_symbol(args.symbol)
        exchange, _ = uc.split_symbol(symbol)
        bars = _fetch(symbol, args, bars=500)
        result = replay(bars, exchange, cfg, shares=args.shares)
        print(f"\n{symbol} swing replay: 20-day breakout, stop "
              f"{scfg['atr_stop_mult']}x ATR, target +{scfg['tp2_r']}R, "
              f"max hold {scfg['max_hold_sessions']} sessions, "
              f"{args.shares} shares/trade, {len(bars)} daily bars")
        for trade in result["trades"][-10:]:
            print(f"  {trade['entry_date']} {trade['entry']} -> "
                  f"{trade['exit']} ({trade['reason']}, "
                  f"{trade['sessions_held']} sessions) net "
                  f"{uc.fmt_aed(trade['net_aed'])}")
        print(f"  summary: {result['summary']}")
        print("  Past rule on past bars, fills at bar prices; gaps, spreads "
              "and limit-locks make live results worse. Not a forecast.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
