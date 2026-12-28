"""Synthetic tests for research/funding_stress.py r2 (PAPER, offline)."""
import unittest

from research import funding_stress as fs

H = fs.HOUR_MS
M = fs.ASSESSMENT_MARGIN_MS
T0 = 1_766_880_000_000 - 1_766_880_000_000 % H   # hour-aligned


def ev(sym, sc, fill, close_at, entry, exit_, qty=1., side=1, complete=False, open_at=None, legacy=False, **kw):
    o = dict(kind='OPEN', symbol=sym, signal_close=sc, at=fill if open_at is None else open_at)
    c = dict(kind='CLOSE', symbol=sym, signal_close=sc, at=close_at, entry=entry, exit=exit_, qty=qty, side=side,
             cost_complete=complete, quarantine_reason=None if complete else 'funding_gap', **kw)
    if not legacy: o['filled_at'] = c['filled_at'] = fill
    return [o, c]


def cap(v=.0075, a=T0-H, b=T0+10*H): return dict(cap=v, as_of=a, valid_to=b, source='okx')


class K(unittest.TestCase):
    def test_dot_example(self): self.assertEqual(fs.k_settlements(T0+20_000, T0+H), 2)
    def test_short(self): self.assertEqual(fs.k_settlements(T0+10*60_000, T0+25*60_000), 1)
    def test_long(self): self.assertEqual(fs.k_settlements(T0, T0+3*H), 4)
    def test_invalid(self):
        for a, b in ((T0+1, T0), (True, T0), (T0, None)):
            with self.assertRaises(ValueError): fs.k_settlements(a, b)
    def test_constants_match_engine(self):
        from research import spot_led_forward as v2
        self.assertEqual((fs.FEE, fs.ADVERSE), (v2.FEE, v2.ADVERSE))


class FillTime(unittest.TestCase):
    def test_dot_regression_open_at_vs_fill(self):
        # Dot R2: open_at 00:00:20, actual fill 00:11:00, close 01:00:00 -> K from fill = 1, not 2
        o, c = ev('X', 1, T0+11*60_000, T0+H, 1., 1., open_at=T0+20_000)
        f, err = fs.fill_time(c, o)
        self.assertIsNone(err); self.assertEqual(f, T0+11*60_000)
        self.assertEqual(fs.k_settlements(f, c['at']), 1)
        self.assertEqual(fs.k_settlements(o['at'], c['at']), 2)

    def test_legacy_conflict_order_identity(self):
        o, c = ev('X', 1, T0, T0+H, 1., 1., legacy=True)
        self.assertEqual(fs.fill_time(c, o), (None, 'legacy_no_fill_time'))
        o, c = ev('X', 1, T0, T0+H, 1., 1.); o['filled_at'] = T0+1
        self.assertEqual(fs.fill_time(c, o)[1], 'fill_conflict')
        o, c = ev('X', 1, T0+2*H, T0+H, 1., 1., open_at=T0)
        self.assertEqual(fs.fill_time(c, o)[1], 'fill_order')
        o, c = ev('X', 1, T0, T0+H, 1., 1.); o['signal_close'] = 2
        self.assertEqual(fs.fill_time(c, o)[1], 'identity_mismatch')
        o, c = ev('X', 1, T0, T0+H, 1., 1.); c['filled_at'] = True; o['filled_at'] = None
        self.assertEqual(fs.fill_time(c, o)[1], 'invalid_fill_time')
        self.assertEqual(fs.fill_time(c, None)[1], 'missing_open')


class Interval(unittest.TestCase):
    def test_dot_notional_example_bound(self):
        _, c = ev('X', 1, T0+60_000, T0+20*60_000, 100., 100., qty=2.)
        mk = {'X:1': dict(max_mark=200., **{'from': T0-H, 'to': T0+H}, source='okx')}
        r = fs.trade_interval(c, T0+60_000, caps={'X': cap()}, marks=mk, sid='X:1')
        self.assertEqual(r['K'], 1); self.assertAlmostEqual(r['stress'], 3.0); self.assertTrue(r['bound'])

    def test_cap_valid_only_at_open_is_scenario(self):
        # Dot R2: valid_to = open + 1 ms, settlement later -> NOT documented
        lo, hi = T0-M, T0+H+M
        self.assertEqual(fs.cap_for('X', {'X': cap(a=T0-H, b=T0+1)}, lo, hi)[1], 'scenario')
        self.assertEqual(fs.cap_for('X', {'X': dict(cap=.003, as_of=T0-H, valid_to=None, source='okx')}, lo, hi)[1], 'scenario')
        self.assertEqual(fs.cap_for('X', {'X': dict(cap=.003, as_of=True, valid_to=T0+9*H, source='okx')}, lo, hi)[1], 'scenario')
        self.assertEqual(fs.cap_for('X', {'X': cap(v=float('nan'))}, lo, hi)[1], 'scenario')
        self.assertEqual(fs.cap_for('Y', {'X': cap()}, lo, hi)[1], 'scenario')
        self.assertEqual(fs.cap_for('X', {'X': cap(v=.003)}, lo, hi), (.003, 'documented'))

    def test_mark_partial_cover_is_scenario(self):
        _, c = ev('X', 1, T0, T0+H, 100., 101.)
        mk = {'X:1': dict(max_mark=150., **{'from': T0-M, 'to': T0+H}, source='okx')}   # misses close margin
        r = fs.trade_interval(c, T0, caps={'X': cap()}, marks=mk, sid='X:1')
        self.assertEqual((r['cap_basis'], r['mark_basis'], r['bound']), ('documented', 'scenario', False))
        self.assertAlmostEqual(r['stress'], 2*fs.STRESS_CAP*101*1.1)

    def test_invalid(self):
        _, c = ev('X', 1, T0, T0+H, 100., 101.)
        self.assertEqual(fs.trade_interval(c, None), dict(error='missing_fill_time'))
        self.assertEqual(fs.trade_interval(dict(c, entry='nan'), T0), dict(error='invalid_close'))
        self.assertIsNone(fs.net_ex_funding(c, True))


class Classify(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(fs.classify(.1, 2), 'SCENARIO_POSITIVE')
        self.assertEqual(fs.classify(-3, -.1), 'SCENARIO_NEGATIVE')
        self.assertEqual(fs.classify(-.7, 2.3, True), 'BOUND_AMBIGUOUS')


class Aggregate(unittest.TestCase):
    def setUp(self):
        self.e = (ev('A', 1, T0+20_000, T0+H, 100., 103.)
                  + ev('B', 2, T0, T0+10*60_000, 50., 49., qty=2., side=-1, complete=True)
                  + ev('A', 3, T0+30*60_000, T0+40*60_000, 100., 100.5))

    def test_evaluate(self):
        r = fs.evaluate(self.e)
        x1, x3 = r['by_mult']['x1'], r['by_mult']['x3']
        self.assertEqual(x1['n'], 3); self.assertEqual(x1['label'], 'SCENARIO')
        self.assertTrue(x1['verdict'].startswith('SCENARIO_')); self.assertTrue(x3['sensitivity'])
        self.assertLess(x3['L'], x1['L']); self.assertEqual(r['frozen']['REVISION'], 'r2')

    def test_duplicate_close_fail_closed(self):
        r = fs.evaluate(self.e + [self.e[3]])['by_mult']['x1']
        self.assertEqual(r['verdict'], 'INCOMPLETE'); self.assertEqual(r['errors'], {'duplicate_close': 1})

    def test_legacy_and_missing_open_incomplete(self):
        e = self.e + ev('C', 9, T0, T0+H, 1., 1., legacy=True) + [ev('D', 4, T0, T0+H, 1., 1.)[1]]
        r = fs.evaluate(e)['by_mult']['x1']
        self.assertEqual(r['verdict'], 'INCOMPLETE')
        self.assertEqual(r['errors'], {'legacy_no_fill_time': 1, 'missing_open': 1})

    def test_funding_paid_not_ignored(self):
        e = ev('B', 2, T0, T0+10*60_000, 50., 50., complete=True, funding_paid=-0.5)
        x = fs.evaluate(e)['by_mult']['x1']
        self.assertAlmostEqual(x['L'], fs.net_ex_funding(e[1])-0.5)
        e[1]['funding_paid'] = 'nan'
        self.assertEqual(fs.evaluate(e)['by_mult']['x1']['verdict'], 'INCOMPLETE')

    def test_coverage(self):
        e = self.e + [self.e[3]] + ev('C', 9, T0, T0+H, 1., 1., legacy=True) + [dict(kind='OPEN', symbol='Z', signal_close=7, at=T0)]
        cv = fs.coverage(e)['counts']
        self.assertEqual(cv['closes'], 5); self.assertEqual(cv['duplicate_close'], 1)
        self.assertEqual(cv['legacy_no_fill_time'], 1); self.assertEqual(cv['explicit_fill_time'], 3)
        self.assertEqual(cv['funding_verified'], 1); self.assertEqual(cv['funding_unknown'], 3)
        self.assertEqual(cv['overlap'], 1); self.assertEqual(cv['k_ge_2'], 1); self.assertEqual(cv['open_without_close'], 1)


class Paired(unittest.TestCase):
    def setUp(self):
        self.a = ev('A', 1, T0, T0+10*60_000, 100., 101.)

    def test_identical_not_proof(self):
        p = fs.paired(fs.evaluate(self.a), fs.evaluate(self.a))['x1']
        self.assertEqual((p['integrity'], p['verdict']), ('OK', 'SCENARIO_AMBIGUOUS'))

    def test_dot_r2_incomplete_leg_not_go(self):
        # Dot R2: A = 1 positive interval + 1 missing OPEN -> INCOMPLETE; B = one zero item -> paired INCOMPLETE
        A = ev('A', 1, T0, T0+10*60_000, 100., 110.) + [ev('C', 2, T0, T0+H, 1., 1.)[1]]
        B = ev('A', 1, T0, T0+10*60_000, 100., 100., complete=True)
        p = fs.paired(fs.evaluate(A), fs.evaluate(B))['x1']
        self.assertEqual(p['verdict'], 'INCOMPLETE')
        self.assertIn('incomplete_A', p['integrity']); self.assertIn('label_mismatch', p['integrity'])

    def test_incomparable_set(self):
        B = ev('B', 1, T0, T0+10*60_000, 100., 101.)
        p = fs.paired(fs.evaluate(self.a), fs.evaluate(B))['x1']
        self.assertEqual(p['integrity'], ['incomparable_set']); self.assertEqual(p['verdict'], 'INCOMPLETE')


if __name__ == '__main__':
    unittest.main()
