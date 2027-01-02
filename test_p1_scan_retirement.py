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

    async def check():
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


def test_unknown_and_check_error_keep_worker_running():
    async def go():
        sup, started = make_sup([p1.UNKNOWN, RuntimeError("db down"), ("bogus")])
        for _ in range(3):
            await sup.step()
            assert sup.worker_running() and not sup.status["archived"]
        assert len(started) == 1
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
        async def check():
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
