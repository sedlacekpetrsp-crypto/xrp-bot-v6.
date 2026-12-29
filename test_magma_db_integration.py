"""Real-Postgres integration for MAGMA #195 (Dot R1): window persistence + shared durable cooldown.

Runs only against a THROWAWAY local DB (same fail-closed guard as test_spot_led_db_integration).
"""
import asyncio
import json
import time
import unittest
from unittest.mock import AsyncMock, patch

from test_spot_led_db_integration import LOCAL, URL, _isolate


@unittest.skipUnless(LOCAL, 'needs SPOT_LED_TEST_DB_URL (localhost) + SPOT_LED_TEST_DB_DISPOSABLE=1')
class MagmaDbIntegration(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from research import spot_led_forward as b
        from research import magma_runtime as m
        from market_data import market
        self.b, self.m, self.market = b, m, market
        self._real, b.connect = _isolate(b)
        self.addCleanup(setattr, b, 'connect', self._real)
        with b.connect(URL) as c:
            for t in (b.STATE_TABLE, b.EVENT_TABLE, 'magma_paper_windows'):
                c.execute(f'DROP TABLE IF EXISTS {t}')
        b.init_db(URL)
        old = market.blocked['binance']
        self.addCleanup(market.blocked.__setitem__, 'binance', old)
        market.blocked['binance'] = 0.

    def rows(self):
        with self.b.connect(URL) as c:
            return c.execute('SELECT bar_ms, payload FROM magma_paper_windows ORDER BY bar_ms').fetchall()

    def test_save_observed_unknown_and_duplicate(self):
        m = self.m
        end = 100 * m.STEP
        result = dict(end=end, seen=end + m.START, prices={'AUSDT': 1.}, tick={'AUSDT': [1., -5, 7]},
                      rising=0, coverage=dict(linked=True, comparable=0), status='NO_COMPARABLE', candidates={})
        m.save(URL, result)
        with self.assertRaises(ValueError):
            m.save(URL, result)
        m.save_unknown(URL, end + m.STEP, 'TimeoutError')
        got = self.rows()
        self.assertEqual([r[0] for r in got], [end, end + m.STEP])
        self.assertEqual(got[0][1]['status'], 'NO_COMPARABLE')
        self.assertNotIn('prices', got[0][1])
        self.assertEqual(got[0][1]['tick'], {'AUSDT': [1., -5, 7]})
        self.assertEqual((got[1][1]['status'], got[1][1]['reason']), ('UNKNOWN', 'TimeoutError'))

    async def test_418_ban_survives_restart_and_blocks_next_request(self):
        import httpx
        m, market = self.m, self.market
        req = httpx.Request('GET', 'https://api.binance.com/api/v3/ticker/24hr')
        resp = httpx.Response(418, request=req, headers={'Retry-After': '3600'})

        class Client:
            calls = 0
            async def get(self, *a, **k):
                Client.calls += 1
                return resp
        with self.assertRaises(httpx.HTTPStatusError):
            await m.guarded_get(Client(), '/api/v3/ticker/24hr', {}, URL)
        self.assertEqual(Client.calls, 1)
        durable = self.b.read_cooldown(URL)
        self.assertGreater(durable, time.time() + 3000)
        # "Restart": in-memory guard lost; fail-closed sync restores it before any GET.
        market.blocked['binance'] = 0.
        await m.v3.sync_spot_cooldown(URL)
        from market_data import MarketDataUnavailable
        with self.assertRaises(MarketDataUnavailable):
            await m.guarded_get(Client(), '/api/v3/ticker/24hr', {}, URL)
        self.assertEqual(Client.calls, 1)

    async def test_worker_saves_unknown_when_banned_and_makes_no_request(self):
        m, market = self.m, self.market
        self.b.persist_cooldown(URL, time.time() + 3600)   # ban written earlier by V3/V2
        sleeps = []
        async def sleep(sec):
            sleeps.append(sec)
            if len(sleeps) > 1:
                raise asyncio.CancelledError
        state = {}
        with patch.object(m.v3, 'read_state', return_value={'universe': ['XRPUSDT']}), \
                patch.object(m.asyncio, 'sleep', side_effect=sleep), \
                patch.object(m.httpx, 'AsyncClient') as client:
            client.return_value.__aenter__ = AsyncMock(return_value=None)
            client.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch.object(m, 'millis', side_effect=lambda: 100 * m.STEP + m.START + 1):
                with self.assertRaises(asyncio.CancelledError):
                    await m.worker(URL, state)
        self.assertEqual(state['status'], 'UNKNOWN')
        self.assertEqual(state['error'], 'MarketDataUnavailable')
        got = self.rows()
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0][1]['reason'], 'MarketDataUnavailable')

    async def test_db_read_failure_is_fail_closed(self):
        m = self.m
        with self.b.connect(URL) as c:
            c.execute(f'DROP TABLE {self.b.STATE_TABLE}')
        get = AsyncMock()
        with patch.object(m.feed, 'spot_get', new=get):
            with self.assertRaises(Exception):
                await m.v3.sync_spot_cooldown(URL)
        get.assert_not_awaited()


if __name__ == '__main__':
    unittest.main()
