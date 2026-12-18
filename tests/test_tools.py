import datetime as dt
import os
import unittest

from _load import FIXTURES, ROOT, load_tool
import uae_common as uc

entry_tool = load_tool("uae-entry", "entry")
exit_tool = load_tool("uae-exit", "exit")
tm_tool = load_tool("uae-timemachine", "timemachine")
ticket_tool = load_tool("uae-broker", "ticket")
alerts_tool = load_tool("uae-alerts", "alerts")
scan_tool = load_tool("uae-scanner", "scan")


class Entry(unittest.TestCase):
    def setUp(self):
        self.bars = uc.read_json(os.path.join(FIXTURES, "intraday-bars.json"))
        self.cfg = uc.load_config("/nonexistent/config.json")

    def test_triggered(self):
        now = dt.datetime(2026, 12, 14, 11, 0, tzinfo=uc.GST)
        result = entry_tool.evaluate(self.bars, None, now, self.cfg)
        self.assertEqual(result["status"], "TRIGGERED")
        self.assertEqual(result["level"], 10.20)

    def test_expired_late(self):
        now = dt.datetime(2026, 12, 14, 14, 45, tzinfo=uc.GST)
        result = entry_tool.evaluate(self.bars, None, now, self.cfg)
        self.assertEqual(result["status"], "EXPIRED")


class ExitPlan(unittest.TestCase):
    def test_tick_rounding_and_limit_warning(self):
        cfg = uc.load_config("/nonexistent/config.json")
        plan = exit_tool.plan("DFM:EMAAR", 14.483, stop=14.213, target=15.017,
                              prev_close=13.0, cfg=cfg)
        self.assertEqual(plan["entry"], 14.48)
        self.assertEqual(plan["stop"], 14.20)
        self.assertEqual(plan["target"], 15.02)
        self.assertEqual(plan["flat_by"], "14:40")
        # limit-up = 14.95 < target 15.02 -> warning
        self.assertTrue(any("limit-up" in n for n in plan["notes"]))


class TimeMachine(unittest.TestCase):
    def test_replay_day_net_of_charges(self):
        bars = uc.read_json(os.path.join(FIXTURES, "intraday-bars.json"))
        cfg = uc.load_config("/nonexistent/config.json")
        trade = tm_tool.replay_day(bars, "DFM", cfg, rr=2.0, shares=100)
        self.assertIsNotNone(trade)
        self.assertEqual(trade["entry"], 10.30)
        # target 10.30 + 2*(10.30-10.00) = 10.90 never reached; flat-by exit
        self.assertEqual(trade["exit_reason"], "flat-by")
        self.assertEqual(trade["exit"], 10.70)
        self.assertLess(trade["net_aed"], trade["gross_aed"])
        self.assertGreater(trade["charges_aed"], 20)  # DFM fixed fee x2

    def test_bootstrap_shape(self):
        out = tm_tool.bootstrap([100, -50, 200, -80], runs=1000)
        self.assertEqual(out["runs"], 1000)
        self.assertTrue(0 <= out["pct_profitable"] <= 100)


class Ticket(unittest.TestCase):
    def test_ticket_text(self):
        cfg = uc.load_config("/nonexistent/config.json")
        order = {"symbol": "ADX:FAB", "side": "buy", "shares": 200,
                 "entry": 22.40, "stop": 22.10, "target": 23.00}
        text = ticket_tool.ticket_text(order, cfg)
        self.assertIn("PAPER", text)
        self.assertIn("No order has been sent", text)
        self.assertIn("T+2", text)


class Alerts(unittest.TestCase):
    def test_stop_and_flat_by_ring_once(self):
        cfg = uc.load_config("/nonexistent/config.json")
        trades = [{"symbol": "DFM:EMAAR", "stop": 14.20, "target": 15.10}]
        prices = {"DFM:EMAAR": {"close": 14.10, "prev_close": 14.22}}
        now = dt.datetime(2026, 12, 14, 14, 41, tzinfo=uc.GST)
        alerts, fired = alerts_tool.evaluate(trades, prices, now, cfg, [])
        self.assertTrue(any("stop" in a for a in alerts))
        self.assertTrue(any("flat-by" in a for a in alerts))
        again, _ = alerts_tool.evaluate(trades, prices, now, cfg, fired)
        self.assertEqual(again, [])


class ScannerLiquidity(unittest.TestCase):
    def test_thin_name_filtered(self):
        cfg = uc.load_config("/nonexistent/config.json")
        rows = uc.scanner_query(offline=os.path.join(FIXTURES, "scanner.json"))
        by_symbol = {r["symbol"]: r for r in rows}
        self.assertTrue(scan_tool.liquid(by_symbol["DFM:EMAAR"], cfg))
        self.assertFalse(scan_tool.liquid(by_symbol["DFM:THIN"], cfg))


class RepoShape(unittest.TestCase):
    SKILLS = ["uae-scanner", "uae-news", "uae-entry", "uae-exit",
              "uae-timemachine", "uae-budget", "uae-risk", "uae-broker",
              "uae-alerts", "uae-analyst", "uae-disclosures",
              "uae-swing", "uae-value"]

    def test_every_skill_complete(self):
        for skill in self.SKILLS:
            folder = os.path.join(ROOT, skill)
            self.assertTrue(os.path.exists(os.path.join(folder, "SKILL.md")), skill)
            self.assertTrue(os.path.exists(os.path.join(folder, "uae_common.py")), skill)
            with open(os.path.join(folder, "SKILL.md"), encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn(f"name: {skill}", text)
            self.assertIn("Paper trading is", text)
            self.assertIn("no broker connection", text.lower())

    def test_common_copies_identical(self):
        copies = []
        for skill in self.SKILLS:
            with open(os.path.join(ROOT, skill, "uae_common.py"), "rb") as fh:
                copies.append(fh.read())
        self.assertTrue(all(c == copies[0] for c in copies))

    def test_no_credentials_or_broker_endpoints(self):
        banned = ("api_key", "password", "place_order", "kite", "oauth")
        for skill in self.SKILLS:
            for name in os.listdir(os.path.join(ROOT, skill)):
                if name.endswith(".py"):
                    with open(os.path.join(ROOT, skill, name), encoding="utf-8") as fh:
                        text = fh.read().lower()
                    for line in text.splitlines():
                        for word in banned:
                            if word in line:
                                # allowed only in "never ask" prose or the
                                # standard proxy-env handling in uae_common
                                self.assertTrue(
                                    "never" in line or "proxy" in line
                                    or "u.password" in line,
                                    f"{skill}/{name}: {line.strip()}")


if __name__ == "__main__":
    unittest.main()
