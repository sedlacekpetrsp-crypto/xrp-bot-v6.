import asyncio
import unittest
from unittest.mock import patch
from research import spot_led_capacity as c
from research import spot_led_forward as v2


class CapacityModelTests(unittest.TestCase):
    def test_constants_match_code(self):
        import inspect
        self.assertIn('+.12', inspect.getsource(v2.okx_get))
        self.assertEqual((c.EXIT_PERIOD, c.FUNDING_WAIT, c.FUNDING_TTL), (v2.EXIT_PERIOD, v2.FUNDING_WAIT, v2.FUNDING_TTL))
        self.assertEqual(c.MAX_SOURCE_AGE*1000, v2.MAX_QUOTE_AGE)

    def test_deadline_counts_gate_wait(self):
        # 30 simultaneous funding requests, empty gate: only floor((2-RTT)/0.12)+1 can answer in 2 s
        sim = c.Sim(cache=False)
        reqs = [sim.enqueue('funding', f'i{k}', c.FUNDING_WAIT) for k in range(30)]
        while sim.t < 3: sim.step(); sim.t = round(sim.t+c.DT, 6)
        ok = sum(1 for r in reqs if r['ok'])
        self.assertEqual(ok, int((c.FUNDING_WAIT-c.RTT)/c.GATE_SPACING)+1)

    def test_full_books_per_position_funding_continuity_below_60s(self):
        for cache, overlap in ((False, True), (True, True), (True, False)):
            r = c.simulate(seconds=1800., held=(10, 10, 10), cache=cache, overlap_v3_v4=overlap)
            self.assertEqual(r['never_valid'], 0)
            self.assertLess(r['max_valid_funding_gap_s']*1000, v2.MAX_FUNDING_GAP, cache)
            self.assertLess(r['ticker_age_at_commit_s']['max']*1000, v2.MAX_QUOTE_AGE)
        nc, wc = c.simulate(1800., (10, 10, 10), cache=False), c.simulate(1800., (10, 10, 10), cache=True)
        self.assertLess(wc['waiter_deadline_misses'], nc['waiter_deadline_misses']); self.assertLess(wc['gate_utilization'], nc['gate_utilization'])


class FundingCacheTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self): v2.FUNDING_CACHE.clear(); v2.FUNDING_INFLIGHT.clear()

    async def test_dedupe_concurrent_and_cache_hit(self):
        calls = []
        async def fake_get(client, path, params):
            calls.append(params['instId']); await asyncio.sleep(.01)
            return [dict(instId=params['instId'], ts='1', fundingTime='2')]
        with patch.object(v2, 'okx_get', fake_get):
            a, b = await asyncio.gather(v2.funding_row(None, 'X'), v2.funding_row(None, 'X'))
            c_ = await v2.funding_row(None, 'X')
        self.assertEqual(calls, ['X']); self.assertEqual(a, b); self.assertEqual(c_, a)

    async def test_waiter_timeout_does_not_cancel_shared_fetch_and_failure_not_cached(self):
        gate = asyncio.Event()
        async def slow(client, path, params):
            await gate.wait(); return [dict(instId='X', ts='1', fundingTime='2')]
        with patch.object(v2, 'okx_get', slow):
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(v2.funding_row(None, 'X'), .01)
            task = v2.FUNDING_INFLIGHT['X']; self.assertFalse(task.cancelled())
            gate.set(); self.assertEqual(await v2.funding_row(None, 'X'), dict(instId='X', ts='1', fundingTime='2'))
        v2.FUNDING_CACHE.clear(); v2.FUNDING_INFLIGHT.clear()
        async def fail(client, path, params): raise ValueError('OKX request rejected')
        with patch.object(v2, 'okx_get', fail):
            with self.assertRaises(ValueError): await v2.funding_row(None, 'Y')
        self.assertNotIn('Y', v2.FUNDING_CACHE)


class FundingCacheR3Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self): v2.FUNDING_CACHE.clear(); v2.FUNDING_INFLIGHT.clear()

    async def test_late_answer_after_all_waiters_timed_out_fills_cache_one_get(self):
        calls = []; gate = asyncio.Event()
        async def slow(client, path, params):
            calls.append(1); await gate.wait(); return [dict(instId='X', ts='5', fundingTime='9')]
        with patch.object(v2, 'okx_get', slow):
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(v2.funding_row(None, 'X'), .01)          # the only waiter times out
            gate.set(); await asyncio.sleep(0); await asyncio.sleep(0)
            await v2.FUNDING_INFLIGHT['X']                                      # task completes with no waiters
            self.assertIn('X', v2.FUNDING_CACHE)
            self.assertEqual(await v2.funding_row(None, 'X'), dict(instId='X', ts='5', fundingTime='9'))   # next tick: cache
        self.assertEqual(calls, [1])

    async def test_invalid_row_not_cached(self):
        async def bad(client, path, params): return [dict(instId='X', fundingTime='9')]      # no source ts
        with patch.object(v2, 'okx_get', bad):
            await v2.funding_row(None, 'X')
        self.assertNotIn('X', v2.FUNDING_CACHE)
