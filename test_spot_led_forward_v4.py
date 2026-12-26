"""V4_ADAPTIVE_EXIT (frozen protocol rev 3a) - pure rule tests."""
import unittest
from research import spot_led_forward as v2
from research import spot_led_forward_v4 as b

T = 1_800_000_000_000
STEP = v2.STEP


def quote(t, bid=100., ask=100.01, depth=100.): return dict(time=t, bidPrice=bid, askPrice=ask, bidQty=depth, askQty=depth)
def sig(close, side=1): return dict(close=close, side=side, received_at=close+2000)


def state():
    s = b.initial(); s['universe'] = ['BTCUSDT', 'ETHUSDT']; return s


class V4Tests(unittest.TestCase):
    def opened(self, side=1, px=100.):
        now = T+5000; f = {'BTCUSDT': now+8*3600000}
        s, e = b.advance(state(), {'BTCUSDT': quote(now, px, px+.01)}, {'BTCUSDT': sig(T, side)}, f, now)
        self.assertEqual([x['kind'] for x in e], ['SIGNAL', 'OPEN']); self.assertTrue(e[0]['opened'])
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

    def test_signal_ledger_records_unfilled(self):
        now = T+5000; f = {'BTCUSDT': now+v2.HOLD+60000}   # inside funding buffer -> rejected
        s, e = b.advance(state(), {'BTCUSDT': quote(now)}, {'BTCUSDT': sig(T)}, f, now)
        self.assertEqual([x['kind'] for x in e], ['SIGNAL']); self.assertFalse(e[0]['opened'])
        self.assertEqual(e[0]['signal_id'], f'BTCUSDT:{T}'); self.assertEqual(s['opportunities'], 1)

    def test_no_universe_no_action(self):
        s, e = b.advance(b.initial(), {'BTCUSDT': quote(T+5000)}, {'BTCUSDT': sig(T)}, {}, T+5000)
        self.assertEqual(e, [])

    def test_v3_hooks_isolated(self):
        import asyncio
        from research import spot_led_forward_v3 as v3
        calls = []
        async def bad(*a): raise RuntimeError('x')
        async def good(*a): calls.append(a)
        v3.FULL_TICK_HOOKS[:] = [bad, good]
        try: asyncio.run(v3.run_full_tick_hooks({}, {}, {}, 1))
        finally: v3.FULL_TICK_HOOKS[:] = []
        self.assertEqual(calls, [({}, {}, {}, 1)])

    def test_card(self):
        self.assertIn('/spot-led-v4/trades', b.enhance('<body></body>'))
