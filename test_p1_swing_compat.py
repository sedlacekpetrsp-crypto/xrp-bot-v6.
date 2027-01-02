"""P1 R4 (Dot #145 8310853853, BLOCKER R3): validate_swing must accept positions exactly as the real
swing_paper.advance writes them (direction +-1) and fail closed on malformed state; main /bestof/status
route carries the live P1 overlay. Synthetic quotes only, no DB/network. PAPER only.
"""
import ast
import asyncio
import copy
import json
import types
from pathlib import Path

import pytest

import p1_scan_retirement as p1
import paper_stop_policy
import swing_paper

ROOT = Path(__file__).parent
H = 3600000
NOW = 1767225600000 + 5 * H + 60000          # 60 s after a 1h candle close


def _opened(family, side, multiplier, monkeypatch):
    monkeypatch.setattr(swing_paper, "PAUSED_FAMILIES", frozenset())   # only to let advance create a position
    monkeypatch.setattr(paper_stop_policy, "MULTIPLIER", multiplier)
    stamp = NOW - 60000
    frames = {"XRPUSDT": dict(candle=stamp, close=100.0, atr=1.0, side=side, exit_long=False, exit_short=False)}
    quotes = {"XRPUSDT": dict(price=100.0, time=NOW)}
    state = swing_paper.initial()
    state["activated_at"] = stamp - H
    s, closed = swing_paper.advance(state, family, quotes, frames, NOW)
    assert not closed and list(s["positions"]) == ["XRPUSDT"]
    return s


CASES = [(f, side, m) for f, side in (("aroon_1h_4h", 1), ("supertrend_4h", 1), ("supertrend_4h", -1))
         for m in (1.0, 1.15)]


def _full(s_aroon, s_super):
    return {"aroon_1h_4h": s_aroon, "supertrend_4h": s_super}


@pytest.mark.parametrize("family,side,mult", CASES)
def test_real_advance_position_accepted(family, side, mult, monkeypatch):
    s = _opened(family, side, mult, monkeypatch)
    p = s["positions"]["XRPUSDT"]
    assert p["direction"] == side and p["side"] == ("LONG" if side == 1 else "SHORT")
    other = swing_paper.initial()
    full = _full(s, other) if family == "aroon_1h_4h" else _full(other, s)
    assert p1.validate_swing(full) is None
    assert p1.validate_swing(json.loads(json.dumps(full))) is None        # PostgreSQL JSON roundtrip
    if mult != 1.0:
        assert p["stop_loss_policy"] == paper_stop_policy.POLICY and p["stop_loss"] == p["initial_stop"]


def test_r3_validator_rejected_real_positions_before(monkeypatch):
    """The exact R3 check (direction in LONG/SHORT) rejected every real position."""
    s = _opened("supertrend_4h", -1, 1.0, monkeypatch)
    assert not all(v.get("direction") in ("LONG", "SHORT") for v in s["positions"].values())


def _bad(mutate, monkeypatch):
    s = _opened("supertrend_4h", 1, 1.0, monkeypatch)
    full = _full(swing_paper.initial(), s)
    mutate(full["supertrend_4h"])
    return p1.validate_swing(full)


MALFORMED = {
    "direction_str": lambda s: s["positions"]["XRPUSDT"].update(direction="LONG"),
    "direction_bool": lambda s: s["positions"]["XRPUSDT"].update(direction=True),
    "side_mismatch": lambda s: s["positions"]["XRPUSDT"].update(side="SHORT"),
    "symbol_mismatch": lambda s: s["positions"]["XRPUSDT"].update(symbol="BTCUSDT"),
    "qty_zero": lambda s: s["positions"]["XRPUSDT"].update(qty=0.0),
    "stop_nan": lambda s: s["positions"]["XRPUSDT"].update(stop_loss=float("nan")),
    "entry_ms_float": lambda s: s["positions"]["XRPUSDT"].update(entry_ms=float(NOW)),
    "opened_at_naive": lambda s: s["positions"]["XRPUSDT"].update(opened_at="2026-01-01T05:01:00"),
    "missing_id": lambda s: s["positions"]["XRPUSDT"].pop("id"),
    "last_cycle_bad": lambda s: s.update(last_cycle_at="bad"),
    "last_cycle_date_only": lambda s: s.update(last_cycle_at="2026-01-01"),
    "activated_string": lambda s: s.update(activated_at="2026-01-01T00:00:00+00:00"),
    "activated_true": lambda s: s.update(activated_at=True),
    "seen_true": lambda s: s.update(seen={"XRPUSDT": True}),
    "cooldown_bad": lambda s: s.update(cooldown={"XRPUSDT": "x"}),
    "peak_zero": lambda s: s.update(peak=0.0),
}


@pytest.mark.parametrize("name", sorted(MALFORMED))
def test_malformed_swing_rejected(name, monkeypatch):
    assert _bad(MALFORMED[name], monkeypatch) is not None


class _Reads:
    def __init__(self, data):
        self.data = data

    def make(self):
        return p1.Reads(lambda: "postgres://fake", lambda: json.dumps(self.data, sort_keys=True),
                        lambda: (copy.deepcopy(self.data), json.dumps(self.data, sort_keys=True)),
                        lambda: {f: {"positions": copy.deepcopy(st.get("positions"))} for f, st in self.data.items()})


@pytest.mark.parametrize("family,side,mult", CASES)
def test_cold_nonflat_real_position_starts_worker_then_stop_drains(family, side, mult, monkeypatch):
    s = _opened(family, side, mult, monkeypatch)
    persisted = json.loads(json.dumps(_full(s, swing_paper.initial()) if family == "aroon_1h_4h"
                                      else _full(swing_paper.initial(), s)))
    monkeypatch.setattr(swing_paper, "runtime", {})
    monkeypatch.setattr(swing_paper, "PAUSED_FAMILIES", frozenset({"supertrend_4h", "aroon_1h_4h"}))
    core = types.SimpleNamespace(DATABASE_URL="postgres://fake")
    started = []

    async def go():
        sup = p1.Supervisor("SWING", lambda: started.append(copy.deepcopy(swing_paper.runtime)) or
                            asyncio.get_running_loop().create_task(asyncio.sleep(3600)),
                            p1.swing_check(core, swing_paper, _Reads(persisted).make()), interval=0)
        assert await sup.step() == p1.NONFLAT
        assert len(started) == 1
        assert started[0][family]["state"]["positions"] == persisted[family]["positions"]
        sup.worker.cancel()
    asyncio.run(go())

    # owner pause restored: a real stop-out still closes the position, no new entry
    st = swing_paper.runtime[family]["state"]
    p = st["positions"]["XRPUSDT"]
    through = p["stop_loss"] - side * 5.0
    later = NOW + 60000
    s2, closed = swing_paper.advance(st, family, {"XRPUSDT": dict(price=through, time=later)}, {}, later)
    assert len(closed) == 1 and closed[0]["reason"] == "STOP / TRAILING STOP"
    assert closed[0]["qty"] == p["qty"] and s2["positions"] == {} and s2["count"] == 1
    full2 = dict(persisted)
    full2[family] = json.loads(json.dumps(s2))
    assert p1.validate_swing(full2) is None                              # post-close state still valid
    s3, closed3 = swing_paper.advance(s2, family, {"XRPUSDT": dict(price=through, time=later)}, {}, later)
    assert closed3 == [] and s3["count"] == 1                            # no duplicate close


def _route(name):
    tree = ast.parse((ROOT / "app_v8_fly.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
            return node
    raise AssertionError(name)


def test_main_bestof_route_uses_live_overlay(monkeypatch):
    fn = _route("combined_bestof_status")
    ret = fn.body[-1]
    assert isinstance(ret, ast.Return) and ret.value.func.id == "JSONResponse"
    arg = ret.value.args[0]
    assert ast.unparse(arg.func) == "p1_scan_retirement.status_overlay" and arg.args[0].value == "BEST"
    assert isinstance(arg.args[1], ast.Dict)
    keys = [k.value for k in arg.args[1].keys]
    assert keys == ["mode", "build", "ema4h", "allowed", "balance", "positions", "trades", "last_cycle_at",
                    "last_error", "persistence"]                          # payload unchanged
    assert ast.unparse(ret.value.keywords[0]) == "headers={'Cache-Control': 'no-store'}"


def test_overlay_payload_archived_then_held(monkeypatch):
    payload = dict(mode="PAPER", balance=10000.0, trades=[{"id": 1}])

    class Sup:
        def __init__(self, ok, running, state):
            self.s = dict(archived_ok=ok, worker_running=running, state=state, reason="r")

        def snapshot(self):
            return dict(self.s)
    monkeypatch.setitem(p1.supervisors, "BEST", Sup(True, False, "FLAT"))
    v = p1.status_overlay("BEST", payload)
    assert v["archived"] is True and v["status"] == "archived"
    monkeypatch.setitem(p1.supervisors, "BEST", Sup(False, False, "UNKNOWN_HOLD"))
    v = p1.status_overlay("BEST", payload)
    assert v["archived"] is False and v["status"] == "p1_unknown_hold"
    assert {k: v[k] for k in payload} == payload and payload == dict(mode="PAPER", balance=10000.0, trades=[{"id": 1}])
