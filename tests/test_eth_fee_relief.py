import asyncio
import unittest
from dataclasses import replace
from research.eth_fee_relief import Hour, install, replay


class TestRelief(unittest.TestCase):
    def setUp(self):
        self.rows = [Hour(i*3600, 3 if i == 24 else 1, 100 if i < 25 else 98,
                          i*3600+60, 98, 98) for i in range(50)]

    def test_cost_and_exit(self):
        result = replay(self.rows)
        self.assertEqual(len(result["trades"]), 1)
        self.assertEqual(result["trades"][0][:2], (90060, 176460))
        self.assertAlmostEqual(result["equity"], 9000 + 1000*(1-.00115)/(1+.00115))
        self.assertLess(replay(self.rows, 2)["equity"], result["equity"])

    def test_stop_and_no_early_entry(self):
        self.assertEqual(replay(self.rows[:25])["open_units"], 0)
        self.assertGreater(replay(self.rows[:26])["open_units"], 0)
        self.rows[26] = replace(self.rows[26], bid=93)
        self.assertEqual(replay(self.rows)["trades"][0][1], 93660)

    def test_no_shock(self):
        self.rows[24] = replace(self.rows[24], fee=2)
        self.assertEqual(replay(self.rows)["equity"], 10000)

    def test_bad_inputs(self):
        for bad in (self.rows[:3]+self.rows[4:], [replace(self.rows[0], bid=99)],
                    [replace(self.rows[0], fee=float("nan"))],
                    [replace(self.rows[0], quote_time=0)]):
            with self.assertRaises(ValueError):
                replay(bad)

    def test_static_only(self):
        routes = {}
        class App:
            def get(self, path, **kwargs):
                return lambda fn: routes.setdefault(path, fn)
        install(App())
        self.assertEqual(set(routes), {"/rsi2", "/rsi2/status", "/eth-fee-relief", "/paper-seasonality"})
        for path, fn in routes.items():
            body = asyncio.run(fn()).body.decode()
            self.assertIn({"/rsi2": "Archiv", "/rsi2/status": "archived",
                           "/eth-fee-relief": "POWER_NO-GO", "/paper-seasonality": "−0,71 %"}[path], body)

            if path == "/eth-fee-relief":
                self.assertIn("Archiv", body)
                self.assertNotIn("Čeká na ověření", body)
            if path == "/paper-seasonality":
                self.assertIn('href="/eth-fee-relief"', body)
                self.assertIn("STATUS.md", body)
