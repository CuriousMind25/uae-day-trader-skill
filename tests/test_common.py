import datetime as dt
import os
import unittest

from _load import FIXTURES
import uae_common as uc


class Ticks(unittest.TestCase):
    def test_dfm_tick_bands(self):
        self.assertEqual(uc.tick_size(0.709, "DFM"), 0.001)
        self.assertEqual(uc.tick_size(1.545, "DFM"), 0.005)   # DFM-only band
        self.assertEqual(uc.tick_size(3.64, "DFM"), 0.01)
        self.assertEqual(uc.tick_size(14.48, "DFM"), 0.02)
        self.assertEqual(uc.tick_size(75.0, "DFM"), 0.05)
        self.assertEqual(uc.tick_size(150.0, "DFM"), 0.10)

    def test_adx_has_no_half_fils_band(self):
        self.assertEqual(uc.tick_size(1.545, "ADX"), 0.01)
        self.assertEqual(uc.tick_size(22.40, "ADX"), 0.02)

    def test_round_to_tick_directions(self):
        self.assertEqual(uc.round_to_tick(14.483, "DFM", "down"), 14.48)
        self.assertEqual(uc.round_to_tick(14.483, "DFM", "up"), 14.50)
        self.assertEqual(uc.round_to_tick(1.543, "DFM", "nearest"), 1.545)


class Charges(unittest.TestCase):
    def test_dfm_10000(self):
        # 0.275% = 27.50, +10 fixed, VAT 5% on (27.50-5.00+10)=1.625
        self.assertAlmostEqual(uc.charges_aed(10000, "DFM"), 39.125, places=3)

    def test_adx_10000(self):
        # 0.15% = 15.00, VAT 5% on (15.00-2.50)=0.625
        self.assertAlmostEqual(uc.charges_aed(10000, "ADX"), 15.625, places=3)

    def test_dfm_fixed_fee_bites_small_orders(self):
        small = uc.charges_aed(500, "DFM") / 500
        large = uc.charges_aed(50000, "DFM") / 50000
        self.assertGreater(small, large * 3)


class Calendar(unittest.TestCase):
    def test_weekend_and_holidays(self):
        self.assertFalse(uc.is_trading_day(dt.date(2026, 12, 12)))  # Saturday
        self.assertFalse(uc.is_trading_day(dt.date(2026, 12, 2)))   # National Day
        self.assertFalse(uc.is_trading_day(dt.date(2026, 3, 19)))   # Eid Al Fitr
        self.assertTrue(uc.is_trading_day(dt.date(2026, 12, 14)))   # Monday

    def test_session_phases(self):
        def at(h, m):
            return dt.datetime(2026, 12, 14, h, m, tzinfo=uc.GST)
        self.assertEqual(uc.session_phase(at(9, 45))[0], "pre-open auction")
        self.assertEqual(uc.session_phase(at(11, 0))[0], "continuous trading")
        self.assertEqual(uc.session_phase(at(14, 50))[0], "pre-close auction")
        self.assertEqual(uc.session_phase(at(15, 30))[0], "closed")


class SymbolsAndLimits(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(uc.normalize_symbol("dfm:emaar"), "DFM:EMAAR")
        self.assertEqual(uc.normalize_symbol("FAB", ["ADX:FAB", "DFM:EMAAR"]), "ADX:FAB")
        with self.assertRaises(ValueError):
            uc.normalize_symbol("EMAAR")
        with self.assertRaises(ValueError):
            uc.normalize_symbol("NYSE:AAPL")

    def test_price_limits_temporary_down(self):
        down, up = uc.price_limits(100.0)
        self.assertAlmostEqual(up, 115.0)
        self.assertAlmostEqual(down, 95.0)  # temporary -5% since Mar 2026


class Sizing(unittest.TestCase):
    def test_max_loss_binds(self):
        cfg = uc.load_config("/nonexistent/config.json")
        result = uc.size_position(14.50, 14.20, 15.10, "DFM", cfg)
        self.assertGreater(result["shares"], 0)
        self.assertLessEqual(result["max_loss_aed"], cfg["max_loss_per_trade_aed"])
        # one more share would breach max loss
        bigger = uc.size_position(14.50, 14.20, 15.10, "DFM",
                                  {**cfg, "max_loss_per_trade_aed": 10**9})
        self.assertGreater(bigger["shares"], result["shares"])

    def test_rejects_stop_above_entry(self):
        with self.assertRaises(ValueError):
            uc.size_position(10.0, 10.5, 11.0, "DFM", uc.DEFAULT_CONFIG)


class Risk(unittest.TestCase):
    def setUp(self):
        self.cfg = uc.load_config("/nonexistent/config.json")
        self.now = dt.datetime(2026, 12, 14, 11, 0, tzinfo=uc.GST)  # Monday
        self.order = {"symbol": "DFM:EMAAR", "side": "buy", "shares": 300,
                      "entry": 14.50, "stop": 14.20, "target": 15.20}

    def test_pass(self):
        passed, reasons = uc.risk_check(self.order, self.cfg, now=self.now,
                                        prev_close=14.22)
        self.assertTrue(passed, reasons)

    def test_block_no_stop(self):
        order = {**self.order, "stop": None}
        passed, reasons = uc.risk_check(order, self.cfg, now=self.now)
        self.assertFalse(passed)
        self.assertTrue(any("stop" in r for r in reasons))

    def test_block_short_and_weekend_and_early(self):
        passed, reasons = uc.risk_check({**self.order, "side": "sell"},
                                        self.cfg, now=self.now)
        self.assertFalse(passed)
        saturday = dt.datetime(2026, 12, 12, 11, 0, tzinfo=uc.GST)
        passed, _ = uc.risk_check(self.order, self.cfg, now=saturday)
        self.assertFalse(passed)
        early = dt.datetime(2026, 12, 14, 10, 5, tzinfo=uc.GST)
        passed, reasons = uc.risk_check(self.order, self.cfg, now=early)
        self.assertFalse(passed)
        self.assertTrue(any("no-entries-before" in r for r in reasons))

    def test_block_oversized_and_limit(self):
        passed, reasons = uc.risk_check({**self.order, "shares": 5000},
                                        self.cfg, now=self.now)
        self.assertFalse(passed)
        passed, reasons = uc.risk_check(self.order, self.cfg, now=self.now,
                                        prev_close=12.0)  # limit-up 13.80 < entry
        self.assertFalse(passed)
        self.assertTrue(any("limit-up" in r for r in reasons))

    def test_block_daily_limits(self):
        portfolio = {"trades": [{"date": "2026-12-14", "pnl_aed": -700}]}
        passed, reasons = uc.risk_check(self.order, self.cfg, now=self.now,
                                        portfolio=portfolio)
        self.assertFalse(passed)
        self.assertTrue(any("daily loss" in r for r in reasons))


class SetupsAndNews(unittest.TestCase):
    def test_daily_breakout_fixture(self):
        bars = uc.read_json(os.path.join(FIXTURES, "daily-bars.json"))
        setups = uc.daily_setups(bars)
        self.assertTrue(any("breakout" in s["setup"] for s in setups), setups)

    def test_opening_range(self):
        bars = uc.read_json(os.path.join(FIXTURES, "intraday-bars.json"))
        rng = uc.opening_range(bars, minutes=15)
        self.assertEqual(rng["high"], 10.20)
        self.assertEqual(rng["low"], 10.00)

    def test_news_parse_and_classify(self):
        items = uc.google_news("x", offline=os.path.join(FIXTURES, "news.rss.xml"))
        self.assertEqual(len(items), 2)
        self.assertEqual(uc.classify_disclosure(items[0]["title"]), "dividend")
        self.assertEqual(uc.classify_disclosure(items[1]["title"]), "results")

    def test_scanner_offline_rows(self):
        rows = uc.scanner_query(offline=os.path.join(FIXTURES, "scanner.json"))
        self.assertEqual(rows[0]["symbol"], "DFM:EMAAR")
        self.assertEqual(rows[1]["exchange"], "ADX")


if __name__ == "__main__":
    unittest.main()
