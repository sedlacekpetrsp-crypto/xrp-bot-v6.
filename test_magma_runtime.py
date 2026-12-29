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
                          quoteVolume=2000, lastPrice=100+i/10, lastId=1000+i) for i in range(20)]
        prev_seen = self.end - m.STEP + m.START
        self.prev = dict(end=self.end-m.STEP, seen=prev_seen,
                         prices={r["symbol"]: 100 for r in self.rows},
                         tick={r["symbol"]: [100, -1, 500+i, 2000] for i, r in enumerate(self.rows)})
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
        prev = dict(end=self.end - m.STEP, seen=self.prev["seen"], prices={"AUSDT": 100},
                    tick={"AUSDT": [100, -1, 1, 5]})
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
        self.assertEqual(r["tick"]["X3USDT"], [100.3, -1, 1003, 2000])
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


class R2Fixes(unittest.IsolatedAsyncioTestCase):
    """Dot DOT-20261229-1948-PR195-R2: source chronology, two-sided coverage, partial evidence."""
    def setUp(self):
        base = Runtime(); base.setUp()
        self.end, self.now, self.rows, self.prev, self.bars = base.end, base.now, base.rows, base.prev, base.bars

    def test_previous_subset_is_not_observed(self):
        # Dot repro: prev 10, current same 10 + 90 new -> comparable 10, ratio 1, but 10 % of current.
        prev = dict(self.prev, prices={f"X{i}USDT": 100 for i in range(10)})
        rows = self.rows[:10] + [dict(symbol=f"N{i}USDT", closeTime=self.now - 1, quoteVolume=5,
                                      lastPrice=1, lastId=1) for i in range(90)]
        _, _, _, _, cov = m.shortlist(rows, self.now, prev)
        self.assertEqual((cov["comparable"], cov["ratio"], cov["ratio_current"], cov["new"]), (10, 1.0, 0.1, 90))
        self.assertEqual(m.window_status(dict(coverage=cov, candidates={})), "PARTIAL")

    def test_older_source_is_regressed_not_a_move(self):
        # Dot repro: prev closeTime E-STEP+34999 / lastId 200; current closeTime E-STEP / lastId 190.
        prev_seen = self.end - m.STEP + 35_000
        prev = dict(end=self.end - m.STEP, seen=prev_seen, prices={"AUSDT": 100},
                    tick={"AUSDT": [100, -1, 200, 5]})
        rows = [dict(symbol="AUSDT", closeTime=self.end - m.STEP, quoteVolume=5, lastPrice=110, lastId=190)]
        _, _, chosen, rising, cov = m.shortlist(rows, self.end + 35_000, prev)
        self.assertEqual((chosen, rising, cov["comparable"], cov["regressed"]), ([], 0, 0, 1))
        # newer closeTime but lastId going back is also a regression
        rows[0].update(closeTime=self.end + 34_999)
        self.assertEqual(m.shortlist(rows, self.end + 35_000, prev)[4]["regressed"], 1)
        # same lastId with a different price is an invalid source
        rows[0].update(lastId=200)
        self.assertEqual(m.shortlist(rows, self.end + 35_000, prev)[4]["regressed"], 1)
        # same lastId, same price: valid, zero move
        rows[0].update(lastPrice=100)
        cov = m.shortlist(rows, self.end + 35_000, prev)[4]
        self.assertEqual((cov["comparable"], cov["regressed"]), (1, 0))

    def test_missing_metadata_is_unverified(self):
        prev = dict(self.prev, tick={})
        cov = m.shortlist(self.rows, self.now, prev)[4]
        self.assertEqual((cov["comparable"], cov["unverified"]), (0, 20))
        rows = [dict(r, lastId=-1) for r in self.rows]
        self.assertEqual(m.shortlist(rows, self.now, self.prev)[4]["unverified"], 20)

    async def _run(self, fail):
        import httpx
        calls = []
        async def get(client, path, params):
            calls.append(params.get("symbol"))
            if path == "/api/v3/ticker/24hr":
                return self.rows
            if len(calls) == 3:
                return await fail()
            return self.bars
        with patch.object(m, "millis", return_value=self.now), patch.object(
                m.feed, "spot_get", side_effect=get), patch.object(
                m.v3, "persist_spot_cooldown", new=AsyncMock()) as persist:
            r = await m.observe(None, self.end, self.prev, set(), "db")
        return r, calls, persist

    async def test_http_500_on_second_candidate_keeps_first(self):
        import httpx
        async def fail():
            req = httpx.Request("GET", "https://x")
            raise httpx.HTTPStatusError("500", request=req, response=httpx.Response(500, request=req))
        r, calls, persist = await self._run(fail)
        c = list(r["candidates"].values())
        self.assertIsNotNone(c[0]["watch"])
        self.assertEqual(c[1]["error"], "http_500")
        self.assertEqual(len(calls), 13)              # no retry / extra GET
        self.assertIsNone(r["stop_reason"])
        self.assertEqual(r["status"], "PARTIAL")
        persist.assert_not_awaited()

    async def test_timeout_on_second_candidate_keeps_first(self):
        async def fail():
            raise asyncio.TimeoutError
        r, calls, _ = await self._run(fail)
        c = list(r["candidates"].values())
        self.assertIsNotNone(c[0]["watch"])
        self.assertEqual(c[1]["error"], "deadline")
        self.assertEqual(len(calls), 13)
        self.assertEqual(r["status"], "PARTIAL")

    async def test_transport_error_keeps_first(self):
        import httpx
        async def fail():
            raise httpx.ConnectError("x")
        r, _, _ = await self._run(fail)
        c = list(r["candidates"].values())
        self.assertIsNotNone(c[0]["watch"])
        self.assertEqual(c[1]["error"], "ConnectError")

    async def test_429_stops_window_keeps_first_and_persists(self):
        import httpx
        async def fail():
            req = httpx.Request("GET", "https://x")
            raise httpx.HTTPStatusError("429", request=req, response=httpx.Response(429, request=req))
        r, calls, persist = await self._run(fail)
        c = list(r["candidates"].values())
        self.assertIsNotNone(c[0]["watch"])
        self.assertEqual(c[1]["error"], "http_429")
        self.assertTrue(all(x["error"] == "not_requested_http_429" for x in c[2:]))
        self.assertEqual(len(calls), 3)               # global stop: no further GET
        self.assertEqual((r["stop_reason"], r["status"]), ("http_429", "PARTIAL"))
        persist.assert_awaited_once_with("db")
        json.dumps(m.persisted(r), allow_nan=False)

    async def test_cooldown_stops_window(self):
        from market_data import MarketDataUnavailable
        async def fail():
            raise MarketDataUnavailable("binance cooldown")
        r, calls, _ = await self._run(fail)
        self.assertEqual((r["stop_reason"], len(calls)), ("cooldown", 3))

    async def test_worker_saves_partial_and_keeps_chain(self):
        state = {}
        saved = []
        partial = dict(end=self.end, seen=self.now, prices={}, tick={}, rising=0, stop_reason="http_429",
                       coverage=dict(linked=True, comparable=1, ratio=1, ratio_current=1), candidates={},
                       status="PARTIAL")
        n = []
        async def sleep(sec):
            n.append(sec)
            if len(n) > 2:
                raise asyncio.CancelledError
        with patch.object(m.v3, "sync_spot_cooldown", new=AsyncMock()), \
                patch.object(m.v3, "read_state", return_value=dict(universe=["X1USDT"])), \
                patch.object(m, "observe", new=AsyncMock(return_value=partial)), \
                patch.object(m, "save", side_effect=lambda u, r: saved.append(r)), \
                patch.object(m, "save_unknown") as unknown, \
                patch.object(m, "persist_ban", new=AsyncMock()) as ban, \
                patch.object(m.asyncio, "sleep", side_effect=sleep):
            with self.assertRaises(asyncio.CancelledError):
                await m.worker("db", state)
        self.assertEqual(saved, [partial])
        unknown.assert_not_called()
        self.assertEqual(state["status"], "PARTIAL")
        self.assertGreaterEqual(ban.await_count, 1)


class R3Capacity(unittest.IsolatedAsyncioTestCase):
    """Dot DOT-20261229-2100-PR195-R3: fail-closed request-weight admission before a window."""
    def setUp(self):
        from market_data import market
        self.market = market
        self.saved_block = market.blocked["binance"]
        market.blocked["binance"] = 0

    def tearDown(self):
        self.market.blocked["binance"] = self.saved_block

    def client(self, status=200, headers=None, exc=None):
        import httpx
        async def get(url, timeout):
            self.assertTrue(url.endswith("/api/v3/ping"))
            if exc:
                raise exc
            return httpx.Response(status, headers=headers or {}, request=httpx.Request("GET", url))
        return SimpleNamespace(get=AsyncMock(side_effect=get))

    async def test_admits_only_below_cap(self):
        ok = await m.capacity(self.client(headers={"x-mbx-used-weight-1m": str(m.USED_CAP - m.WINDOW_WEIGHT)}))
        self.assertEqual(ok, (True, m.USED_CAP - m.WINDOW_WEIGHT, None))
        low = await m.capacity(self.client(headers={"x-mbx-used-weight-1m": str(m.USED_CAP - m.WINDOW_WEIGHT + 1)}))
        self.assertEqual(low[0], False)
        self.assertEqual(low[2], "capacity_low")
        self.assertEqual(m.WINDOW_WEIGHT, 104)

    async def test_fail_closed(self):
        import httpx
        for client, why in ((self.client(), "weight_header_missing"),
                            (self.client(headers={"x-mbx-used-weight-1m": "x"}), "weight_header_missing"),
                            (self.client(headers={"x-mbx-used-weight-1m": "-1"}), "weight_header_invalid"),
                            (self.client(status=503), "http_503"),
                            (self.client(exc=httpx.ConnectError("x")), "ConnectError")):
            self.assertEqual(await m.capacity(client), (False, None, why))

    async def test_429_sets_and_persists_ban_and_cooldown_sends_nothing(self):
        with patch.object(m.v3, "persist_spot_cooldown", new=AsyncMock()) as persist:
            r = await m.capacity(self.client(status=429, headers={"Retry-After": "120"}), "db")
        self.assertEqual(r, (False, None, "http_429"))
        self.assertGreater(self.market.blocked["binance"], time.time() + 100)
        persist.assert_awaited_once()
        from market_data import MarketDataUnavailable
        c = self.client(headers={"x-mbx-used-weight-1m": "1"})
        with self.assertRaises(MarketDataUnavailable):   # R1 contract: UNKNOWN window, no request
            await m.capacity(c)
        c.get.assert_not_awaited()

    async def test_worker_skips_window_without_binance_data_request(self):
        state, saved = {}, []
        def skipped(url, end, used, why):
            saved.append((used, why))
            raise asyncio.CancelledError   # stop the loop after the first window
        with patch.object(m.v3, "sync_spot_cooldown", new=AsyncMock()), patch.object(
                m.v3, "read_state", return_value=dict(universe=["AUSDT"])), patch.object(
                m, "capacity", new=AsyncMock(return_value=(False, 990, "capacity_low"))), patch.object(
                m, "save_skipped", side_effect=skipped), patch.object(
                m, "observe", new=AsyncMock()) as observe, patch.object(
                m, "persist_ban", new=AsyncMock()), patch.object(m.asyncio, "sleep", new=AsyncMock()):
            with self.assertRaises(asyncio.CancelledError):
                await m.worker("db", state)
        self.assertEqual(saved, [(990, "capacity_low")])
        observe.assert_not_awaited()
