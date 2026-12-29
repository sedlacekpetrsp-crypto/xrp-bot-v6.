import asyncio
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from research import magma_runtime as m


class Runtime(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.end = 100 * m.STEP
        self.now = self.end + m.START
        self.rows = [dict(symbol=f"X{i}USDT", closeTime=self.now-1,
                          quoteVolume=2000, lastPrice=100+i/10) for i in range(20)]
        self.prev = dict(end=self.end-m.STEP, prices={r["symbol"]: 100 for r in self.rows})
        self.bars = [[t, 0, 0, 0, 100, 10, t+m.STEP-1, 1000, 0, 7]
                     for t in range(self.end-25*m.STEP, self.end, m.STEP)]
        self.bars[-1][4] = 101
        self.bars[-1][7] = 4000

    async def test_observe(self):
        async def public(client, path, params):
            if path == "/api/v3/ticker/24hr":
                return self.rows
            self.assertEqual(path, "/api/v3/klines")
            return [] if params["symbol"] == "X18USDT" else self.bars
        with patch.object(m, "millis", return_value=self.now), patch.object(
                m.feed, "spot_get", side_effect=public) as get:
            r = m.summary(await m.observe(None, self.end, self.prev, {"X17USDT"}))
            self.assertEqual(get.await_count, 13)
            self.assertEqual((r["selected"], r["checked"], r["status"]), (12, 11, "PARTIAL"))
            self.assertTrue(r["candidates"]["X19USDT"]["watch"])
            self.assertFalse(r["candidates"]["X17USDT"]["outside"])
            self.assertIsNone(r["candidates"]["X18USDT"]["watch"])

    def test_gap_and_future(self):
        self.prev["end"] -= m.STEP
        self.rows[0]["closeTime"] = self.now + 1
        prices, chosen, count = m.shortlist(self.rows, self.now, self.prev)
        self.assertNotIn("X0USDT", prices)
        self.assertEqual((chosen, count), ([], 0))

    async def test_late(self):
        with patch.object(m, "millis", side_effect=[self.now, self.end+m.STOP]), patch.object(
                m.feed, "spot_get", return_value=self.rows):
            with self.assertRaises(ValueError):
                await m.observe(None, self.end, self.prev, set())

    async def test_service_guard_and_shutdown(self):
        from fastapi import FastAPI
        app = FastAPI()
        m.install(app, SimpleNamespace(DATABASE_URL="test"))
        status = next(r.endpoint for r in app.routes if r.path == "/magma-paper/status")
        with patch.dict(os.environ, {"RENDER_SERVICE_ID": "other", "MAGMA_PAPER_DISABLED":"0"}):
            await app.router.on_startup[-1]()
            self.assertFalse(json.loads((await status()).body)["running"])
        with patch.dict(os.environ, {"RENDER_SERVICE_ID": m.feed.SERVICE,
                                    "MAGMA_PAPER_DISABLED":"0"}), patch.object(
                m, "worker", new=AsyncMock()) as fake:
            await app.router.on_startup[-1]()
            await app.router.on_startup[-1]()
            self.assertEqual(fake.call_count, 1)
            self.assertFalse(json.loads((await status()).body)["orders_enabled"])
            await app.router.on_shutdown[-1]()
            self.assertFalse(json.loads((await status()).body)["running"])
