"""Synthetic tests for research/funding_stress.py (PAPER, offline)."""
import unittest

from research import funding_stress as fs

H = fs.HOUR_MS
T0 = 1_766_880_000_000 - 1_766_880_000_000 % H   # hour-aligned


def ev(sym, sc, open_at, close_at, entry, exit_, qty=1., side=1, complete=False, reason='funding_gap'):
    return [dict(kind='OPEN', symbol=sym, signal_close=sc, at=open_at),
            dict(kind='CLOSE', symbol=sym, signal_close=sc, at=close_at, entry=entry, exit=exit_, qty=qty,
                 side=side, cost_complete=complete, quarantine_reason=None if complete else reason)]


class K(unittest.TestCase):
    def test_dot_example_two_settlements_under_hour(self):
        # Dot Q3: open 00:00:20, close 01:00:00 (59m40s) -> both 00:00 and 01:00 can hit -> K = 2
        self.assertEqual(fs.k_settlements(T0+20_000, T0+H), 2)

    def test_short_trade(self):
        self.assertEqual(fs.k_settlements(T0+10*60_000, T0+25*60_000), 1)

    def test_long(self):
        self.assertEqual(fs.k_settlements(T0, T0+3*H), 4)

    def test_negative(self):
        with self.assertRaises(ValueError): fs.k_settlements(T0+1, T0)

    def test_constants_match_engine(self):
        from research import spot_led_forward as v2
        self.assertEqual((fs.FEE, fs.ADVERSE), (v2.FEE, v2.ADVERSE))


class Interval(unittest.TestCase):
    def test_dot_notional_example(self):
        # entry notional 200, mark doubled at settlement, cap 0.75 % -> up to 3 USDT per settlement
        c = ev('X-USDT-SWAP', 1, T0+60_000, T0+20*60_000, 100., 100., qty=2.)[1]
        r = fs.trade_interval(c, T0+60_000, caps={'X-USDT-SWAP': dict(cap=.0075, as_of=T0, source='okx', valid_to=None)},
                              max_mark=200.)
        self.assertEqual(r['K'], 1); self.assertAlmostEqual(r['stress'], 3.0)
        self.assertTrue(r['bound'])

    def test_scenario_label_without_docs(self):
        c = ev('X', 1, T0, T0+60_000, 100., 101.)[1]
        r = fs.trade_interval(c, T0)
        self.assertEqual((r['cap_basis'], r['mark_basis'], r['bound']), ('scenario', 'scenario', False))
        self.assertAlmostEqual(r['stress'], 1*fs.STRESS_CAP*101*1.1)
        self.assertAlmostEqual(r['U']-r['ex'], r['ex']-r['L'])

    def test_cap_not_valid_yet_or_other_inst(self):
        caps = {'X': dict(cap=.003, as_of=T0+1, source='okx'), 'Y': dict(cap=.003, as_of=T0, source='okx')}
        self.assertEqual(fs.cap_for('X', caps, T0)[1], 'scenario')
        self.assertEqual(fs.cap_for('Z', caps, T0)[1], 'scenario')
        self.assertEqual(fs.cap_for('Y', caps, T0), (.003, 'documented'))
        self.assertEqual(fs.cap_for('Y', {'Y': dict(cap=float('nan'), as_of=T0, source='okx')}, T0)[1], 'scenario')

    def test_missing_fill(self):
        c = ev('X', 1, T0, T0+60_000, 100., 101.)[1]
        self.assertEqual(fs.trade_interval(c, None), dict(error='missing_fill_time'))

    def test_invalid_close(self):
        c = dict(kind='CLOSE', symbol='X', at=T0, entry='nan', exit=1, qty=1, side=1)
        self.assertEqual(fs.trade_interval(c, T0), dict(error='invalid_close'))


class Classify(unittest.TestCase):
    def test_q4(self):
        self.assertEqual(fs.classify(.1, 2), 'POSITIVE_UNDER_STRESS')
        self.assertEqual(fs.classify(-3, -.1), 'NEGATIVE_EVEN_BEST_CASE')
        self.assertEqual(fs.classify(-.7, 2.3), 'AMBIGUOUS')   # Dot: ex +0.80, stress 1.50 -> not proof of loss


class Aggregate(unittest.TestCase):
    def setUp(self):
        self.e = (ev('A', 1, T0+20_000, T0+H, 100., 103., qty=1.)                       # K=2, unknown
                  + ev('B', 2, T0, T0+10*60_000, 50., 49., qty=2., side=-1, complete=True)
                  + ev('A', 3, T0+30*60_000, T0+40*60_000, 100., 100.5))                 # overlaps A:1

    def test_evaluate_and_mults(self):
        r = fs.evaluate(self.e)
        x1, x3 = r['by_mult']['x1'], r['by_mult']['x3']
        self.assertEqual(x1['n'], 3); self.assertEqual(x1['label'], 'STRESS_SCENARIO')
        self.assertLess(x3['L'], x1['L']); self.assertLessEqual(x1['L'], x1['U'])
        self.assertEqual(r['frozen']['STRESS_CAP'], fs.STRESS_CAP)

    def test_missing_fill_makes_incomplete(self):
        e = self.e + [dict(kind='CLOSE', symbol='C', signal_close=9, at=T0, entry=1, exit=1, qty=1, side=1)]
        r = fs.evaluate(e)['by_mult']['x1']
        self.assertEqual(r['verdict'], 'INCOMPLETE'); self.assertEqual(r['errors'], {'missing_fill_time': 1})

    def test_duplicate_close_counted_once(self):
        e = self.e + [self.e[1]]
        self.assertEqual(fs.evaluate(e)['by_mult']['x1']['n'], 3)

    def test_coverage(self):
        e = self.e + [self.e[1], dict(kind='OPEN', symbol='Z', signal_close=7, at=T0)]
        cv = fs.coverage(e)['counts']
        self.assertEqual(cv['closes'], 4); self.assertEqual(cv['duplicate_close'], 1)
        self.assertEqual(cv['funding_verified'], 1); self.assertEqual(cv['funding_unknown'], 2)
        self.assertEqual(cv['overlap'], 1); self.assertEqual(cv['k_ge_2'], 1)
        self.assertEqual(cv['open_without_close'], 1); self.assertNotIn('missing_fill', cv)
        self.assertEqual(fs.coverage(e)['unknown_reasons'], {'funding_gap': 2})

    def test_paired_conservative(self):
        a = fs.evaluate(self.e); b = fs.evaluate(self.e)
        p = fs.paired(a, b)['x1']
        self.assertLess(p['L'], 0); self.assertGreater(p['U'], 0)   # identical legs never "prove" a difference
        self.assertEqual(p['verdict'], 'AMBIGUOUS')


if __name__ == '__main__':
    unittest.main()
