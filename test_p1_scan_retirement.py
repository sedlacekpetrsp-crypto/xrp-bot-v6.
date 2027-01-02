"""P1 (owner 2027-01-02, #145 8301610275): retire own scans of WHALE, BEST/EMA4h, AROON, SUPERTREND.
Flat/nonflat/unknown classification, supervisor start/drain/stop/restart, startup, rollback,
health freshness and the app wiring (AST, no fastapi needed). PAPER only.
"""
import ast
import asyncio
from pathlib import Path

import pytest

import p1_scan_retirement as p1

ROOT = Path(__file__).parent
POS = {"symbol": "XRPUSDT", "side": "LONG"}


# ---------------------------------------------------------------- WHALE

def whale_mem(**kw):
    s = dict(open_positions=[], open_position=None, persistence="postgres", persistence_error=None)
    s.update(kw)
    return s


def test_whale_flat_requires_db_and_memory():
    assert p1.classify_whale({"open_positions": [], "open_position": None}, whale_mem())[0] == p1.FLAT
    assert p1.classify_whale('{"open_positions": []}', whale_mem())[0] == p1.FLAT


@pytest.mark.parametrize("db,mem", [
    ({"open_positions": [POS]}, whale_mem()),
    ({"open_positions": []}, whale_mem(open_positions=[POS], open_position=POS)),
    ({"open_positions": [], "open_position": POS}, whale_mem()),
    (None, whale_mem(open_positions=[POS])),
])
def test_whale_nonflat(db, mem):
    assert p1.classify_whale(db, mem)[0] == p1.NONFLAT


@pytest.mark.parametrize("db,mem", [
    (None, whale_mem()),                                  # missing DB row
    ({}, whale_mem()),                                    # malformed DB state
    ({"open_positions": "x"}, whale_mem()),
    ("{not json", whale_mem()),
    ({"open_positions": []}, None),                       # no memory
    ({"open_positions": []}, whale_mem(open_positions=None)),
    ({"open_positions": []}, whale_mem(persistence="memory")),
    ({"open_positions": []}, whale_mem(persistence_error="boom")),
])
def test_whale_unknown_is_never_flat(db, mem):
    assert p1.classify_whale(db, mem)[0] == p1.UNKNOWN


# ---------------------------------------------------------------- BEST (+EMA 4h shares positions)

def test_best_flat():
    assert p1.classify_best({"positions": {}}, {}, True)[0] == p1.FLAT


@pytest.mark.parametrize("db,mem", [
    ({"positions": {"XRPUSDT": POS}}, {}),
    ({"positions": {}}, {"ETHUSDT": dict(POS, setup="EMA_4H")}),
    (None, {"XRPUSDT": POS}),
])
def test_best_nonflat(db, mem):
    assert p1.classify_best(db, mem, True)[0] == p1.NONFLAT


@pytest.mark.parametrize("db,mem,url", [
    (None, {}, True),                  # load_state swallowed an error / no row
    ({}, {}, True),                    # key missing ≠ flat
    ({"positions": None}, {}, True),
    ({"positions": {}}, None, True),
    ({"positions": {}}, {}, False),    # no DATABASE_URL
])
def test_best_unknown(db, mem, url):
    assert p1.classify_best(db, mem, url)[0] == p1.UNKNOWN


# ---------------------------------------------------------------- SWING (AROON + SUPERTREND)

def test_swing_flat_needs_both_families():
    db = {"aroon_1h_4h": {"positions": {}}, "supertrend_4h": {"positions": {}}}
    assert p1.classify_swing(db, {})[0] == p1.FLAT
    assert p1.classify_swing({"aroon_1h_4h": {"positions": {}}}, {})[0] == p1.UNKNOWN


def test_swing_nonflat_db_or_memory():
    db = {"aroon_1h_4h": {"positions": {}}, "supertrend_4h": {"positions": {"BTCUSDT": POS}}}
    assert p1.classify_swing(db, {})[0] == p1.NONFLAT
    db2 = {"aroon_1h_4h": {"positions": {}}, "supertrend_4h": {"positions": {}}}
    mem = {"aroon_1h_4h": {"state": {"positions": {"XRPUSDT": POS}}}}
    assert p1.classify_swing(db2, mem)[0] == p1.NONFLAT


def test_swing_malformed_unknown():
    assert p1.classify_swing({"aroon_1h_4h": {}, "supertrend_4h": {"positions": {}}}, {})[0] == p1.UNKNOWN
    assert p1.classify_swing(None, None)[0] == p1.UNKNOWN


def test_best_table_identifier_fixed():
    with pytest.raises(ValueError):
        p1.read_best_db("postgres://x", "bestof_state; DROP TABLE x")


# ---------------------------------------------------------------- supervisor

class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


def make_sup(verdicts, clock=None):
    started = []
    seq = list(verdicts)

    async def forever():
        await asyncio.sleep(3600)

    def start():
        t = asyncio.get_running_loop().create_task(forever())
        started.append(t)
        return t

    async def check(running=False):
        v = seq.pop(0)
        if isinstance(v, Exception):
            raise v
        return v, "test"

    sup = p1.Supervisor("T", start, check, interval=0, clock=clock or Clock())
    return sup, started


def test_startup_flat_never_starts_worker():
    async def go():
        sup, started = make_sup([p1.FLAT])
        assert await sup.step() == p1.FLAT
        assert started == [] and sup.status["archived"] and not sup.worker_running()
    asyncio.run(go())


def test_nonflat_drains_then_stops_when_flat():
    async def go():
        sup, started = make_sup([p1.NONFLAT, p1.NONFLAT, p1.FLAT])
        await sup.step()
        await sup.step()
        assert len(started) == 1 and sup.worker_running() and not sup.status["archived"]
        await sup.step()
        assert started[0].cancelled() and not sup.worker_running() and sup.status["archived"]
    asyncio.run(go())


def test_unknown_and_check_error_keep_running_worker_running():
    async def go():
        sup, started = make_sup([p1.NONFLAT, p1.UNKNOWN, RuntimeError("db down"), ("bogus")])
        await sup.step()
        for _ in range(3):
            await sup.step()
            assert sup.worker_running() and not sup.status["archived"]
        assert len(started) == 1
    asyncio.run(go())


def test_unknown_never_starts_stopped_worker():
    """R2 BLOCKER 2: a writing worker is never started from unverified memory."""
    async def go():
        sup, started = make_sup([p1.UNKNOWN, RuntimeError("db down"), ("bogus"), p1.NONFLAT])
        for _ in range(3):
            await sup.step()
            assert started == [] and not sup.worker_running() and not sup.status["archived"]
            assert sup.status["state"] == "UNKNOWN_HOLD" and not sup.archived_ok()
        await sup.step()
        assert len(started) == 1 and sup.status["state"] == "RUNNING"
    asyncio.run(go())


def test_restart_if_position_reappears():
    async def go():
        sup, started = make_sup([p1.FLAT, p1.NONFLAT])
        await sup.step()
        await sup.step()
        assert len(started) == 1 and sup.worker_running() and not sup.status["archived"]
    asyncio.run(go())


def test_archived_health_requires_fresh_check_and_live_supervisor():
    async def go():
        clock = Clock()
        sup, _ = make_sup([p1.FLAT], clock)
        await sup.step()
        assert not sup.archived_ok()          # supervisor task not alive
        sup.task = asyncio.get_running_loop().create_task(asyncio.sleep(3600))
        assert sup.archived_ok()
        clock.t += p1.FRESH_SECONDS + 1        # stale check -> not healthy
        assert not sup.archived_ok()
        sup.task.cancel()
    asyncio.run(go())


def test_rollback_env_starts_worker_directly(monkeypatch):
    monkeypatch.setenv("P1_SCAN_RETIREMENT", "0")
    calls = []
    assert p1.launch("RB", lambda: calls.append(1) or "task", None) == "task"
    assert calls == [1] and "RB" not in p1.supervisors
    assert p1.enabled({}) and not p1.enabled({"P1_SCAN_RETIREMENT": "off"})


def test_launch_supervises_and_shutdown(monkeypatch):
    monkeypatch.delenv("P1_SCAN_RETIREMENT", raising=False)

    async def go():
        async def check(running=False):
            return p1.FLAT, "flat"
        p1.launch("LX", lambda: pytest.fail("flat must not start"), check, interval=3600)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert p1.archived_ok("LX") and p1.snapshot()["bots"]["LX"]["verdict"] == p1.FLAT
        await p1.shutdown()
        assert not p1.archived_ok("LX")
        p1.supervisors.pop("LX", None)
    asyncio.run(go())


# ---------------------------------------------------------------- wiring (AST / source, no fastapi)

def _src(name):
    return (ROOT / name).read_text()


def test_app_wiring_scope():
    src = _src("app_v8_fly.py")
    ast.parse(src)
    assert 'p1_scan_retirement.launch("WHALE"' in src
    assert 'p1_scan_retirement.launch("BEST"' in src
    assert 'p1_scan_retirement.launch("SWING"' in src
    assert "swing_paper.install(app, bestof.core, autostart=False)" in src
    # direct unconditional starts removed; shared core init preserved
    assert src.count("create_task(whale.bot_loop())") == 1
    assert src.count("create_task(bestof.core.trading_loop())") == 1
    for keep in ("bestof.core.http_client = ", "bestof.core.init_db()", "bestof.core.load_state()",
                 "whale.init_persistence()", "lh_whale.install(app, bestof.core", "liquidity_monitor.install(app, bestof.core)",
                 "research_market_evidence.install(app, base)"):
        assert keep in src
    # pause guards untouched
    assert 'PAUSED_BOTS = frozenset({"FLY", "FAST", "LEADLAG", "TV", "WHALE", "BEST"})' in src
    # other workers not routed through the supervisor
    for other in ("leadlag.bot_loop()", "fast.bot_loop()", "tv.bot_loop()"):
        assert other in src


def test_swing_shared_connect_and_pause_kept():
    src = _src("swing_paper.py")
    assert "def connect(url):" in src and "def start_worker(core):" in src
    assert "PAUSED_FAMILIES = frozenset({'supertrend_4h', 'aroon_1h_4h'})" in src
    assert "if autostart: start_worker(core)" in src


def test_module_has_no_writes():
    src = _src("p1_scan_retirement.py").upper()
    for verb in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ", "CREATE ", "TRUNCATE "):
        assert verb not in src
    assert "DEFAULT_TRANSACTION_READ_ONLY=ON" in src


# ================================================================ R2 (Dot #145 8306490781)
import copy
import hashlib
import json
import types


def _digest(v):
    return hashlib.md5(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()


class FakeDB:
    """Read-only fake of one account; counts reads; can fail on demand."""

    def __init__(self, data, trade_count=None):
        self.data, self.trade_count = data, trade_count
        self.fail_full = 0
        self.full_reads = self.digest_reads = self.pos_reads = 0

    def reads(self, kind):
        def digest():
            self.digest_reads += 1
            return None if self.data is None else _digest([self.data, self.trade_count])

        def full():
            self.full_reads += 1
            if self.fail_full:
                self.fail_full -= 1
                raise RuntimeError("transient read failure")
            if self.data is None:
                return None, None
            payload = copy.deepcopy(self.data)
            if kind == "best":
                payload = dict(state=payload, trade_count=self.trade_count)
            return payload, _digest([self.data, self.trade_count])

        def positions():
            self.pos_reads += 1
            if kind == "whale":
                return {k: copy.deepcopy(self.data.get(k)) for k in ("open_positions", "open_position")}
            if kind == "best":
                return {"positions": copy.deepcopy(self.data.get("positions"))}
            return {f: {"positions": copy.deepcopy(st.get("positions"))} for f, st in self.data.items()}
        return p1.Reads(lambda: "postgres://fake", digest, full, positions)


XRP_LONG = dict(id=4242, symbol="XRPUSDT", side="LONG", entry=2.0, stop=1.9, tp=2.3, qty=100.0)


def whale_module(**kw):
    state = dict(balance=10000.0, equity=10000.0, open_positions=[], open_position=None, trades=[],
                 seen_signal_ids=[], persistence="memory", persistence_error="init failed", status="starting")
    state.update(kw)
    return types.SimpleNamespace(DATABASE_URL="postgres://fake", state=state)


def whale_persisted(**kw):
    d = dict(balance=1000.0, equity=1000.0, open_positions=[XRP_LONG], open_position=XRP_LONG,
             trades=[dict(signal_id=1, net_pnl=-3.0), dict(signal_id=2, net_pnl=5.0)], seen_signal_ids=[1, 2])
    d.update(kw)
    return d


def _payload(state):
    """Same fields as app_blue_whale_mirror._persistent_payload (what save_state would UPSERT)."""
    return {k: state[k] for k in ("balance", "equity", "open_positions", "open_position")} | {
        "trades": state["trades"][-100:]}


def test_r2_blocker_db_only_position_rehydrated_before_worker_start():
    """Dot replay: DB balance 1000 + open XRP LONG, memory default 10000/flat after failed init.
    R1 started the worker and save_state overwrote DB with the empty default. R2 must rehydrate first."""
    async def go():
        whale = whale_module()
        db = FakeDB(whale_persisted())
        started = []

        def start():
            # the worker's first save would persist exactly memory; capture it at start time
            started.append(_payload(whale.state))
            return asyncio.get_running_loop().create_task(asyncio.sleep(3600))

        sup = p1.Supervisor("WHALE", start, p1.whale_check(whale, db.reads("whale")), interval=0)
        assert await sup.step() == p1.NONFLAT
        assert len(started) == 1
        saved = started[0]
        assert saved["balance"] == 1000.0 and saved["open_positions"] == [XRP_LONG]
        assert saved["open_position"] == XRP_LONG and [t["signal_id"] for t in saved["trades"]] == [1, 2]
        assert whale.state["persistence"] == "postgres" and whale.state["persistence_error"] is None
        sup.worker.cancel()
    asyncio.run(go())


def test_r2_failed_read_is_unknown_then_successful_reread_starts():
    async def go():
        whale = whale_module()
        db = FakeDB(whale_persisted())
        db.fail_full = 1
        started = []
        sup = p1.Supervisor("WHALE", lambda: started.append(1) or asyncio.get_running_loop().create_task(
            asyncio.sleep(3600)), p1.whale_check(whale, db.reads("whale")), interval=0)
        assert await sup.step() == p1.UNKNOWN
        assert started == [] and whale.state["balance"] == 10000.0 and sup.status["state"] == "UNKNOWN_HOLD"
        assert await sup.step() == p1.NONFLAT
        assert started == [1] and whale.state["open_positions"] == [XRP_LONG]
        sup.worker.cancel()
    asyncio.run(go())


def test_r2_missing_row_is_unknown_never_started():
    async def go():
        whale = whale_module()
        sup = p1.Supervisor("WHALE", lambda: pytest.fail("no writer without persisted state"),
                            p1.whale_check(whale, FakeDB(None).reads("whale")), interval=0)
        assert await sup.step() == p1.UNKNOWN and not sup.worker_running()
    asyncio.run(go())


def test_r2_db_changes_after_archive_rehydrates_then_restarts():
    async def go():
        whale = whale_module()
        db = FakeDB(whale_persisted(open_positions=[], open_position=None))
        started = []
        sup = p1.Supervisor("WHALE", lambda: started.append(_payload(whale.state)) or asyncio.get_running_loop(
        ).create_task(asyncio.sleep(3600)), p1.whale_check(whale, db.reads("whale")), interval=0)
        assert await sup.step() == p1.FLAT and started == []
        assert whale.state["balance"] == 1000.0 and len(whale.state["trades"]) == 2   # cold archive keeps ledger
        full_reads = db.full_reads
        assert await sup.step() == p1.FLAT and db.full_reads == full_reads          # digest only
        db.data = whale_persisted()                                                  # DB changed after archive
        assert await sup.step() == p1.NONFLAT
        assert started and started[0]["open_positions"] == [XRP_LONG] and started[0]["balance"] == 1000.0
        sup.worker.cancel()
    asyncio.run(go())


def test_r2_running_worker_uses_projection_not_full_state():
    async def go():
        whale = whale_module(persistence="postgres", persistence_error=None)
        db = FakeDB(whale_persisted())
        check = p1.whale_check(whale, db.reads("whale"))
        whale.state.update(balance=1000.0, open_positions=[XRP_LONG])
        assert (await check(True))[0] == p1.NONFLAT
        assert db.pos_reads == 1 and db.full_reads == 0 and db.digest_reads == 0
        assert whale.state["balance"] == 1000.0      # running worker's memory untouched
    asyncio.run(go())


def test_r2_whale_archive_marked_not_running():
    async def go():
        whale = whale_module(status="running")
        db = FakeDB(whale_persisted(open_positions=[], open_position=None))
        sup = p1.Supervisor("WHALE", lambda: pytest.fail("flat"), p1.whale_check(whale, db.reads("whale")),
                            interval=0, on_archive=p1.whale_mark_archived(whale))
        await sup.step()
        assert whale.state["status"] == "archived" and sup.status["state"] == "ARCHIVED"
    asyncio.run(go())


# ---------------------------------------------------------------- SWING cold start (MAJOR 1)

def swing_persisted():
    aroon = dict(balance=9899.246096037663, positions={}, count=2, wins=1,
                 trades=[dict(id="a1", pnl=12.0), dict(id="a2", pnl=-112.75)], max_drawdown_pct=1.2,
                 last_cycle_at="2026-11-06T00:00:00+00:00", activated_at=None)
    sup = dict(balance=10161.712471334497, positions={}, count=9, wins=5,
               trades=[dict(id=f"s{i}", pnl=1.0) for i in range(9)], max_drawdown_pct=2.0,
               last_cycle_at="2026-11-06T00:00:00+00:00", activated_at=None)
    return {"aroon_1h_4h": aroon, "supertrend_4h": sup}


def test_r2_swing_cold_archive_keeps_exact_ledger(monkeypatch):
    import swing_paper
    monkeypatch.setattr(swing_paper, "runtime", {})
    core = types.SimpleNamespace(DATABASE_URL="postgres://fake")
    db = FakeDB(swing_persisted())

    async def go():
        sup = p1.Supervisor("SWING", lambda: pytest.fail("flat"), p1.swing_check(core, swing_paper,
                            db.reads("swing")), interval=0)
        sup.task = asyncio.get_running_loop().create_task(asyncio.sleep(3600))
        monkeypatch.setitem(p1.supervisors, "SWING", sup)
        assert await sup.step() == p1.FLAT
        snap = {a["id"]: a for a in swing_paper.snapshot()["accounts"]}
        assert snap["aroon_1h_4h"]["balance"] == 9899.246096037663 and snap["aroon_1h_4h"]["trades_count"] == 2
        assert snap["supertrend_4h"]["balance"] == 10161.712471334497 and snap["supertrend_4h"]["trades_count"] == 9
        assert len(snap["supertrend_4h"]["trades"]) == 9
        assert all(a["archived"] for a in snap.values())
        sup.task.cancel()
    asyncio.run(go())


def test_r2_swing_missing_family_unknown():
    import swing_paper
    core = types.SimpleNamespace(DATABASE_URL="postgres://fake")
    data = swing_persisted()
    data.pop("supertrend_4h")
    runtime_before = dict(swing_paper.runtime)

    async def go():
        check = p1.swing_check(core, swing_paper, FakeDB(data).reads("swing"))
        assert (await check(False))[0] == p1.UNKNOWN
    try:
        asyncio.run(go())
    finally:
        swing_paper.runtime.clear()
        swing_paper.runtime.update(runtime_before)


# ---------------------------------------------------------------- BEST swallowed history failure (MAJOR 1)

def test_r2_best_swallowed_history_failure_is_unknown_then_retried():
    persisted = dict(paper_balance=9700.0, positions={}, last_entry_candle={}, cooldown_until={})
    history = [dict(pnl=1.0)] * 9
    calls = []
    core = types.SimpleNamespace(DATABASE_URL="postgres://fake", PAPER_BALANCE=10000.0, STARTING_BALANCE=10000.0,
                                 positions={}, trade_history=[])

    def load_state():          # like app_bestof_core.load_state: state OK, history SELECT fails, error swallowed
        calls.append(1)
        core.PAPER_BALANCE = persisted["paper_balance"]
        core.positions = dict(persisted["positions"])
        if len(calls) >= 2:
            core.trade_history = list(history)
    core.load_state = load_state
    db = FakeDB(persisted, trade_count=9)

    async def go():
        check = p1.best_check(core, db.reads("best"))
        assert (await check(False))[0] == p1.UNKNOWN          # cold defaults never become FLAT
        assert (await check(False))[0] == p1.FLAT             # transient failure -> retry succeeded
        assert core.trade_history == history and core.PAPER_BALANCE == 9700.0
    asyncio.run(go())


def test_r2_best_db_position_rehydrated_before_start():
    persisted = dict(paper_balance=9700.0, positions={"ETHUSDT": dict(XRP_LONG, symbol="ETHUSDT")})
    core = types.SimpleNamespace(DATABASE_URL="postgres://fake", PAPER_BALANCE=10000.0, STARTING_BALANCE=10000.0,
                                 positions={}, trade_history=[])

    def load_state():
        core.PAPER_BALANCE = persisted["paper_balance"]
        core.positions = copy.deepcopy(persisted["positions"])
        core.trade_history = [dict(pnl=1.0)]
    core.load_state = load_state

    async def go():
        started = []
        sup = p1.Supervisor("BEST", lambda: started.append(copy.deepcopy(core.positions)) or
                            asyncio.get_running_loop().create_task(asyncio.sleep(3600)),
                            p1.best_check(core, FakeDB(persisted, trade_count=1).reads("best")), interval=0)
        assert await sup.step() == p1.NONFLAT
        assert started == [persisted["positions"]]
        sup.worker.cancel()
    asyncio.run(go())


# ---------------------------------------------------------------- shutdown / cancellation (MAJOR 3)

def _slow_cleanup_worker(barrier, cleaned):
    async def worker():
        try:
            await asyncio.sleep(3600)
        finally:
            await barrier.wait()           # async client cleanup
            cleaned.append(1)
    return worker


def test_r2_shutdown_during_worker_cleanup_terminates():
    async def go():
        barrier, cleaned = asyncio.Event(), []
        verdicts = [p1.NONFLAT, p1.FLAT]

        async def check(running=False):
            return verdicts.pop(0), "t"
        start = lambda: asyncio.get_running_loop().create_task(_slow_cleanup_worker(barrier, cleaned)())
        sup = p1.Supervisor("T", start, check, interval=0, stop_timeout=5)
        await sup.step()                   # worker running
        await asyncio.sleep(0)
        sup.task = asyncio.get_running_loop().create_task(sup.step())   # FLAT -> waiting on cleanup
        await asyncio.sleep(0.01)
        stopper = asyncio.get_running_loop().create_task(sup.stop())
        await asyncio.sleep(0.05)
        barrier.set()
        await asyncio.wait_for(stopper, 1.0)
        assert sup.task.done() and sup.task.cancelled()   # own cancellation propagated, not swallowed
        assert sup.worker.done() and cleaned == [1]
    asyncio.run(go())


def test_r2_own_cancellation_propagates_from_stop_wait():
    async def go():
        barrier, cleaned = asyncio.Event(), []
        verdicts = [p1.NONFLAT, p1.FLAT]

        async def check(running=False):
            return verdicts.pop(0), "t"
        start = lambda: asyncio.get_running_loop().create_task(_slow_cleanup_worker(barrier, cleaned)())
        sup = p1.Supervisor("T", start, check, interval=0, stop_timeout=5)
        await sup.step()
        await asyncio.sleep(0)
        t = asyncio.get_running_loop().create_task(sup.step())
        await asyncio.sleep(0.01)
        t.cancel()                         # single cancel must end the supervisor step
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(t, 0.5)
        barrier.set()
        await asyncio.sleep(0)
    asyncio.run(go())


def test_r2_stop_timeout_reports_stopping_not_archived():
    async def go():
        barrier, cleaned = asyncio.Event(), []
        verdicts = [p1.NONFLAT, p1.FLAT]

        async def check(running=False):
            return verdicts.pop(0), "t"
        start = lambda: asyncio.get_running_loop().create_task(_slow_cleanup_worker(barrier, cleaned)())
        sup = p1.Supervisor("T", start, check, interval=0, stop_timeout=0.05)
        await sup.step()
        await asyncio.sleep(0)
        assert await sup.step() == p1.FLAT
        assert sup.status["state"] == "STOPPING" and not sup.status["archived"] and sup.worker_running()
        barrier.set()
        await asyncio.sleep(0.01)
    asyncio.run(go())


def test_r2_all_sql_is_select_only():
    for name in ("WHALE_DIGEST", "WHALE_FULL", "WHALE_POS", "BEST_DIGEST", "BEST_FULL", "BEST_POS",
                 "SWING_DIGEST", "SWING_FULL", "SWING_POS"):
        assert getattr(p1, name).lstrip().upper().startswith("SELECT ")


def test_r2_swing_dashboard_shows_archive():
    src = _src("swing_dashboard.py")
    assert "a.archived?'📦 Archivováno" in src


def test_r2_real_whale_persistent_payload_after_rehydrate(monkeypatch):
    """Exact Dot replay against the real module's _persistent_payload (skipped without app deps)."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    pytest.importorskip("psycopg")
    import app_blue_whale_mirror as whale
    fresh = copy.deepcopy(whale.state)
    fresh.update(balance=10000.0, equity=10000.0, open_positions=[], open_position=None, trades=[],
                 persistence="memory", persistence_error="init failed")
    monkeypatch.setattr(whale, "state", fresh)
    monkeypatch.setattr(whale, "DATABASE_URL", "postgres://fake")
    db = FakeDB(whale_persisted())

    async def go():
        payloads = []
        sup = p1.Supervisor("WHALE", lambda: payloads.append(whale._persistent_payload()) or
                            asyncio.get_running_loop().create_task(asyncio.sleep(3600)),
                            p1.whale_check(whale, db.reads("whale")), interval=0)
        assert await sup.step() == p1.NONFLAT
        saved = payloads[0]
        assert saved["balance"] == 1000.0 and saved["open_positions"] == [XRP_LONG]
        assert [t["signal_id"] for t in saved["trades"]] == [1, 2]
        sup.worker.cancel()
    asyncio.run(go())
