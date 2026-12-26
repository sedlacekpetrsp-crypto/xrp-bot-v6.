"""V4_ADAPTIVE_EXIT (frozen protocol rev 3a) - pure rule tests."""
import unittest
from research import spot_led_forward as v2
from research import spot_led_forward_v4 as b

T = 1_800_000_000_000
STEP = v2.STEP


def quote(t, bid=100., ask=100.01, depth=100.): return dict(time=t, bidPrice=bid, askPrice=ask, bidQty=depth, askQty=depth)
def sig(close, side=1): return dict(close=close, side=side, received_at=close+2000, spot_return=.003*side, perp_return=0., taker_buy_share=.7 if side > 0 else .3)


def state():
    s = b.initial(); s['universe'] = ['BTCUSDT', 'ETHUSDT']; return s


class V4Tests(unittest.TestCase):
    def opened(self, side=1, px=100.):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, e = b.advance(state(), {'BTCUSDT': quote(now, px, px+.01)}, {'BTCUSDT': sig(T, side)}, f, now)
        self.assertEqual([x['kind'] for x in e], ['OPEN'])
        return s, now, f

    def test_net_bps_units_and_threshold(self):
        # long entry at ask 100.01*(1+2bp); exit bid 100.60*(1-2bp): ~+59 bp gross - ~19 bp fees ~ +36 bp net
        s, now, f = self.opened()
        p = s['positions']['BTCUSDT']
        price = 100.60*(1-v2.ADVERSE); val = v2.pnl(p, price)
        bps = 10000.*val/(p['entry']*p['qty'])
        self.assertTrue(30 < bps < 45, bps)

    def test_r2_activation_alone_does_not_close_then_trail_exits(self):
        s, now, f = self.opened()
        s, e = b.advance(s, {'BTCUSDT': quote(now+5000, 100.60, 100.61)}, {}, f, now+5000, exits_only=True)
        self.assertEqual(e, []); self.assertGreaterEqual(s['positions']['BTCUSDT']['mfe_bps'], 30)
        s, e = b.advance(s, {'BTCUSDT': quote(now+10000, 100.30, 100.31)}, {}, f, now+10000, exits_only=True)
        self.assertEqual(e[0]['reason'], 'R2_TRAIL'); self.assertTrue(e[0]['cost_complete'])
        self.assertLess(e[0]['hold_ms'], 60000)      # no minimum hold, exit after seconds
        self.assertIsNotNone(e[0]['mfe_bps'])

    def test_no_net_trigger_without_verified_funding(self):
        s, now, f = self.opened()
        s, e = b.advance(s, {'BTCUSDT': quote(now+5000, 100.60, 100.61)}, {}, {}, now+5000, exits_only=True)
        self.assertEqual(e, []); self.assertNotIn('mfe_bps', s['positions']['BTCUSDT'])

    def test_r1_same_stop_as_v3_without_funding(self):
        s, now, f = self.opened()
        s, e = b.advance(s, {'BTCUSDT': quote(now+5000, 98.9, 98.91)}, {}, {}, now+5000, exits_only=True)
        self.assertEqual(e[0]['reason'], 'R1_STOP'); self.assertFalse(e[0]['cost_complete'])   # funding unverified -> quarantine

    def test_r4_before_boundary(self):
        now = T+5000; f = {'BTCUSDT': now+v2.HOLD+130000}   # passes V3 entry buffer (HOLD+120 s)
        s, e = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        t = f['BTCUSDT']-b.R4_LEAD_MS
        s2, e = b.advance(s, {'BTCUSDT': quote(t-1000)}, {}, f, t-1000, exits_only=True); self.assertEqual(e, [])
        s2, e = b.advance(s2, {'BTCUSDT': quote(t)}, {}, f, t, exits_only=True)
        self.assertEqual(e[0]['reason'], 'R4_FUNDING')

    def test_no_fixed_15_min_exit_and_r5_fuse(self):
        s, now, f = self.opened()
        t = now+v2.HOLD+60000      # past V3's 15 min: V4 stays open
        s, e = b.advance(s, {'BTCUSDT': quote(t)}, {}, f, t, exits_only=True)
        self.assertEqual(e, []); self.assertIn('BTCUSDT', s['positions'])
        self.assertEqual(s['positions']['BTCUSDT']['exit_due'], s['positions']['BTCUSDT']['filled_at']+b.R5_FUSE_MS)
        t = s['positions']['BTCUSDT']['filled_at']+b.R5_FUSE_MS
        s, e = b.advance(s, {'BTCUSDT': quote(t)}, {}, {'BTCUSDT': now+8*3600000}, t, exits_only=True)
        self.assertEqual(e[0]['reason'], 'R5_FUSE')

    def test_r3_only_on_confirmed_new_signal(self):
        s, now, f = self.opened()
        nxt = T+STEP; t = nxt+5000
        for x in range(now+20000, t, 20000):   # continuous funding observation (no gap), flat price
            s, _ = b.advance(s, {'BTCUSDT': quote(x, 100.005, 100.015)}, {}, f, x, exits_only=True)
        # missing/unreceived candle != 0
        s1, e = b.advance(s, {'BTCUSDT': quote(t, 99.95, 99.96)}, {'BTCUSDT': dict(close=nxt, side=0)}, f, t)
        self.assertFalse([x for x in e if x['kind'] == 'CLOSE'])
        # confirmed reversal closes
        s2, e = b.advance(s, {'BTCUSDT': quote(t, 100.2, 100.21)}, {'BTCUSDT': sig(nxt, -1)}, f, t)
        self.assertEqual([x['reason'] for x in e if x['kind'] == 'CLOSE'], ['R3_REVERSAL'])
        # confirmed fade with net <= 0 closes; with net > 0 does not
        s3, e = b.advance(s, {'BTCUSDT': quote(t, 99.95, 99.96)}, {'BTCUSDT': sig(nxt, 0)}, f, t)
        self.assertEqual([x['reason'] for x in e if x['kind'] == 'CLOSE'], ['R3_FADE'])
        s4, e = b.advance(s, {'BTCUSDT': quote(t, 100.25, 100.26)}, {'BTCUSDT': sig(nxt, 0)}, f, t)
        self.assertFalse([x for x in e if x['kind'] == 'CLOSE'])

    def test_no_universe_no_action(self):
        s, e = b.advance(b.initial(), {'BTCUSDT': quote(T+5000)}, {'BTCUSDT': sig(T)}, {}, T+5000)
        self.assertEqual(e, [])

    def test_v3_hooks_isolated_and_non_blocking(self):
        from research import spot_led_forward_v3 as v3
        calls = []
        def bad(*a): raise RuntimeError('x')
        def good(*a): calls.append(a)
        v3.FULL_TICK_HOOKS[:] = [bad, good]
        try: v3.run_full_tick_hooks({}, {}, {}, 1, {'rev': 1})
        finally: v3.FULL_TICK_HOOKS[:] = []
        self.assertEqual(calls, [({}, {}, {}, 1, {'rev': 1})])
        import inspect
        self.assertNotIn('await run_full_tick_hooks', inspect.getsource(v3.worker))

    def test_card(self):
        self.assertIn('/spot-led-v4/trades', b.enhance('<body></body>'))


class DotPR186Tests(unittest.TestCase):
    """Dot DOT-20261226-1400-PR186."""
    def test_no_net_trigger_after_funding_gap_even_with_new_observation(self):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, _ = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        t = now+70000   # > MAX_FUNDING_GAP without observation -> gap
        s, e = b.advance(s, {'BTCUSDT': quote(t, 100.60, 100.61)}, {}, f, t, exits_only=True)
        self.assertEqual(e, []); self.assertTrue(s['positions']['BTCUSDT']['funding_gap']); self.assertNotIn('mfe_bps', s['positions']['BTCUSDT'])
        s, e = b.advance(s, {'BTCUSDT': quote(t+5000, 100.30, 100.31)}, {}, f, t+5000, exits_only=True)
        self.assertEqual(e, [])
        s, e = b.advance(s, {'BTCUSDT': quote(t+10000, 98.9, 98.91)}, {}, f, t+10000, exits_only=True)
        self.assertEqual(e[0]['reason'], 'R1_STOP'); self.assertFalse(e[0]['cost_complete'])

    def test_mfe_mae_recorded_on_final_risk_exit(self):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, _ = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        s, e = b.advance(s, {'BTCUSDT': quote(now+5000, 98.9, 98.91)}, {}, f, now+5000, exits_only=True)
        self.assertEqual(e[0]['reason'], 'R1_STOP'); self.assertLess(e[0]['mae_bps'], -100)

    def test_r3_missing_counted(self):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, _ = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        nxt = T+STEP
        s, e = b.advance(s, {'BTCUSDT': quote(nxt+5000, 99.95, 99.96)}, {'BTCUSDT': dict(close=nxt, side=0)}, f, nxt+5000)
        self.assertEqual(s['positions']['BTCUSDT']['r3_missing'], 1)



def leg_tick(mod, st, quotes, signals, f, now, leg):
    """Pure equivalent of a commit: advance + per-leg ledger (as commit_tick does)."""
    new, ev = mod.advance(st, quotes, signals, f, now)
    led = v2.ledger_events(st, new, signals, quotes, now, set(new['universe']), leg) if new.get('last_tick') == now else []
    return new, [x for x in led if x['kind'] != 'WINDOW']+ev


class DotPR186R2Tests(unittest.TestCase):
    """Dot DOT-20261226-1430-PR186-R2: per-leg ledgers, R3 persistence, audit trail."""
    def test_v3_open_v4_no_quote_then_v4_open_legs_independent(self):
        from research import spot_led_forward_v3 as v3
        now = T+5000; f = {'BTCUSDT': now+8*3600000}; g = {'BTCUSDT': sig(T)}
        s3 = v3.initial(); s3['universe'] = ['BTCUSDT', 'ETHUSDT']
        s3, e3 = leg_tick(v3, s3, {'BTCUSDT': quote(now)}, g, f, now, 'V3')
        s4, e4 = leg_tick(b, state(), {}, g, f, now, 'V4')
        self.assertEqual((e3[0]['outcome'], e3[0]['leg']), ('OPEN', 'V3')); self.assertEqual(e4[0]['outcome'], 'no_valid_quote')
        self.assertFalse(e4[0]['terminal'])
        s3b, e3b = leg_tick(v3, s3, {'BTCUSDT': quote(now+20000)}, g, f, now+20000, 'V3')   # V3 consumed: no new V3 row
        self.assertEqual([x for x in e3b if x['kind'] == 'SIGNAL'], [])
        s4b, e4b = leg_tick(b, s4, {'BTCUSDT': quote(now+20000)}, g, f, now+20000, 'V4')
        self.assertEqual([x['kind'] for x in e4b], ['SIGNAL', 'OPEN']); self.assertEqual(e4b[0]['id'], e4[0]['id'])
        self.assertEqual(e4b[0]['leg'], 'V4'); self.assertNotIn('v3_outcome', e4b[0])
        self.assertEqual(s4b['opportunities'], 1)        # unique id counted once despite retry

    def test_v4_terminal_reject_does_not_touch_v3_leg(self):
        from research import spot_led_forward_v3 as v3
        now = T+5000; f = {'BTCUSDT': now+v2.HOLD+60000}; g = {'BTCUSDT': sig(T)}   # funding buffer -> reject
        s4, e4 = leg_tick(b, state(), {'BTCUSDT': quote(now)}, g, f, now, 'V4')
        self.assertEqual(e4[0]['outcome'], 'funding_window'); self.assertTrue(e4[0]['terminal'])
        s3 = v3.initial(); s3['universe'] = ['BTCUSDT']
        s3, e3 = leg_tick(v3, s3, {}, g, f, now, 'V3')
        self.assertEqual(e3[0]['leg'], 'V3'); self.assertEqual(e3[0]['outcome'], 'no_valid_quote')

    def test_r3_reversal_survives_newer_exit_tick(self):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, _ = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        nxt = T+STEP
        for x in range(now+20000, nxt+6000, 20000):
            s, _ = b.advance(s, {'BTCUSDT': quote(x, 100.005, 100.015)}, {}, f, x, exits_only=True)
        s, e = b.advance(s, {'BTCUSDT': quote(nxt+6000, 100.005, 100.015)}, {}, f, nxt+6000, exits_only=True)   # newer exit tick
        s, e = b.advance(s, {'BTCUSDT': quote(nxt+5000)}, {'BTCUSDT': sig(nxt, -1)}, f, nxt+5000)               # delayed full tick
        self.assertFalse([x for x in e if x['kind'] == 'CLOSE']); self.assertIn('pending_r3', s['positions']['BTCUSDT'])
        s, e = b.advance(s, {'BTCUSDT': quote(nxt+11000, 100.2, 100.21)}, {}, f, nxt+11000, exits_only=True)
        self.assertEqual([x['reason'] for x in e if x['kind'] == 'CLOSE'], ['R3_REVERSAL'])
        s, e = b.advance(s, {'BTCUSDT': quote(nxt+16000)}, {}, f, nxt+16000, exits_only=True)
        self.assertEqual(e, [])

    def test_missing_bar_counted_and_long_first_gap_in_close(self):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, _ = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        nxt = T+STEP
        s, _ = b.advance(s, {'BTCUSDT': quote(nxt+5000)}, {}, f, nxt+5000)      # bar fully missing (sig None)
        self.assertEqual(s['positions']['BTCUSDT']['r3_missing'], 1)
        s, _ = b.advance(s, {'BTCUSDT': quote(nxt+25000)}, {}, f, nxt+25000)    # same bar again: counted once
        self.assertEqual(s['positions']['BTCUSDT']['r3_missing'], 1)
        s, e = b.advance(s, {'BTCUSDT': quote(nxt+30000, 98.9, 98.91)}, {}, f, nxt+30000, exits_only=True)
        c = [x for x in e if x['kind'] == 'CLOSE'][0]
        self.assertEqual(c['r3_missing'], 1); self.assertGreaterEqual(c['stale_gap_ms'], nxt+30000-(now+6000)-30000)
        self.assertGreater(c['stale_gap_ms'], 0)

    def test_late_confirmed_bar_undoes_missing(self):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, _ = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        nxt = T+STEP
        s, _ = b.advance(s, {'BTCUSDT': quote(nxt+5000)}, {}, f, nxt+5000)
        s, _ = b.advance(s, {'BTCUSDT': quote(nxt+25000)}, {'BTCUSDT': sig(nxt, 1)}, f, nxt+25000)
        self.assertEqual(s['positions']['BTCUSDT']['r3_missing'], 0)


class WindowHeartbeatTests(unittest.TestCase):
    def test_window_event_once_per_entry_window(self):
        st = state(); new, _ = b.advance(st, {}, {}, {}, T+5000)
        ev = v2.ledger_events(st, new, {}, {}, T+5000, set(new['universe']), 'V4')
        self.assertEqual([(x['kind'], x['id']) for x in ev], [('WINDOW', f'window:{T}')])
        new2, _ = b.advance(st, {}, {}, {}, T+100000)
        self.assertEqual(v2.ledger_events(st, new2, {}, {}, T+100000, set(new2['universe']), 'V4'), [])


class NavAuditTests(unittest.TestCase):
    def test_nav_point_on_economic_ticks_not_on_stale_full_tick(self):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, _ = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        n = v2.nav_event(s, now, 'V4'); self.assertEqual(n[0]['points'][0][0], now); self.assertEqual(n[0]['points'][0][3], 1)
        s, _ = b.advance(s, {'BTCUSDT': quote(now+9000)}, {}, f, now+9000, exits_only=True)
        self.assertEqual(len(v2.nav_event(s, now+9000, 'V4')), 1)
        s2, _ = b.advance(s, {'BTCUSDT': quote(now+8000)}, {}, f, now+8000)   # stale full tick behind exit watermark
        self.assertEqual(v2.nav_event(s2, now+8000, 'V4'), [])
        s3, _ = b.advance(s, {}, {}, f, now+12000, exits_only=True)          # no quote -> incomplete mark
        self.assertEqual(v2.nav_event(s3, now+12000, 'V4')[0]['incomplete'], 1)
