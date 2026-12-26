import unittest
from research import spot_led_forward as v2
from research import spot_led_v4_evaluate as ev

DAY = ev.DAY; STEP = v2.STEP; T0 = 20_000*DAY


def sigrow(sym, close, terminal=True, opened=False): return dict(kind='SIGNAL', signal_id=f'{sym}:{close}', symbol=sym, terminal=terminal, opened=opened)
def opn(sym, close): return dict(kind='OPEN', symbol=sym, signal_close=close)
def cls(sym, close, entry, exit_, side=1, ok=True, at=None):
    return dict(kind='CLOSE', symbol=sym, signal_close=close, entry=entry, exit=exit_, side=side, qty=1., cost_complete=ok, at=at or close+60000)
def windows(start, end): return [dict(kind='WINDOW', window=w) for w in range(start, end, STEP)]


class EvaluatorTests(unittest.TestCase):
    def test_net_bps_units_and_cost_multiplier(self):
        c = cls('A', T0, 100., 100.55)
        b1, b2 = ev.net_bps(c, 1.), ev.net_bps(c, 2.)
        self.assertAlmostEqual(b1, 1e4*(.0055-v2.FEE*(1+1.0055)), places=6)
        self.assertAlmostEqual(b1-b2, 1e4*(v2.FEE*(1+1.0055)+2*v2.ADVERSE), places=6)

    def test_unfilled_is_zero_nonterminal_and_absent_unknown_imputed(self):
        v3 = [sigrow('A', T0), sigrow('B', T0), sigrow('C', T0)]
        v4 = [sigrow('A', T0), sigrow('B', T0, terminal=False)]          # C absent in V4
        r = ev.evaluate(v3+windows(T0, T0+STEP), v4, T0, T0+STEP, 'P')['by_cost']['x1']
        self.assertEqual(r['signals'], 3); self.assertEqual(r['unknown_v4'], 2)
        self.assertAlmostEqual(r['a_all_mean_imputed'], (0+2*ev.V4_UNKNOWN_BPS)/3)

    def test_quarantine_is_unknown_and_v3_imputation_conservative(self):
        v3 = [sigrow('A', T0, opened=True), opn('A', T0), cls('A', T0, 100., 101., ok=False)]
        v4 = [sigrow('A', T0, opened=True), opn('A', T0), cls('A', T0, 100., 102.)]
        r = ev.evaluate(v3+windows(T0, T0+STEP), v4, T0, T0+STEP, 'F')
        x1 = r['by_cost']['x1']; self.assertEqual(x1['unknown_v3'], 1)
        prov3 = ev.net_bps(cls('A', T0, 100., 101.)); v4b = ev.net_bps(cls('A', T0, 100., 102.))
        self.assertAlmostEqual(x1['a_all_mean_imputed'], v4b-max(prov3, 0.))
        self.assertEqual(r['verdict'], 'UNKNOWN')

    def test_go_requires_power_completeness_and_no_unknown(self):
        v3, v4 = [], []
        for d in range(25):
            for j in range(5):
                c = T0+d*DAY+j*STEP; s = f'S{j}'
                v3 += [sigrow(s, c, opened=True), opn(s, c), cls(s, c, 100., 100.1, at=c+60000)]
                v4 += [sigrow(s, c, opened=True), opn(s, c), cls(s, c, 100., 100.6, at=c+60000)]
        end = T0+25*DAY
        full = ev.evaluate(v3+windows(T0, end), v4, T0, end, 'F')
        self.assertEqual(full['verdict'], 'GO', full['reasons'])
        gap = ev.evaluate(v3+windows(T0+STEP, end), v4, T0, end, 'F')        # one missing window
        self.assertEqual(gap['verdict'], 'UNKNOWN'); self.assertIn('missing V3 windows (incomplete PIT stream)', gap['reasons'])
        self.assertEqual(ev.evaluate(v3+windows(T0, end), v4, T0, end, 'P')['verdict'], 'UNKNOWN')
        few = ev.evaluate(v3+windows(T0, T0+3*DAY), v4, T0, T0+3*DAY, 'F')
        self.assertIn('insufficient power', few['reasons'])

    def test_no_go_when_v4_worse(self):
        v3, v4 = [], []
        for d in range(25):
            for j in range(5):
                c = T0+d*DAY+j*STEP; s = f'S{j}'
                v3 += [sigrow(s, c, opened=True), opn(s, c), cls(s, c, 100., 100.6)]
                v4 += [sigrow(s, c, opened=True), opn(s, c), cls(s, c, 100., 100.1)]
        end = T0+25*DAY
        self.assertEqual(ev.evaluate(v3+windows(T0, end), v4, T0, end, 'F')['verdict'], 'NO-GO')

    def test_portfolio_imputes_v4_quarantine(self):
        b = ev.portfolio([cls('A', T0, 100., 105., ok=False)], T0, T0+STEP, 1., 'V4')
        self.assertAlmostEqual(b['net'], 100.*ev.V4_UNKNOWN_BPS/1e4)
