import asyncio
import json
import os
import time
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
        prices, tick, chosen, count, cov = m.shortlist(self.rows, self.now, self.prev)
        self.assertNotIn("X0USDT", prices)
        self.assertEqual((chosen, count), ([], 0))
        self.assertEqual((cov["linked"], cov["stale"], cov["comparable"]), (False, 1, 0))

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


class R1Fixes(unittest.IsolatedAsyncioTestCase):
    """Dot DOT-20261229-1930-PR195-R1: cooldown, coverage, provenance."""
    def setUp(self):
        base = Runtime(); base.setUp()
        self.end, self.now, self.rows, self.prev, self.bars = base.end, base.now, base.rows, base.prev, base.bars
        for i, r in enumerate(self.rows):
            r["lastId"] = 1000 + i

    def public(self, rows=None):
        async def get(client, path, params):
            return (rows if rows is not None else self.rows) if path == "/api/v3/ticker/24hr" else self.bars
        return get

    async def run_observe(self, prev, rows=None, url=None):
        with patch.object(m, "millis", return_value=self.now), patch.object(
                m.feed, "spot_get", side_effect=self.public(rows)):
            return await m.observe(None, self.end, prev, set(), url)

    async def test_disjoint_snapshot_is_no_comparable_not_observed(self):
        prev = dict(end=self.end - m.STEP, prices={"AUSDT": 100})
        r = await self.run_observe(prev, rows=[dict(symbol="BUSDT", closeTime=self.now - 1,
                                                    quoteVolume=5, lastPrice=120, lastId=1)])
        self.assertEqual(r["status"], "NO_COMPARABLE")
        self.assertEqual(m.summary(r)["status"], "NO_COMPARABLE")
        self.assertEqual((r["coverage"]["comparable"], r["coverage"]["missing"], r["coverage"]["new"]), (0, 1, 1))

    async def test_low_coverage_is_partial_even_if_all_checked(self):
        r = await self.run_observe(self.prev, rows=self.rows[:5])
        self.assertEqual(r["coverage"]["ratio"], 0.25)
        self.assertTrue(all(c["watch"] is not None for c in r["candidates"].values()))
        self.assertEqual(r["status"], "PARTIAL")

    async def test_full_window_observed_with_provenance(self):
        r = await self.run_observe(self.prev)
        self.assertEqual(r["status"], "OBSERVED")
        self.assertEqual(r["tick"]["X3USDT"], [100.3, -1, 1003])
        self.assertEqual(len(r["ticker_sha256"]), 64)
        c = r["candidates"]["X19USDT"]
        self.assertEqual(len(c["bars"]), 25)
        self.assertEqual(c["received"], self.now)
        self.assertEqual(r["notes"]["eligibility"], "symbolStatus_not_requested")
        payload = m.persisted(r)
        self.assertNotIn("prices", payload)
        json.dumps(payload, allow_nan=False)

    async def test_ban_persisted_immediately_on_418(self):
        import httpx
        req = httpx.Request("GET", "https://x")
        err = httpx.HTTPStatusError("ban", request=req, response=httpx.Response(418, request=req))
        with patch.object(m.feed, "spot_get", side_effect=err), patch.object(
                m.v3, "persist_spot_cooldown", new=AsyncMock()) as persist:
            with self.assertRaises(httpx.HTTPStatusError):
                await m.guarded_get(None, "/api/v3/ticker/24hr", {}, "db")
            persist.assert_awaited_once_with("db")

    async def test_worker_fail_closed_on_cooldown_read_failure(self):
        state = {}
        sleeps = []
        async def sleep(sec):
            sleeps.append(sec)
            if len(sleeps) > 1:
                raise asyncio.CancelledError
        with patch.object(m.v3, "sync_spot_cooldown", new=AsyncMock(side_effect=OSError("db"))), \
                patch.object(m.feed, "spot_get", new=AsyncMock()) as get, \
                patch.object(m, "save_unknown") as unknown, \
                patch.object(m, "persist_ban", new=AsyncMock()), \
                patch.object(m.asyncio, "sleep", side_effect=sleep):
            with self.assertRaises(asyncio.CancelledError):
                await m.worker("db", state)
        get.assert_not_awaited()
        unknown.assert_called_once()
        self.assertEqual((state["status"], state["error"]), ("UNKNOWN", "OSError"))
        self.assertEqual(state["counts"]["unknown_saved"], 1)

    async def test_worker_persists_ban_on_shutdown(self):
        from market_data import market
        old = market.blocked["binance"]
        market.blocked["binance"] = time.time() + 3600
        self.addCleanup(market.blocked.__setitem__, "binance", old)
        async def sleep(sec):
            raise asyncio.CancelledError
        with patch.object(m.v3, "persist_spot_cooldown", new=AsyncMock()) as persist, \
                patch.object(m.asyncio, "sleep", side_effect=sleep):
            with self.assertRaises(asyncio.CancelledError):
                await m.worker("db", {})
        persist.assert_awaited_once_with("db")
