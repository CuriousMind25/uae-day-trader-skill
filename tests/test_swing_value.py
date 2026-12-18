import datetime as dt
import unittest

from _load import load_tool
import uae_common as uc

swing_tool = load_tool("uae-swing", "swing")
value_tool = load_tool("uae-value", "value")


def daily_bars(closes, start=dt.date(2026, 8, 3)):
    """Synthetic weekday daily bars from a close series."""
    bars, day = [], start
    for close in closes:
        while day.weekday() >= 5:
            day += dt.timedelta(days=1)
        ts = int(dt.datetime(day.year, day.month, day.day, 15, 0,
                             tzinfo=uc.GST).timestamp())
        bars.append({"ts": ts, "o": close, "h": round(close * 1.01, 3),
                     "l": round(close * 0.99, 3), "c": close, "v": 1000000})
        day += dt.timedelta(days=1)
    return bars


class SwingPlan(unittest.TestCase):
    def setUp(self):
        self.cfg = uc.load_config("/nonexistent/config.json")
        # rising with pullbacks (RSI not pinned at 100), final breakout
        closes = [10 + 0.05 * i + (0.25 if i % 4 == 0 else -0.08)
                  for i in range(79)] + [14.60]
        self.bars = daily_bars(closes)

    def test_plan_shape_and_ladder(self):
        plan = swing_tool.make_plan("DFM:EMAAR", self.bars, self.cfg)
        self.assertLess(plan["stop"], plan["entry_ref"])
        self.assertLess(plan["entry_zone"][0], plan["entry_zone"][1])
        tp1, tp2 = plan["take_profit_ladder"]
        self.assertLess(tp1["price"], tp2["price"])
        self.assertAlmostEqual(tp1["price"] - plan["entry_ref"],
                               plan["risk_per_share_aed"], delta=0.05)
        self.assertAlmostEqual(tp2["price"] - plan["entry_ref"],
                               2 * plan["risk_per_share_aed"], delta=0.05)
        self.assertAlmostEqual(tp1["sell_fraction"] + tp2["sell_fraction"]
                               + plan["remainder_fraction"], 1.0, delta=0.02)
        self.assertTrue(3 <= plan["expected_hold_sessions"] <= 30)
        self.assertEqual(plan["time_stop_sessions"], 10)

    def test_sizing_respects_swing_max_loss_incl_charges(self):
        plan = swing_tool.make_plan("DFM:EMAAR", self.bars, self.cfg)
        self.assertGreater(plan["sizing"]["shares"], 0)
        self.assertLessEqual(plan["sizing"]["max_loss_aed"], 400)  # example cap
        self.assertGreater(plan["sizing"]["est_round_trip_charges_aed"], 20)

    def test_setups_and_relative_strength(self):
        setups = swing_tool.swing_setups(self.bars)
        self.assertTrue(any("breakout" in s["setup"] for s in setups), setups)
        flat = daily_bars([100.0] * 80)
        rs = swing_tool.relative_strength(self.bars, flat)
        self.assertGreater(rs, 0)

    def test_review_stop_target_time(self):
        plan = swing_tool.make_plan("DFM:EMAAR", self.bars, self.cfg)
        later = self.bars + daily_bars([plan["stop"] - 0.5],
                                       start=dt.date(2026, 12, 14))
        review = swing_tool.review_plan(plan, later, self.cfg)
        self.assertTrue(any("STOP HIT" in s for s in review["status"]))
        # 12 flat sessions after planning: time stop, no progress
        flat_after = self.bars + daily_bars(
            [plan["entry_ref"]] * 12, start=dt.date(2026, 12, 14))
        plan2 = dict(plan, planned_on=swing_tool.bar_date(self.bars[-1]).isoformat())
        review2 = swing_tool.review_plan(plan2, flat_after, self.cfg)
        self.assertTrue(any("TIME STOP" in s for s in review2["status"]),
                        review2["status"])
        self.assertGreaterEqual(review2["trailing_stop_suggestion"],
                                plan2["stop"])


class SwingReplay(unittest.TestCase):
    def test_replay_net_below_gross(self):
        cfg = uc.load_config("/nonexistent/config.json")
        bars = daily_bars([10 + 0.08 * i + (0.4 if i % 25 == 24 else 0)
                           for i in range(160)])
        result = swing_tool.replay(bars, "DFM", cfg, shares=500)
        self.assertGreater(result["summary"]["trades"], 0)
        self.assertLess(result["summary"]["net_aed"],
                        result["summary"]["gross_aed"])
        self.assertGreater(result["summary"]["charges_aed"], 0)
        for trade in result["trades"]:
            self.assertAlmostEqual(trade["net_aed"],
                                   trade["gross_aed"] - trade["charges_aed"],
                                   delta=0.02)


def value_row(symbol, pe, yld, close=10.0, sma200=9.0, avg_vol=500000,
              net_income=1e9, roe=15.0, high52=13.0, debt=0.5):
    return {"symbol": symbol, "description": symbol, "sector": "Finance",
            "close": close, "price_earnings_ttm": pe, "price_book_ratio": 1.2,
            "dividends_yield_current": yld, "net_income_ttm": net_income,
            "return_on_equity": roe, "price_52_week_high": high52,
            "SMA200": sma200, "average_volume_10d_calc": avg_vol,
            "debt_to_equity": debt,
            "earnings_per_share_diluted_ttm": close / pe if pe else None}


class ValueScreen(unittest.TestCase):
    def setUp(self):
        self.cfg = uc.load_config("/nonexistent/config.json")

    def test_ranking_and_filters(self):
        rows = [
            value_row("DFM:CHEAP", pe=6, yld=7),
            value_row("ADX:PRICEY", pe=14, yld=2.5),
            value_row("DFM:EXPENSIVE", pe=25, yld=5),      # P/E filtered
            value_row("DFM:THIN", pe=6, yld=7, avg_vol=1000),  # illiquid
            value_row("DFM:LOSS", pe=6, yld=7, net_income=-5e8),
            value_row("DFM:NOYIELD", pe=6, yld=0.5),
        ]
        found = value_tool.screen(rows, self.cfg)
        symbols = [c["symbol"] for c in found]
        self.assertEqual(symbols, ["DFM:CHEAP", "ADX:PRICEY"])
        self.assertGreater(found[0]["score"], found[1]["score"])

    def test_flags(self):
        rows = [value_row("DFM:KNIFE", pe=4, yld=8, sma200=12.0, debt=2.5)]
        found = value_tool.screen(rows, self.cfg)
        flags = " ".join(found[0]["flags"])
        self.assertIn("very low P/E", flags)
        self.assertIn("falling-knife", flags)
        self.assertIn("debt/equity", flags)
        self.assertFalse(found[0]["above_sma200"])


class ValuePlanAndPortfolio(unittest.TestCase):
    def setUp(self):
        self.cfg = uc.load_config("/nonexistent/config.json")
        self.row = value_row("DFM:EMAAR", pe=6.59, yld=7.03, close=14.48,
                             sma200=12.06, high52=17.25)

    def test_plan_tranches_bands_stops(self):
        plan = value_tool.make_plan("DFM:EMAAR", self.row, self.cfg,
                                    portfolio_aed=100000, weight_pct=8,
                                    today=dt.date(2026, 12, 13))
        self.assertEqual(plan["position_budget_aed"], 8000)
        self.assertAlmostEqual(sum(t["fraction"] for t in plan["tranches"]),
                               1.0)
        prices = [t["trigger_price"] for t in plan["tranches"]]
        self.assertTrue(prices[0] > prices[1] > prices[2])
        self.assertTrue(all(t["shares"] > 0 for t in plan["tranches"]))
        bands = plan["take_profit_bands"]
        self.assertEqual(len(bands), 3)
        self.assertTrue(bands[0]["price"] < bands[1]["price"]
                        < bands[2]["price"])
        self.assertAlmostEqual(plan["stops"]["price_stop"], 11.58, delta=0.02)
        self.assertGreaterEqual(len(plan["stops"]["thesis_break_checklist"]), 5)
        self.assertEqual(plan["review"]["next_results_review"], "2027-03-13")
        self.assertEqual(plan["review"]["next_thesis_review"], "2027-12-13")

    def test_holding_summary_weight_trim_and_gain(self):
        holding = {"symbol": "DFM:EMAAR",
                   "tranches": [{"date": "2026-01-05", "shares": 1000,
                                 "price": 10.0, "charges_aed": 39.13}],
                   "price_stop": 8.0, "next_review": "2026-12-01"}
        summary = value_tool.holding_summary(
            holding, price=15.0, cfg=self.cfg, portfolio_value=100000,
            today=dt.date(2026, 12, 13))
        self.assertEqual(summary["avg_cost"], 10.0)
        self.assertEqual(summary["weight_pct"], 15.0)
        # gain = 15000 - 10000 - exit charges - entry charges
        self.assertLess(summary["gain_aed_incl_charges"], 5000)
        self.assertGreater(summary["gain_aed_incl_charges"], 4800)
        actions = " ".join(summary["actions"])
        self.assertIn("trim", actions)          # overweight + big gain
        self.assertIn("review due", actions)

    def test_holding_price_stop(self):
        holding = {"symbol": "ADX:FAB",
                   "tranches": [{"date": "2026-01-05", "shares": 100,
                                 "price": 20.0, "charges_aed": 15.63}],
                   "price_stop": 16.0}
        summary = value_tool.holding_summary(holding, price=15.5,
                                             cfg=self.cfg)
        self.assertTrue(any("PRICE STOP" in a for a in summary["actions"]))


if __name__ == "__main__":
    unittest.main()


GOOD_FUNDAMENTALS = {"net_income_ttm": 5e9, "net_margin_ttm": 25.0,
                     "price_earnings_ttm": 8.0,
                     "market_cap_basic": 5e10}


class SwingConfluence(unittest.TestCase):
    def setUp(self):
        self.cfg = uc.load_config("/nonexistent/config.json")
        closes = [10 + 0.04 * i + (0.25 if i % 4 == 0 else -0.08)
                  for i in range(219)] + [19.60]
        self.bars = daily_bars(closes)
        for bar in self.bars:
            bar["v"] = 500000
        self.bars[-1]["v"] = 900000  # volume confirmation

    def test_scorecard_passes_with_confluence(self):
        plan = swing_tool.make_plan("DFM:EMAAR", self.bars, self.cfg,
                                    fundamentals=GOOD_FUNDAMENTALS,
                                    benchmark_bars=daily_bars([100.0] * 220))
        card = plan["scorecard"]
        self.assertEqual(card["verdict"], "PLAN-ALLOWED", card["reasons"])
        self.assertGreaterEqual(card["technical_pct"], 60)
        self.assertGreaterEqual(card["fundamental_pct"], 50)
        self.assertTrue(all(f["status"] in ("pass", "fail", "unknown")
                            for f in card["factors"]))
        self.assertIn("bulletproof", card["note"])

    def test_unknowns_count_against(self):
        card = swing_tool.confluence_scorecard("DFM:EMAAR", self.bars,
                                               self.cfg, stop=18.6)
        self.assertEqual(card["fundamental_pct"], 0)
        self.assertEqual(card["verdict"], "NO-TRADE")
        self.assertTrue(any("fundamental" in r for r in card["reasons"]))

    def test_negative_earnings_veto(self):
        bad = dict(GOOD_FUNDAMENTALS, net_income_ttm=-1e9)
        card = swing_tool.confluence_scorecard(
            "DFM:EMAAR", self.bars, self.cfg, fundamentals=bad, stop=18.6,
            benchmark_bars=daily_bars([100.0] * 220))
        self.assertEqual(card["verdict"], "NO-TRADE")
        self.assertTrue(any("negative TTM" in v for v in card["vetoes"]))

    def test_illiquid_and_tight_stop_vetoes(self):
        thin = daily_bars([10 + 0.05 * i for i in range(220)])
        for bar in thin:
            bar["v"] = 1000
        card = swing_tool.confluence_scorecard(
            "DFM:EMAAR", thin, self.cfg, fundamentals=GOOD_FUNDAMENTALS,
            stop=thin[-1]["c"] - 0.01)
        self.assertTrue(any("turnover floor" in v for v in card["vetoes"]))
        self.assertTrue(any("0.8x ATR" in v for v in card["vetoes"]))


class ValueConfluence(unittest.TestCase):
    def setUp(self):
        self.cfg = uc.load_config("/nonexistent/config.json")
        self.medians = {"pe": 12.0, "pb": 1.8, "yield": 3.0,
                        "pool_size": 80}

    def good_row(self, **over):
        row = value_row("DFM:EMAAR", pe=6.59, yld=7.03, close=14.48,
                        sma200=12.06, high52=17.25)
        row.update({"net_margin_ttm": 35.0, "RSI": 55.0, "Perf.1M": 3.0,
                    "price_52_week_low": 10.15,
                    "market_cap_basic": 1.25e11})
        row.update(over)
        return row

    def test_scorecard_allowed(self):
        card = value_tool.confluence_scorecard(self.good_row(), self.cfg,
                                               self.medians)
        self.assertEqual(card["verdict"], "PLAN-ALLOWED", card["reasons"])
        self.assertGreater(card["quality_pct"], card["timing_pct"] - 100)
        self.assertIn("bulletproof", card["note"])

    def test_vetoes(self):
        cases = [
            ({"net_income_ttm": -1e9}, "negative TTM"),
            ({"dividends_yield_current": 15.0}, "yield trap"),
            ({"average_volume_10d_calc": 1000}, "turnover floor"),
            ({"close": 7.0, "SMA200": 12.0, "price_52_week_low": 6.95,
              "Perf.1M": -18.0}, "freefall"),
        ]
        for over, needle in cases:
            card = value_tool.confluence_scorecard(self.good_row(**over),
                                                   self.cfg, self.medians)
            self.assertEqual(card["verdict"], "NO-TRADE", over)
            self.assertTrue(any(needle in v for v in card["vetoes"]),
                            (needle, card["vetoes"]))

    def test_unknowns_score_zero(self):
        card = value_tool.confluence_scorecard(
            {"symbol": "DFM:X", "close": 5.0}, self.cfg, self.medians)
        self.assertEqual(card["combined_pct"], 0)
        self.assertEqual(card["verdict"], "NO-TRADE")

    def test_medians_from_universe_and_screen_ranking(self):
        rows = [value_row(f"DFM:S{i}", pe=8 + i, yld=3 + i * 0.5)
                for i in range(10)]
        medians = value_tool.universe_medians(rows)
        self.assertEqual(medians["pool_size"], 10)
        self.assertAlmostEqual(medians["pe"], 12.5)
        found = value_tool.screen(rows, self.cfg)
        combined = [c["scorecard"]["combined_pct"] for c in found
                    if not c["scorecard"]["vetoes"]]
        self.assertEqual(combined, sorted(combined, reverse=True))


class ReviewVerdicts(unittest.TestCase):
    """Add / hold / sell-down / exit verdicts (ground rules)."""

    def setUp(self):
        self.cfg = uc.load_config("/nonexistent/config.json")
        closes = [10 + 0.05 * i + (0.25 if i % 4 == 0 else -0.08)
                  for i in range(79)] + [14.60]
        self.bars = daily_bars(closes)
        self.plan = swing_tool.make_plan("DFM:EMAAR", self.bars, self.cfg)

    def test_swing_sell_down_at_tp1_net_of_charges(self):
        tp1 = self.plan["take_profit_ladder"][0]["price"]
        later = self.bars + daily_bars([tp1 + 0.05],
                                       start=dt.date(2026, 12, 14))
        v = swing_tool.review_plan(self.plan, later, self.cfg)["verdict"]
        self.assertEqual(v["action"], "sell-down")
        self.assertGreater(v["sell_shares"], 0)
        self.assertEqual(v["sell_shares"] + v["remaining_shares"],
                         self.plan["sizing"]["shares"])
        gross = v["sell_shares"] * (tp1 + 0.05 - self.plan["entry_ref"])
        self.assertLess(v["realised_profit_net_aed"], gross)
        self.assertGreater(v["sell_charges_aed"], 0)

    def test_swing_exit_and_averaging_down_blocked(self):
        later = self.bars + daily_bars([self.plan["stop"] - 0.5],
                                       start=dt.date(2026, 12, 14))
        v = swing_tool.review_plan(self.plan, later, self.cfg)["verdict"]
        self.assertEqual(v["action"], "exit")
        dip = self.bars + daily_bars([self.plan["entry_ref"] - 0.2],
                                     start=dt.date(2026, 12, 14))
        v2 = swing_tool.review_plan(self.plan, dip, self.cfg)["verdict"]
        self.assertEqual(v2["action"], "hold")
        self.assertIn("averaging down", v2["reason"])

    def test_swing_add_capped_by_original_max_loss(self):
        # strong run: trailing stop frees headroom, fresh breakout setup
        run = [self.plan["entry_ref"] + 0.15 * i for i in range(1, 9)]
        later = self.bars + daily_bars(run, start=dt.date(2026, 12, 14))
        v = swing_tool.review_plan(self.plan, later, self.cfg)["verdict"]
        if v["action"] == "add":
            self.assertLessEqual(v["total_risk_after_aed"],
                                 v["max_loss_cap_aed"] + 0.01)
            self.assertGreater(v["add_shares_max"], 0)
        else:  # sell-down at ladder is also a valid verdict on a run
            self.assertIn(v["action"], ("sell-down", "hold"))

    def _holding(self, price_stop=8.0):
        return {"symbol": "DFM:EMAAR", "price_stop": price_stop,
                "next_review": "2027-03-14",
                "tranches": [{"date": "2026-12-14", "shares": 300,
                              "price": 10.0, "charges_aed": 20.0}]}

    def test_value_sell_down_weight_cap_net(self):
        s = value_tool.holding_summary(self._holding(), 20.0, self.cfg,
                                       portfolio_value=20000)
        v = s["verdict"]
        self.assertEqual(v["action"], "sell-down")
        self.assertEqual(v["sell_shares"] + v["remaining_shares"], 300)
        self.assertLess(v["realised_profit_net_aed"],
                        v["sell_shares"] * 10.0)
        self.assertGreater(v["sell_charges_aed"], 0)

    def test_value_add_only_at_tranche_trigger_under_cap(self):
        # avg cost 10, second tranche trigger -7% = 9.30; price 9.20,
        # small weight -> add; price 9.80 (below cost, above trigger)
        # -> hold, averaging down blocked
        s = value_tool.holding_summary(self._holding(), 9.20, self.cfg,
                                       portfolio_value=100000)
        self.assertEqual(s["verdict"]["action"], "add")
        self.assertGreater(s["verdict"]["add_shares_max"], 0)
        room_value = (s["verdict"]["add_shares_max"] * 9.20
                      + s["value_aed"])
        self.assertLessEqual(room_value, 100000 * 0.12 + 9.20)
        s2 = value_tool.holding_summary(self._holding(), 9.80, self.cfg,
                                        portfolio_value=100000)
        self.assertEqual(s2["verdict"]["action"], "hold")
        self.assertIn("averaging down", s2["verdict"]["reason"])

    def test_value_exit_at_price_stop_and_hold_default(self):
        s = value_tool.holding_summary(self._holding(), 7.50, self.cfg,
                                       portfolio_value=100000)
        self.assertEqual(s["verdict"]["action"], "exit")
        s2 = value_tool.holding_summary(self._holding(), 10.50, self.cfg,
                                        portfolio_value=100000)
        self.assertEqual(s2["verdict"]["action"], "hold")
