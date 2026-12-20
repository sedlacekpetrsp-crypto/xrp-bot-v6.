"""Testy nezávislého přepočtu summary.json forward PAPER XS_SEASONALITY_4H (fixture = výstupy commitu c2f8025)."""
import copy
import importlib.util
from pathlib import Path

_root = Path(__file__).resolve().parents[1]
_p = _root / "tools" / "autopilot" / "verify_forward_xs_summary.py"
_spec = importlib.util.spec_from_file_location("vfx", _p)
vfx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vfx)

FIX = str(_root / "tests" / "fixtures" / "forward_xs_c2f8025")


def _data():
    return vfx.load(FIX)


def test_fixture_all_pass():
    res = vfx.check(*_data())
    assert res["ALL_PASS"], res
    assert res["C5_open_symbols"] == []
    assert res["C5_cash_replay_rel"] < 1e-6


def test_tampered_net_return_fails():
    s, b, t = _data()
    s = copy.deepcopy(s)
    s["x1"]["net_return"] += 0.001
    res = vfx.check(s, b, t)
    assert not res["C6_x1"] and not res["ALL_PASS"]


def test_tampered_nw_t_fails():
    s, b, t = _data()
    s = copy.deepcopy(s)
    s["x1"]["gross_nw_t"] = 2.5
    assert not vfx.check(s, b, t)["C7_nw_t_ok"]


def test_tampered_ledger_cost_fails():
    s, b, t = _data()
    t = copy.deepcopy(t)
    i = next(k for k, r in enumerate(t) if r["kind"] == "TRADE")
    t[i]["cost"] = str(float(t[i]["cost"]) + 1.0)
    res = vfx.check(s, b, t)
    assert not res["C3_ledger_cost"] and not res["C5_cash_replay"]


def test_dropped_close_leaves_open_position():
    s, b, t = _data()
    t = [r for r in t if not (r["kind"] == "TRADE" and r["time_utc"].endswith("23:59") and r["symbol"] == "ZECUSDT")]
    res = vfx.check(s, b, t)
    assert "ZECUSDT" in res["C5_open_symbols"] and not res["ALL_PASS"]


def test_broken_equity_chain_fails():
    s, b, t = _data()
    b = copy.deepcopy(b)
    b[3]["equity_start"] = str(float(b[3]["equity_start"]) + 5)
    assert not vfx.check(s, b, t)["C1_equity_chain"]


def test_cost_multiplier_inconsistency_fails():
    s, b, t = _data()
    s = copy.deepcopy(s)
    s["x2"]["cost_bp_per_block"] = s["x1"]["cost_bp_per_block"]
    assert not vfx.check(s, b, t)["C8_cost_multipliers"]


def test_newey_west_matches_white_noise_lag0_formula():
    x = [0.01, -0.02, 0.03, 0.0, 0.015, -0.005]
    n = len(x)
    m = sum(x) / n
    s = sum((v - m) ** 2 for v in x) / n
    assert abs(vfx.newey_west_t(x, lag=0) - m / (s / n) ** 0.5) < 1e-12
