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
def nav(events, start, end, base=10000., dips=None):
    """NAV buckets reconciled with the CLOSE events (equity = base + realized net P/L), one point per bucket."""
    closes = sorted((int(e['at']), float(e['entry'])*float(e['qty'])*ev.net_bps(e)/1e4) for e in events if e.get('kind') == 'CLOSE')
    out, cum, k = [], 0., 0
    for b in range(start, end+STEP, STEP):
        t = b+1000
        while k < len(closes) and closes[k][0] <= t: cum += closes[k][1]; k += 1
        pts = [[t, base+cum, 0., 0]]
        if dips and b in dips: pts.append([b+2000, base+cum-dips[b], 100., 1]); pts.append([b+3000, base+cum, 0., 0])
        out.append(dict(kind='NAV', bucket=b, points=pts, incomplete=0))
    return out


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
        r = ev.evaluate(v3+windows(F0, F1)+nav(v3, F0, F1), v4+windows(F0, F1)+nav(v4, F0, F1), P0, 'F', as_of=AFTER)
        self.assertEqual(r['verdict'], 'GO', r['reasons'])
        exp = 140*(100*ev.net_bps(cls('S0', F0, 100., 100.6))/1e4)       # reconciliation: B net == sum of closes
        self.assertAlmostEqual(r['by_cost']['x1']['b_v4']['net'], exp, places=6)
        # V4 partial window (expected 1, observed []) blocks GO
        w4 = windows(F0, F1); w4[7]['observed'] = []
        r = ev.evaluate(v3+windows(F0, F1)+nav(v3, F0, F1), v4+w4+nav(v4, F0, F1), P0, 'F', as_of=AFTER)
        self.assertEqual(r['verdict'], 'UNKNOWN'); self.assertIn('incomplete V4 stream (missing/partial windows)', r['reasons']); self.assertEqual(r['by_cost']['x1']['a_matched_n'], 140)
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

    def test_b_intrawindow_dip_and_marks(self):
        b = ev.portfolio(nav([], F0, F1, dips={F0+10*STEP: 50.}), F0, F1)
        self.assertEqual(b['status'], 'OK'); self.assertAlmostEqual(b['max_dd'], 50.); self.assertAlmostEqual(b['net'], 0.)
        n = nav([], F0, F1); n[5]['incomplete'] = 1
        self.assertEqual(ev.portfolio(n, F0, F1)['status'], 'UNKNOWN_MARKS')
        n = nav([], F0, F1); del n[9]
        self.assertEqual(ev.portfolio(n, F0, F1)['status'], 'UNKNOWN_MARKS')
        self.assertEqual(ev.portfolio(nav([], F0, F1-STEP), F0, F1)['status'], 'UNKNOWN_MARKS')     # no end mark

    def test_b_carry_in_quarantine_imputed_and_cost_stress_on_path(self):
        c = cls('A', F0-STEP, 100., 101., ok=False, at=F0+STEP)           # carry-in from P, quarantined in F
        b1 = ev.portfolio([c]+nav([c], F0, F1), F0, F1, 1., 'V4')
        self.assertAlmostEqual(b1['net'], 100*ev.V4_UNKNOWN_BPS/1e4, places=6)
        ok = cls('A', F0+STEP, 100., 101., at=F0+2*STEP)
        b2 = ev.portfolio([ok]+nav([ok], F0, F1), F0, F1, 2., 'V4')
        self.assertAlmostEqual(b2['net'], 100*ev.net_bps(ok, 2.)/1e4, places=6)

    def test_expected_missing_is_partial(self):
        w = windows(F0, F0+STEP); del w[0]['expected']
        self.assertEqual(ev.window_completeness(w, F0, F0+STEP)['partial'], 1)

    def test_no_go_when_v4_worse(self):
        v3, v4 = book(.6, .1)
        self.assertEqual(ev.evaluate(v3+windows(F0, F1)+nav(v3, F0, F1), v4+windows(F0, F1)+nav(v4, F0, F1), P0, 'F', as_of=AFTER)['verdict'], 'NO-GO')


class EvaluatorR3Tests(unittest.TestCase):
    def test_load_selects_nav(self):
        import inspect
        self.assertIn("'NAV'", inspect.getsource(ev.load))

    def test_nav_gap_with_open_positions_unknown(self):
        n = nav([], F0, F1)
        n[3]['points'] = [[F0+3*STEP+1000, 10000., 100., 1]]          # position open, next point 5 min later
        self.assertEqual(ev.portfolio(n, F0, F1)['status'], 'UNKNOWN_MARKS')
        n2 = nav([], F0, F1)                                           # flat: 5 min between points is fine
        self.assertEqual(ev.portfolio(n2, F0, F1)['status'], 'OK')

    def test_quarantined_close_blocks_go(self):
        v3, v4 = book(.1, .6)
        v4[-1]['cost_complete'] = False
        r = ev.evaluate(v3+windows(F0, F1)+nav(v3, F0, F1), v4+windows(F0, F1)+nav(v4, F0, F1), P0, 'F', as_of=AFTER)
        self.assertEqual(r['verdict'], 'UNKNOWN')


class BoundaryGapAndMonitorTests(unittest.TestCase):
    """ChatGPT 8105817752."""
    def test_gap_across_end_with_open_position_unknown(self):
        n = nav([], F0, F1)
        n[-2]['points'] = [[F1-120000, 10000., 100., 1]]     # last inside point, position open, end-120 s
        n[-1]['points'] = [[F1+1000, 10000., 0., 0]]         # first boundary mark end+1 s -> 121 s gap
        n = [x for x in n if not (F1-120000 < x['bucket'] < F1-STEP)]
        self.assertEqual(ev.portfolio(n, F0, F1)['status'], 'UNKNOWN_MARKS')

    def test_gap_across_start_with_carry_in_unknown(self):
        n = nav([], F0-STEP, F1)
        n[0]['points'] = [[F0-90000, 10000., 100., 1]]       # carry-in open before start, next point after start
        self.assertEqual(ev.portfolio(n, F0, F1)['status'], 'UNKNOWN_MARKS')

    def test_open_positions_without_end_mark_unknown(self):
        n = nav([], F0, F1-STEP)
        n[-1]['points'] = [[F1-STEP+1000, 10000., 100., 1]]
        self.assertEqual(ev.portfolio(n, F0, F1)['status'], 'UNKNOWN_MARKS')

    def test_monitor_flags_stop_and_ok_without_verdict(self):
        now = P0+3*DAY
        v3 = [sigrow('A', P0+DAY), sigrow('B', P0+DAY)]; v4 = [sigrow('A', P0+DAY)]
        w = windows(P0, now); m = ev.monitor(v3+w, v4+w+nav([], P0, now), P0, now)
        self.assertEqual(m['status'], 'STOP'); self.assertIn('UNKNOWN share 50% > 20 %', m['reasons'])
        self.assertNotIn('verdict', m); self.assertEqual(m['phase'], 'P')
        v4b = v4+[sigrow('B', P0+DAY)]
        self.assertEqual(ev.monitor(v3+w, v4b+w+nav([], P0, now), P0, now)['status'], 'OK')
        self.assertEqual(ev.monitor([], [], P0, P0-1)['status'], 'NOT_STARTED')


class MonitorR2Tests(unittest.TestCase):
    """ChatGPT 8105897166: missing V4 row is never 'open'; partial windows stop."""
    def test_missing_v4_ledger_counts_even_if_v3_open(self):
        now = P0+3*DAY; c = P0+DAY
        v3 = [sigrow('A', c, opened=True), opn('A', c)]           # V3 still open (normal)
        w = windows(P0, now)
        m = ev.monitor(v3+w, w+nav([], P0, now), P0, now)          # V4 has no row at all
        self.assertEqual(m['status'], 'STOP'); self.assertEqual(m['unknown_share'], 1.)

    def test_partial_window_stops(self):
        now = P0+DAY; w = windows(P0, now, syms=('S0', 'S1')); w[2]['observed'] = ['S0']
        m = ev.monitor(w, windows(P0, now)+nav([], P0, now), P0, now)
        self.assertIn('partial windows (incomplete symbol coverage)', m['reasons'])

    def test_monitor_endpoint_registered_read_only(self):
        import inspect
        from research import spot_led_forward_v4 as v4
        src = inspect.getsource(v4.install)
        self.assertIn("'/spot-led-v4/monitor'", src); self.assertNotIn('commit_tick(url', src.split("'/spot-led-v4/monitor'")[1].split('@app.get')[0])


class MonitorPostDeployTests(unittest.TestCase):
    """Dot DOT-20261227-0030-PR188-POSTDEPLOY: asymmetric open trade, defective rows, warm-up, snapshot."""
    def test_asymmetric_open_v4_is_pending_not_unknown(self):
        now = P0+3*DAY; c = P0+DAY; w = windows(P0, now)
        v3 = [sigrow('A', c, opened=True), opn('A', c), cls('A', c, 100., 100.1)]     # V3 closed after 15 min
        v4 = [sigrow('A', c, opened=True), dict(opn('A', c), exit_due=c+4*3600_000)]     # V4 legitimately still open (<4 h)
        now = c+3600_000; w = windows(P0, now); s4 = dict(positions={'A': dict(id=f'A:{c}')})
        m = ev.monitor(v3+w, v4+w+nav([], P0, now), P0, now, None, dict(positions={}), s4)
        self.assertEqual(m['status'], 'OK', m['reasons']); self.assertEqual(m['unknown_share'], 0.)
        self.assertEqual(m['states_v4']['OPEN_PENDING'], 1)
        # NO_FILL on one leg, OPEN_PENDING on the other is also fine
        v3n = [sigrow('A', c)]
        self.assertEqual(ev.monitor(v3n+w, v4+w+nav([], P0, now), P0, now, None, {}, s4)['status'], 'OK')

    def test_unresolved_signals_without_open_are_not_exempt(self):
        now = P0+3*DAY; c = P0+DAY; w = windows(P0, now)
        bad = [sigrow('A', c, terminal=False)]                     # never resolved, no OPEN on either leg
        m = ev.monitor(bad+w, bad+w+nav([], P0, now), P0, now)
        self.assertEqual(m['status'], 'STOP'); self.assertEqual(m['unknown_share'], 1.)
        self.assertEqual(m['states_v3']['UNKNOWN'], 1)

    def test_missing_v4_row_still_stops(self):
        now = P0+3*DAY; c = P0+DAY; w = windows(P0, now)
        v3 = [sigrow('A', c, opened=True), opn('A', c)]
        m = ev.monitor(v3+w, w+nav([], P0, now), P0, now)
        self.assertEqual(m['status'], 'STOP'); self.assertEqual(m['states_v4']['MISSING'], 1)

    def test_first_minutes_of_p_warm_up_not_stop(self):
        for dt in (1, 60_000, 2*STEP-1):
            now = P0+dt
            m = ev.monitor([], nav([], P0, P0), P0, now)
            self.assertEqual(m['status'], 'WARMING_UP', (dt, m))
        self.assertEqual(ev.monitor([], [], P0, P0+60_000, dict(healthy=False))['status'], 'STOP')   # health still STOP
        now = P0+2*STEP+1000                                        # first window completed + grace
        m = ev.monitor(windows(P0, P0), windows(P0, P0)+nav([], P0, P0+STEP), P0, now)
        self.assertEqual(m['status'], 'OK', m['reasons']); self.assertEqual(m['checked_until'], P0+STEP)
        self.assertEqual(ev.monitor([], nav([], P0, P0+STEP), P0, now)['status'], 'STOP')   # window rows absent

    def test_snapshot_single_repeatable_read_transaction(self):
        import inspect
        from research import spot_led_forward_v4 as v4
        src = inspect.getsource(ev.load_snapshot)
        self.assertIn('REPEATABLE READ READ ONLY', src); self.assertEqual(src.count('v2.connect('), 1)
        ep = inspect.getsource(v4.install).split("'/spot-led-v4/monitor'")[1].split('@app.get')[0]
        self.assertIn('ev.load_snapshot', ep); self.assertNotIn('ev.load,', ep); self.assertNotIn('read_state', ep)


class MonitorPR189Tests(unittest.TestCase):
    """Dot DOT-20261227-0100-PR189: OPEN_PENDING verified against DB state and exit deadline; extra V4."""
    def setUp(self):
        self.c = P0+DAY; c = self.c
        self.v3 = [sigrow('A', c, opened=True), opn('A', c), cls('A', c, 100., 100.1)]
        self.v4 = [sigrow('A', c, opened=True), dict(opn('A', c), exit_due=c+4*3600_000)]
        self.held = dict(positions={'A': dict(id=f'A:{c}')})

    def run_m(self, now, s4, s3={}):
        w = windows(P0, now)
        return ev.monitor(self.v3+w, self.v4+w+nav([], P0, now), P0, now, None, s3, s4)

    def test_legit_pending_under_fuse_ok(self):
        self.assertEqual(self.run_m(self.c+3600_000, self.held)['status'], 'OK')

    def test_open_without_position_in_state_unknown(self):
        m = self.run_m(self.c+3600_000, dict(positions={}))
        self.assertEqual(m['status'], 'STOP'); self.assertEqual(m['pending_issues_v4'], {f'A:{self.c}': 'open_not_in_state'})

    def test_overdue_open_unknown_even_if_still_held(self):
        m = self.run_m(self.c+2*DAY, self.held)                      # 48 h after OPEN, quote unavailable
        self.assertEqual(m['status'], 'STOP'); self.assertEqual(m['pending_issues_v4'], {f'A:{self.c}': 'overdue_exit'})

    def test_state_unavailable_unknown(self):
        m = self.run_m(self.c+3600_000, None)
        self.assertEqual(m['states_v4']['UNKNOWN'], 1); self.assertEqual(m['status'], 'STOP')

    def test_extra_v4_signal_stops_only_after_dq_end(self):
        c = P0+DAY; now = c+3600_000; w = windows(P0, now)
        v4 = [sigrow('B', c)]
        m = ev.monitor(w, v4+w+nav([], P0, now), P0, now, None, {}, {})
        self.assertIn('extra V4 signals not in V3 stream: 1', m['reasons'])
        fresh = [sigrow('B', now//STEP*STEP)]                          # window not yet past grace
        m2 = ev.monitor(w, fresh+w+nav([], P0, now), P0, now, None, {}, {})
        self.assertEqual(m2['status'], 'OK', m2['reasons'])
