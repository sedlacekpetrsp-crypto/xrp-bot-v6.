import importlib.util
import pathlib
import unittest
from datetime import date, timedelta

_p = pathlib.Path(__file__).resolve().parents[1] / 'research' / 'aave_borrow_pressure_step0' / 'power.py'
_s = importlib.util.spec_from_file_location('aave_power', _p)
m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(m)
DAY = timedelta(days=1)


def flat(start, n, v=5.0):
    return {start + DAY * i: v for i in range(n)}


class T(unittest.TestCase):
    def test_select_pools(self):
        pools = [
            {'project': 'aave-v3', 'chain': 'Ethereum', 'symbol': 'USDC', 'pool': 'a', 'tvlUsd': 10, 'poolMeta': None},
            {'project': 'aave-v3', 'chain': 'Ethereum', 'symbol': 'USDC', 'pool': 'b', 'tvlUsd': 99, 'poolMeta': ''},
            {'project': 'aave-v3', 'chain': 'Ethereum', 'symbol': 'USDC', 'pool': 'c', 'tvlUsd': 999, 'poolMeta': 'Lido Market'},
            {'project': 'aave-v3', 'chain': 'Arbitrum', 'symbol': 'USDT', 'pool': 'd', 'tvlUsd': 999},
            {'project': 'aave-v3', 'chain': 'Ethereum', 'symbol': 'USDT', 'pool': 'e', 'tvlUsd': 5},
        ]
        chosen, _ = m.select_pools(pools)
        self.assertEqual(chosen, {'USDC': 'b', 'USDT': 'e'})

    def test_daily_rate_is_last_before_midnight(self):
        rows = [{'timestamp': '2025-01-01T03:00:00.000Z', 'apyBaseBorrow': 1.0},
                {'timestamp': '2025-01-01T23:00:00.000Z', 'apyBaseBorrow': 2.0},
                {'timestamp': '2025-01-02T01:00:00.000Z', 'apyBaseBorrow': None}]
        self.assertEqual(m.daily_rates(rows), {date(2025, 1, 2): 2.0})

    def test_threshold_both_assets(self):
        s0 = date(2025, 1, 1)
        d = s0 + DAY * 28
        ser = {'USDC': flat(s0, 29), 'USDT': flat(s0, 29)}
        ser['USDC'][d] = 5.5
        ser['USDT'][d] = 5.5
        self.assertTrue(m.signal(ser, d, 0.5))
        ser['USDT'][d] = 5.49
        self.assertFalse(m.signal(ser, d, 0.5))
        del ser['USDT'][d - DAY * 28]
        self.assertIsNone(m.signal(ser, d, 0.5))

    def test_episode_needs_prior_false_and_unknown_does_not_reset(self):
        first = date(2025, 2, 1)
        # F, T(epizoda), U, T (bez nové), F, U, T (nová epizoda: poslední platný byl F)
        seq = [False, True, None, True, False, None, True]
        orig = m.signal
        m.signal = lambda ser, d, thr: seq[(d - first).days]
        try:
            out = m.count({}, 0.5, first, first + DAY * 6)
        finally:
            m.signal = orig
        self.assertEqual(out['episodes'], [(first + DAY).isoformat(), (first + DAY * 6).isoformat()])
        self.assertEqual(out['unknown_days'], 2)
        self.assertEqual(out['true_days'], 3)

    def test_first_valid_true_is_not_episode(self):
        s0 = date(2025, 1, 1)
        ser = {'USDC': flat(s0, 30), 'USDT': flat(s0, 30)}
        first = s0 + DAY * 28
        for a in ('USDC', 'USDT'):
            ser[a][first] = 9.0
        self.assertEqual(m.count(ser, 0.5, first, first)['n_eff'], 0)

    def test_verdict_power_nogo_on_flat(self):
        s0 = date(2023, 1, 1)
        n = (m.END - s0).days + 1
        ser = {'USDC': flat(s0, n), 'USDT': flat(s0, n)}
        r = m.evaluate(ser)
        self.assertEqual(r['coverage'], 1.0)
        self.assertEqual(r['verdict'], 'POWER_NO-GO')

    def test_verdict_pass_on_alternating(self):
        s0 = date(2023, 1, 1)
        n = (m.END - s0).days + 1
        base = {s0 + DAY * i: (5.0 if i % 4 else 9.0) for i in range(n)}
        r = m.evaluate({'USDC': dict(base), 'USDT': dict(base)})
        self.assertGreaterEqual(r['main_50bps']['n_eff'], 300)
        self.assertEqual(r['verdict'], 'STEP0_i_PASS')


if __name__ == '__main__':
    unittest.main()
