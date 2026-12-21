"""STOP + ARCHIVE Hunter V2 (owner approval 2026-12-10, issue #100) — PAPER only.

Checks: no new entries while archived, an open position is still managed to stop/target, history is
kept (no reset/delete), the snapshot stays healthy (planned deactivation is not an alarm), and the
other PAPER workers are not touched by the flag.
"""
import ast
import pytest
import copy
import sys
import types
from pathlib import Path

try:  # httpx is only needed by the async worker, not by advance()/snapshot()
    import httpx  # noqa: F401
    import liquidity_local as ll
except ModuleNotFoundError:  # offline test env without httpx: stub it just for this import
    sys.modules["httpx"] = types.ModuleType("httpx")
    try:
        import liquidity_local as ll
    finally:
        del sys.modules["httpx"]  # do not leak the stub into other test modules

NOW = 1_765_400_000_000
QUOTE = dict(price=2.0, time=NOW)
LONG = dict(candle=NOW - 1000, signal="LONG", stop=1.98, reason="test", data_status="available")


def state():
    s = ll.initial()
    s["activated_at"] = NOW - 10 * 60000
    return s


@pytest.mark.owner_pause
def test_archived_by_default():
    assert ll.ENTRIES_ARCHIVED is True


def test_no_new_entry_when_archived(monkeypatch):
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    out = ll.advance(state(), QUOTE, LONG, NOW)
    assert out["position"] is None and out["count"] == 0
    assert out["last_cycle_at"] == ll.iso(NOW)  # heartbeat continues


def test_same_signal_opens_when_not_archived(monkeypatch):
    # control: the test signal is a valid entry, so the archive test above is not vacuous
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", False)
    out = ll.advance(state(), QUOTE, LONG, NOW)
    assert out["position"] is not None and out["position"]["side"] == "LONG"


def test_open_position_still_managed_when_archived(monkeypatch):
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", False)
    opened = ll.advance(state(), QUOTE, LONG, NOW)
    pos = opened["position"]
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    # price unchanged -> position kept
    held = ll.advance(opened, dict(price=2.0, time=NOW + 5000), None, NOW + 5000)
    assert held["position"] == pos
    # stop hit -> closed and recorded as a normal trade
    hit = dict(price=pos["stop_loss"] - 1e-4, time=NOW + 10000)
    closed = ll.advance(held, hit, None, NOW + 10000)
    assert closed["position"] is None and closed["count"] == 1
    assert closed["trades"][0]["reason"] == "STOP LOSS"
    # and no re-entry afterwards, even with a fresh signal
    later = NOW + 3 * 3600_000
    sig = dict(LONG, candle=later - 1000)
    again = ll.advance(closed, dict(price=2.0, time=later), sig, later)
    assert again["position"] is None and again["count"] == 1


def test_history_not_reset(monkeypatch):
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    s = state()
    s.update(balance=9603.09, count=54, wins=14, trades=[{"id": "x", "pnl": -1.0}])
    before = copy.deepcopy(s)
    out = ll.advance(s, QUOTE, LONG, NOW)
    for k in ("balance", "count", "wins", "trades"):
        assert out[k] == before[k]


def test_snapshot_archived_and_healthy(monkeypatch):
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    import time as _t
    now = int(_t.time() * 1000)
    s = ll.advance(state(), dict(price=2.0, time=now), None, now)
    monkeypatch.setattr(ll, "runtime", dict(state=s, quote=dict(price=2.0, time=now), last_error=None,
                                             analysis=None, data_error=None, persistence="postgres"))
    snap = ll.snapshot()
    assert snap["archived"] is True and snap["status"] == "archived"
    assert snap["entries_enabled"] is False
    assert snap["healthy"] is True  # planned deactivation must not raise a health alarm
    assert snap["trades_count"] == 0 and snap["mode"] == "PAPER"


def test_flag_is_local_to_hunter_v2():
    # No other module reads the archive flag; LH-WHALE and the rest keep their own logic.
    root = Path(__file__).parent
    users = [p.name for p in root.glob("*.py")
             if p.name not in ("liquidity_local.py", "conftest.py", "test_hunter_v2_retire.py", Path(__file__).name)
             and "ENTRIES_ARCHIVED" in p.read_text(encoding="utf-8")]
    assert users == []
    tree = ast.parse((root / "lh_whale.py").read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert "liquidity_local" not in names


def test_decision_date_separate_from_runtime_effective(monkeypatch):
    # Dot #103/7590861103: decision date is not proof of runtime switch-off.
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    import time as _t
    now = int(_t.time() * 1000)
    s = ll.advance(state(), dict(price=2.0, time=now), None, now)
    monkeypatch.setattr(ll, "runtime", dict(state=s, quote=dict(price=2.0, time=now), last_error=None,
                                             analysis=None, data_error=None, persistence="postgres"))
    snap = ll.snapshot()
    assert snap["archive_decided_at"] == "2026-12-10"
    assert "archived_at" not in snap
    eff = snap["archive_effective_at"]
    assert eff and eff.startswith("20") and "T" in eff and eff != snap["archive_decided_at"]
    assert snap["archive_effective_basis"] == "process_start_with_flag"
