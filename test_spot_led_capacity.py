import unittest
from research import spot_led_capacity as c
from research import spot_led_forward as v2


class CapacityModelTests(unittest.TestCase):
    def test_constants_match_code(self):
        import inspect
        self.assertIn('+.12', inspect.getsource(v2.okx_get))
        self.assertEqual(c.EXIT_PERIOD, v2.EXIT_PERIOD)

    def test_worst_case_full_books_stays_inside_funding_gap_and_gate_below_saturation(self):
        r = c.simulate(seconds=3600., held=(10, 10, 10))
        self.assertLess(r['gate_utilization'], .9)
        for k, v in r['exit_period_effective_max_s'].items():
            self.assertLess(v*1000, v2.MAX_FUNDING_GAP, k)      # cadence bound < 60 s funding gap

    def test_flat_books_no_exit_io(self):
        r = c.simulate(seconds=600., held=(0, 0, 0))
        self.assertEqual(r['exit_cycle_s']['V4']['n'], 0)
