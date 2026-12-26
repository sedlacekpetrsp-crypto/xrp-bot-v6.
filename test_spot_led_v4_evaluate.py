import unittest
from research import spot_led_forward as v2
from research import spot_led_v4_evaluate as ev

DAY = ev.DAY; STEP = v2.STEP; P0 = 20_000*DAY
F0, F1 = P0+14*DAY, P0+42*DAY
AFTER = F1+ev.AS_OF_GRACE_MS


def sigrow(sym, close, terminal=True, opened=False): return dict(kind='SIGNAL', signal_id=f'{sym}:{close}', symbol=sym, terminal=terminal, opened=opened)
def opn(sym, close): return dict(kind='OPEN', symbol=sym, signal_close=close)
def cls(sym, close, entry, exit_, side=1, ok=True, at=None):
    return dict(kind='CLOSE', symbol=sym, signal_close=close, entry=entry, exit=exit_, side=side, qty=1., cost_complete=ok, at=at or close+60000)
def windows(start, end, syms=('S0',), equity=lambda t: 10000.):
    return [dict(kind='WINDOW', window=w, observed=list(syms), expected=len(syms), equity=equity(w)) for w in range(start, end+STEP, STEP)]


def book(d_profit_v3, d_profit_v4, days=28, per_day=5):
    v3, v4 = [], []
    for d in range(days):
        for j in range(per_day):
            c = F0+d*DAY+j*STEP; s = 'S0'
            v3 += [sigrow(s, c, opened=True), opn(s, c), cls(s, c, 100., 100+d_profit_v3)]
            v4 += [sigrow(s, c, opened=True), opn(s, c), cls(s, c, 100., 100+d_profit_v4)]
    return v3, v4


class EvaluatorTests(unittest.TestCase):
    def test_net_bps_units_and_cost_multiplier(self):
        c = cls('A', F0, 100., 100.55)
        b1, b2 = ev.net_bps(c, 1.), ev.net_bps(c, 2.)
        self.assertAlmostEqual(b1, 1e4*(.0055-v2.FEE*(1+1.0055)), places=6)
        self.assertAlmostEqual(b1-b2, 1e4*(v2.FEE*(1+1.0055)+2*v2.ADVERSE), places=6)

    def test_fixed_calendar_and_no_interim(self):
        self.assertEqual(ev.phase_bounds(P0, 'F'), (F0, F1)); self.assertEqual(F1-F0, 28*DAY)
        self.assertEqual(ev.evaluate([], [], P0, 'F', as_of=F1)['verdict'], 'REFUSED')      # before grace
        with self.assertRaises(ValueError): ev.phase_bounds(P0, 'X')

    def test_go_only_with_full_28d_complete_stream(self):
        v3, v4 = book(.1, .6)
        grow = lambda t: 10000.+(t-F0)/DAY*10.
        r = ev.evaluate(v3+windows(F0, F1), v4+windows(F0, F1, equity=grow), P0, 'F', as_of=AFTER)
        self.assertEqual(r['verdict'], 'GO', r['reasons']); self.assertEqual(r['by_cost']['x1']['a_matched_n'], 140)
        # shifted pilot start (F not covered by data) -> power fails, never GO
        self.assertNotEqual(ev.evaluate(v3+windows(F0, F1), v4+windows(F0, F1), P0+5*DAY, 'F', as_of=AFTER+5*DAY)['verdict'], 'GO')
        self.assertEqual(ev.evaluate(v3+windows(F0, F1), v4+windows(F0, F1), P0, 'P', as_of=AFTER)['verdict'], 'UNKNOWN')

    def test_partial_or_missing_window_blocks_go(self):
        v3, v4 = book(.1, .6)
        w = windows(F0, F1, syms=('S0', 'S1')); w[3]['observed'] = ['S0']          # 1 of 2 symbols confirmed
        r = ev.evaluate(v3+w, v4+windows(F0, F1), P0, 'F', as_of=AFTER)
        self.assertEqual(r['verdict'], 'UNKNOWN'); self.assertEqual(r['windows_v3']['partial'], 1)
        r = ev.evaluate(v3+windows(F0+STEP, F1), v4+windows(F0, F1), P0, 'F', as_of=AFTER)
        self.assertEqual(r['windows_v3']['missing'], 1); self.assertEqual(r['verdict'], 'UNKNOWN')

    def test_unfilled_zero_nonterminal_unknown_and_opened_without_open(self):
        v3 = [sigrow('A', F0), sigrow('B', F0), sigrow('C', F0)]
        v4 = [sigrow('A', F0), sigrow('B', F0, terminal=False), sigrow('C', F0, opened=True)]
        r = ev.evaluate(v3+windows(F0, F1), v4+windows(F0, F1), P0, 'F', as_of=AFTER)['by_cost']['x1']
        self.assertEqual(r['unknown_v4'], 2); self.assertEqual(r['integrity_v4']['opened_without_open'], [f'C:{F0}'])
        self.assertAlmostEqual(r['a_all_mean_imputed'], (0+2*ev.V4_UNKNOWN_BPS)/3)

    def test_close_after_end_is_unknown(self):
        c = F1-STEP
        v3 = [sigrow('A', c, opened=True), opn('A', c), cls('A', c, 100., 100.2, at=c+60000)]
        v4 = [sigrow('A', c, opened=True), opn('A', c), cls('A', c, 100., 100.9, at=F1+3*DAY)]
        r = ev.evaluate(v3+windows(F0, F1), v4+windows(F0, F1), P0, 'F', as_of=AFTER)['by_cost']['x1']
        self.assertEqual(r['integrity_v4']['close_after_end'], [f'A:{c}']); self.assertEqual(r['unknown_v4'], 1)

    def test_b_uses_nav_path_drawdown_and_boundary_marks(self):
        # realized close +60 bp but NAV dipped -500 bp mid-phase: DD must be visible
        dip = lambda t: 9950. if t == F0+10*STEP else 10000.
        b = ev.portfolio(windows(F0, F1, equity=dip), F0, F1)
        self.assertAlmostEqual(b['max_dd'], 50.); self.assertEqual(b['status'], 'OK')
        w = windows(F0, F1); w[5]['equity'] = None
        self.assertEqual(ev.portfolio(w, F0, F1)['status'], 'UNKNOWN_MARKS')
        self.assertEqual(ev.portfolio(windows(F0, F1-STEP), F0, F1)['status'], 'UNKNOWN_MARKS')   # no end mark

    def test_no_go_when_v4_worse(self):
        v3, v4 = book(.6, .1)
        self.assertEqual(ev.evaluate(v3+windows(F0, F1), v4+windows(F0, F1), P0, 'F', as_of=AFTER)['verdict'], 'NO-GO')
