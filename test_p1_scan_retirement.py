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
    ({"open_positions": [POS], "open_position": POS}, whale_mem()),
    ({"open_positions": []}, whale_mem(open_positions=[POS], open_position=POS)),
    ({"open_positions": [POS], "open_position": POS}, whale_mem(open_positions=[POS], open_position=POS)),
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
    # R3 B(ii): inconsistent legacy open_position is malformed, never a count / FLAT / start
    ({"open_positions": [], "open_position": POS}, whale_mem()),
    # R3: an open position with the other side missing is UNKNOWN (not a start authorisation)
    (None, whale_mem(open_positions=[POS], open_position=POS)),
    (None, whale_mem(open_positions=[POS])),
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
        return v, "test", v == p1.NONFLAT and not running   # stopped-path NONFLAT authorises start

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
            return p1.FLAT, "flat", False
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
import threading
import types


def _digest(v):
    return hashlib.md5(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()


class FakeDB:
    """Read-only fake of one account; counts reads; can fail on demand."""

    def __init__(self, data, trade_count=None, history=None):
        self.data, self.trade_count = data, trade_count
        self.history = history if history is not None else []
        self.fail_full = 0
        self.full_reads = self.digest_reads = self.pos_reads = 0

    def reads(self, kind):
        def digest():
            self.digest_reads += 1
            return None if self.data is None else _digest([self.data, self.history])

        def full():
            self.full_reads += 1
            if self.fail_full:
                self.fail_full -= 1
                raise RuntimeError("transient read failure")
            if self.data is None:
                return None, None
            payload = copy.deepcopy(self.data)
            if kind == "best":
                payload = dict(state=payload, history=copy.deepcopy(self.history))
            return payload, _digest([self.data, self.history])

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
    """Complete persisted payload (all 12 keys of app_blue_whale_mirror._persistent_payload)."""
    d = dict(balance=1000.0, equity=1000.0, open_positions=[XRP_LONG], open_position=XRP_LONG,
             trades=[dict(signal_id=1, net_pnl=-3.0), dict(signal_id=2, net_pnl=5.0)], seen_signal_ids=[1, 2],
             last_scan="2026-11-06T00:00:00+00:00", last_signal=None, trendline_seen_keys=["k1"],
             trendline_last_candle=None, signal_journal=[{"x": 0}], candidate_journal=[{"x": 1}])
    d.update(kw)
    return d


def _payload(state):
    """Same fields as app_blue_whale_mirror._persistent_payload (what save_state would UPSERT)."""
    return {"balance": state["balance"], "equity": state["equity"], "open_positions": state["open_positions"],
            "open_position": state["open_position"], "trades": state["trades"][-100:],
            "seen_signal_ids": state["seen_signal_ids"][-200:], "last_scan": state.get("last_scan"),
            "last_signal": state.get("last_signal"), "trendline_seen_keys": state.get("trendline_seen_keys", []),
            "trendline_last_candle": state.get("trendline_last_candle"),
            "signal_journal": state.get("signal_journal", [])[-500:],
            "candidate_journal": state.get("candidate_journal", [])[-1000:]}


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
        whale.state.update(balance=1000.0, open_positions=[XRP_LONG], open_position=XRP_LONG)
        assert (await check(True))[0] == p1.NONFLAT
        assert db.pos_reads == 1 and db.full_reads == 0 and db.digest_reads == 0
        assert whale.state["balance"] == 1000.0      # running worker's memory untouched
    asyncio.run(go())


def test_r3_minor_status_overlay_is_live_not_stale(monkeypatch):
    """R3 MINOR: archived shown only while archived_ok(); after UNKNOWN_HOLD it is no longer archived."""
    async def go():
        whale = whale_module(status="running")
        db = FakeDB(whale_persisted(open_positions=[], open_position=None))
        sup = p1.Supervisor("WHALE", lambda: pytest.fail("flat"), p1.whale_check(whale, db.reads("whale")),
                            interval=0)
        sup.task = asyncio.get_running_loop().create_task(asyncio.sleep(3600))
        monkeypatch.setitem(p1.supervisors, "WHALE", sup)
        await sup.step()
        view = p1.status_overlay("WHALE", dict(whale.state))
        assert view["status"] == "archived" and view["archived"] and sup.status["state"] == "ARCHIVED"
        assert whale.state["status"] == "running"            # raw state not mutated by a callback
        db.data = None                                       # next check UNKNOWN
        await sup.step()
        view = p1.status_overlay("WHALE", dict(whale.state))
        assert view["status"] == "p1_unknown_hold" and not view["archived"]
        sup.task.cancel()
    asyncio.run(go())


# ---------------------------------------------------------------- SWING cold start (MAJOR 1)

def swing_persisted():
    aroon = dict(balance=9899.246096037663, positions={}, count=2, wins=1,
                 trades=[dict(id="a1", pnl=12.0), dict(id="a2", pnl=-112.75)], max_drawdown_pct=1.2,
                 last_cycle_at="2026-11-06T00:00:00+00:00", activated_at=None, seen={}, cooldown={},
                 peak=10012.0, equity=9899.246096037663)
    sup = dict(balance=10161.712471334497, positions={}, count=9, wins=5,
               trades=[dict(id=f"s{i}", pnl=1.0) for i in range(9)], max_drawdown_pct=2.0,
               last_cycle_at="2026-11-06T00:00:00+00:00", activated_at=None, seen={}, cooldown={},
               peak=10200.0, equity=10161.712471334497)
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


# ---------------------------------------------------------------- BEST (R2 MAJOR 1 + R3 B/C)

def best_row(i, pnl=1.0):
    return {k: None for k in p1.BEST_HISTORY_KEYS} | dict(symbol="XRPUSDT", side="LONG", pnl=pnl, qty=float(i))


def best_state(**kw):
    d = dict(paper_balance=9700.0, positions={}, last_entry_candle={}, cooldown_until={})
    d.update(kw)
    return d


def best_core(**kw):
    core = types.SimpleNamespace(DATABASE_URL="postgres://fake", PAPER_BALANCE=10000.0, STARTING_BALANCE=10000.0,
                                 positions={}, trade_history=[], last_entry_candle={}, cooldown_until={},
                                 load_state=lambda: pytest.fail("R3: swallowing loader not used"))
    for k, v in kw.items():
        setattr(core, k, v)
    return core


def test_r2_best_cold_defaults_rehydrated_from_snapshot_then_flat():
    history = [best_row(i) for i in range(9)]
    core = best_core()
    db = FakeDB(best_state(), history=history)

    async def go():
        check = p1.best_check(core, db.reads("best"))
        assert (await check(False))[0] == p1.FLAT
        assert core.trade_history == history and core.PAPER_BALANCE == 9700.0
    asyncio.run(go())


def test_r2_best_failed_history_read_is_unknown_then_retried():
    core = best_core()
    db = FakeDB(best_state(), history=[best_row(1)])
    db.fail_full = 1

    async def go():
        check = p1.best_check(core, db.reads("best"))
        assert (await check(False))[0] == p1.UNKNOWN and core.PAPER_BALANCE == 10000.0   # nothing published
        assert (await check(False))[0] == p1.FLAT and core.PAPER_BALANCE == 9700.0
    asyncio.run(go())


def test_r2_best_db_position_rehydrated_before_start():
    persisted = best_state(positions={"ETHUSDT": dict(XRP_LONG, symbol="ETHUSDT")})
    core = best_core()

    async def go():
        started = []
        sup = p1.Supervisor("BEST", lambda: started.append((copy.deepcopy(core.positions), core.PAPER_BALANCE)) or
                            asyncio.get_running_loop().create_task(asyncio.sleep(3600)),
                            p1.best_check(core, FakeDB(persisted, history=[best_row(1)]).reads("best")), interval=0)
        assert await sup.step() == p1.NONFLAT
        assert started == [(persisted["positions"], 9700.0)]
        sup.worker.cancel()
    asyncio.run(go())


# ---------------------------------------------------------------- R3 BLOCKER B: malformed = fail-closed

@pytest.mark.parametrize("saved", [
    {"open_positions": []},                                                     # Dot B(i) flat, rest missing
    {"open_positions": [XRP_LONG], "open_position": XRP_LONG},                  # Dot B(i) nonflat, no balance/trades
    whale_persisted(open_positions=[], open_position=XRP_LONG, balance=1000.0, trades=[]),   # Dot B(ii)
    whale_persisted(balance=float("nan")),
    whale_persisted(balance=True),
    whale_persisted(trades={"x": 1}),
    whale_persisted(open_positions=[{"symbol": "XRPUSDT"}], open_position={"symbol": "XRPUSDT"}),
])
def test_r3_blocker_b_whale_malformed_never_published_never_started(saved):
    async def go():
        whale = whale_module()
        before = copy.deepcopy(whale.state)
        sup = p1.Supervisor("WHALE", lambda: pytest.fail("no writer from malformed state"),
                            p1.whale_check(whale, FakeDB(saved).reads("whale")), interval=0)
        sup.task = asyncio.get_running_loop().create_task(asyncio.sleep(3600))
        for _ in range(2):
            assert await sup.step() == p1.UNKNOWN
        assert whale.state == before                      # nothing published (persistence stays "memory")
        assert sup.status["state"] == "UNKNOWN_HOLD" and not sup.archived_ok()
        sup.task.cancel()
    asyncio.run(go())


@pytest.mark.parametrize("state", [
    {"positions": {}},                                          # Dot: missing paper_balance (no STARTING_BALANCE)
    best_state(paper_balance=None),
    best_state(paper_balance=float("inf")),
    best_state(positions=[]),
    {"positions": {"ETHUSDT": dict(XRP_LONG)}},                  # nonflat without balance -> no writer
])
def test_r3_blocker_b_best_malformed_unknown(state):
    async def go():
        core = best_core()
        sup = p1.Supervisor("BEST", lambda: pytest.fail("no writer"),
                            p1.best_check(core, FakeDB(state, history=[]).reads("best")), interval=0)
        assert await sup.step() == p1.UNKNOWN
        assert core.PAPER_BALANCE == 10000.0 and core.positions == {}
    asyncio.run(go())


def test_r3_blocker_b_swing_partial_accounts_never_archived(monkeypatch):
    """Dot B(iii): both SWING rows only {positions:{}} + cold runtime -> R2 gave FLAT/archived and the
    real swing_paper.snapshot raised KeyError('balance'). R3: UNKNOWN, runtime untouched, snapshot works."""
    import swing_paper
    monkeypatch.setattr(swing_paper, "runtime", {})
    core = types.SimpleNamespace(DATABASE_URL="postgres://fake")
    db = FakeDB({"aroon_1h_4h": {"positions": {}}, "supertrend_4h": {"positions": {}}})

    async def go():
        sup = p1.Supervisor("SWING", lambda: pytest.fail("no writer"),
                            p1.swing_check(core, swing_paper, db.reads("swing")), interval=0)
        sup.task = asyncio.get_running_loop().create_task(asyncio.sleep(3600))
        monkeypatch.setitem(p1.supervisors, "SWING", sup)
        assert await sup.step() == p1.UNKNOWN
        assert swing_paper.runtime == {} and not sup.archived_ok()
        snap = swing_paper.snapshot()                    # real endpoint code path, no KeyError
        assert all(not a["archived"] for a in snap["accounts"])
        sup.task.cancel()
    asyncio.run(go())


def test_r3_blocker_b_valid_db_only_position_preserved():
    """Fail-closed must not lose a valid DB-only position: it is rehydrated and the worker drains it."""
    async def go():
        whale = whale_module()
        started = []
        sup = p1.Supervisor("WHALE", lambda: started.append(_payload(whale.state)) or
                            asyncio.get_running_loop().create_task(asyncio.sleep(3600)),
                            p1.whale_check(whale, FakeDB(whale_persisted()).reads("whale")), interval=0)
        assert await sup.step() == p1.NONFLAT
        assert started == [whale_persisted()]            # exactly the persisted payload, all 12 keys
        sup.worker.cancel()
    asyncio.run(go())


# ---------------------------------------------------------------- R3 BLOCKER A: worker ends during check

def test_r3_blocker_a_worker_dies_during_projection_no_stale_writer():
    """Dot exact replay: supervisor sees running=True, the projection SELECT is blocked on a barrier, the
    original worker ends before it returns; DB XRP LONG/1000, memory flat/10000 (failed save). R2 started a
    new writer with positions=[]/10000. R3: verdict discarded, stopped full check rehydrates first."""
    async def go():
        whale = whale_module()
        db = FakeDB(whale_persisted())
        reads = db.reads("whale")
        release = threading.Event()
        inner_positions = reads.positions

        def blocked_positions():
            release.wait(5)
            return inner_positions()
        reads.positions = blocked_positions
        worker_done = asyncio.Event()

        async def original_worker():
            await worker_done.wait()

        started = []
        sup = p1.Supervisor("WHALE", lambda: started.append(_payload(whale.state)) or
                            asyncio.get_running_loop().create_task(asyncio.sleep(3600)),
                            p1.whale_check(whale, reads), interval=0)
        sup.worker = asyncio.get_running_loop().create_task(original_worker())
        step = asyncio.get_running_loop().create_task(sup.step())
        await asyncio.sleep(0.05)                       # projection SELECT in flight
        worker_done.set()                               # original worker ends
        await asyncio.sleep(0.01)
        release.set()
        assert await asyncio.wait_for(step, 2) == p1.NONFLAT
        assert len(started) == 1
        assert started[0]["balance"] == 1000.0 and started[0]["open_positions"] == [XRP_LONG]
        assert db.full_reads == 1                       # fresh stopped full check before start
        sup.worker.cancel()
    asyncio.run(go())


def test_r3_blocker_a_running_projection_nonflat_never_starts():
    """Even a (buggy) start_ok from the running path never starts a writer; after the worker ended
    during the check only the stopped full check decides (here: unavailable -> UNKNOWN_HOLD)."""
    async def go():
        calls = []

        async def check(running=False):
            calls.append(running)
            if running:
                await asyncio.sleep(0.05)               # projection in flight; worker ends meanwhile
                return p1.NONFLAT, "projection", True
            return p1.UNKNOWN, "full read unavailable", False
        sup = p1.Supervisor("T", lambda: pytest.fail("no start from running-path verdict"), check, interval=0)
        sup.worker = asyncio.get_running_loop().create_task(asyncio.sleep(0.01))
        assert await sup.step() == p1.UNKNOWN
        assert calls == [True, False] and sup.status["state"] == "UNKNOWN_HOLD"
    asyncio.run(go())


def test_r3_blocker_a_legacy_two_tuple_check_is_fail_closed():
    async def go():
        async def check(running=False):
            return p1.NONFLAT, "old protocol"
        sup = p1.Supervisor("T", lambda: pytest.fail("no start"), check, interval=0)
        assert await sup.step() == p1.UNKNOWN and sup.status["state"] == "UNKNOWN_HOLD"
    asyncio.run(go())


# ---------------------------------------------------------------- R3 MAJOR C: full history identity

def test_r3_major_c_whale_journal_only_change_rehydrates():
    """Dot replay: memory candidate_journal [{x:1}], DB only journal [{x:2}], same balance/pos/trades.
    R2 matched (FLAT, cache) with stale memory. R3: every persisted key compared -> rehydrated."""
    async def go():
        flat = whale_persisted(open_positions=[], open_position=None, candidate_journal=[{"x": 2}])
        whale = whale_module(**{k: copy.deepcopy(v) for k, v in flat.items()})
        whale.state.update(persistence="postgres", persistence_error=None, candidate_journal=[{"x": 1}])
        check = p1.whale_check(whale, FakeDB(flat).reads("whale"))
        assert (await check(False))[0] == p1.FLAT
        assert whale.state["candidate_journal"] == [{"x": 2}]
    asyncio.run(go())


def test_r3_major_c_changed_memory_same_digest_is_rechecked():
    async def go():
        flat = whale_persisted(open_positions=[], open_position=None)
        whale = whale_module()
        db = FakeDB(flat)
        check = p1.whale_check(whale, db.reads("whale"))
        assert (await check(False))[0] == p1.FLAT and db.full_reads == 1
        assert (await check(False))[0] == p1.FLAT and db.full_reads == 1        # digest + memory equal: cheap
        whale.state["open_positions"] = [XRP_LONG]                             # memory mutated, DB digest same
        whale.state["open_position"] = XRP_LONG
        v = await check(False)
        assert db.full_reads == 2 and v[0] == p1.FLAT                          # re-read, rehydrated from DB
        assert whale.state["open_positions"] == []
    asyncio.run(go())


def test_r3_major_c_best_equal_count_wrong_history_rehydrated():
    """Same count and same max id, different P/L content: R2 count-only passed; R3 compares content."""
    db_hist = [best_row(i, pnl=1.0) for i in range(3)]
    core = best_core(PAPER_BALANCE=9700.0, trade_history=[best_row(i, pnl=-1.0) for i in range(3)])

    async def go():
        check = p1.best_check(core, FakeDB(best_state(), history=db_hist).reads("best"))
        assert (await check(False))[0] == p1.FLAT
        assert core.trade_history == db_hist
    asyncio.run(go())


def test_r3_best_sql_uses_content_digest_not_count():
    assert "string_agg(t::text" in p1.BEST_DIGEST and "count(*)" not in p1.BEST_DIGEST
    assert "max(id)" not in p1.BEST_DIGEST and "ORDER BY id DESC LIMIT 500" in p1.BEST_HISTORY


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
            v = verdicts.pop(0)
            return v, "t", v == p1.NONFLAT and not running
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
            v = verdicts.pop(0)
            return v, "t", v == p1.NONFLAT and not running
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
            v = verdicts.pop(0)
            return v, "t", v == p1.NONFLAT and not running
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


def test_r3_real_whale_module_malformed_state_fail_closed(monkeypatch):
    """Dot B(i) against the real module: DB {"open_positions":[]} only -> UNKNOWN, no publication,
    real _persistent_payload unchanged (skipped without app deps)."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    pytest.importorskip("psycopg")
    import app_blue_whale_mirror as whale
    fresh = copy.deepcopy(whale.state)
    fresh.update(persistence="memory", persistence_error="init failed")
    monkeypatch.setattr(whale, "state", fresh)
    monkeypatch.setattr(whale, "DATABASE_URL", "postgres://fake")
    before = whale._persistent_payload()

    async def go():
        sup = p1.Supervisor("WHALE", lambda: pytest.fail("no writer"),
                            p1.whale_check(whale, FakeDB({"open_positions": []}).reads("whale")), interval=0)
        assert await sup.step() == p1.UNKNOWN
        assert whale._persistent_payload() == before and whale.state["persistence"] == "memory"
    asyncio.run(go())


def test_r3_payload_mirror_matches_real_module(monkeypatch):
    """p1.whale_payload must equal the real app_blue_whale_mirror._persistent_payload."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    pytest.importorskip("psycopg")
    import app_blue_whale_mirror as whale
    fresh = copy.deepcopy(whale.state)
    fresh.update(whale_persisted(trades=[dict(signal_id=i) for i in range(150)],
                                 candidate_journal=[{"x": i} for i in range(1200)]))
    monkeypatch.setattr(whale, "state", fresh)
    assert p1.whale_payload(whale.state) == whale._persistent_payload()
