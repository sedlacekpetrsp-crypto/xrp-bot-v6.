import copy
import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "tools" / "autopilot" / "check_rsi2_interim_final.py"
_spec = importlib.util.spec_from_file_location("chk", _p)
chk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(chk)

PS = {"BTCUSDT": {"bt_eligible_days": 1308, "bt_signal_days": 111, "fwd_eligible_days": 6,
                  "fwd_signal_days": 0, "fwd_signal_dates": []}}


def _pair(status="FINAL", upd="2026-12-15", window=("2026-11-07", "2026-12-15")):
    review = {"status": status, "window": list(window), "forward_updated_for": upd,
              "per_symbol": copy.deepcopy(PS),
              "K1": {"verdict": "SOULAD", "mu": 0.6, "S": 0, "p_two_sided": 1.0},
              "K2": {"verdict": "OK"}, "K3": {"verdict": "nelze (n < 5)"},
              "K5": {"verdict": "nespuštěno", "x2_return_pct": 0.0, "x2_loss_streak": 0}}
    verify = {"verifies_status": status, "window": list(window), "per_symbol": copy.deepcopy(PS),
              "mu": 0.6, "S": 0, "p_two_sided": 1.0, "x2_return_pct_from_equity": 0.0,
              "x2_loss_streak": 0, "verdict": "SHODA", "differences": []}
    return review, verify


def test_prelim_waits():
    r, v = _pair(status="PRELIM", upd="2026-12-14", window=("2026-11-07", "2026-12-14"))
    assert chk.evaluate(r, v)["state"] == "WAIT"


def test_final_soulad_continues():
    res = chk.evaluate(*_pair())
    assert res["state"] == "ACCEPT"
    assert res["action"] == ["pokračovat beze změny do hlavního vyhodnocení (≥ 30 obchodů, nejdřív 2027-01-05)"]
    assert "K1 SOULAD" in res["registry_line"] and "N +0" in res["registry_line"]


def test_verify_mismatch_rejects():
    r, v = _pair()
    v["per_symbol"]["BTCUSDT"]["fwd_eligible_days"] = 7
    assert chk.evaluate(r, v)["state"] == "REJECT"
    r, v = _pair()
    v["verdict"] = "NESHODA"
    assert chk.evaluate(r, v)["state"] == "REJECT"
    r, v = _pair()
    v["verifies_status"] = "PRELIM"
    assert chk.evaluate(r, v)["state"] == "REJECT"


def test_wrong_window_rejects():
    r, v = _pair()
    r["window"] = ["2026-11-07", "2026-12-16"]
    assert chk.evaluate(r, v)["state"] == "REJECT"


def test_nesoulad_and_k5_map_to_owner_report():
    r, v = _pair()
    r["K1"]["verdict"] = "NESOULAD"
    r["K5"]["verdict"] = "spuštěno"
    res = chk.evaluate(r, v)
    assert res["state"] == "ACCEPT" and len(res["action"]) == 2
    assert "protokolem vyžadované" in res["notify_reason"]


def test_chyba_mechaniky():
    r, v = _pair()
    r["K2"]["verdict"] = "CHYBA MECHANIKY"
    assert "NEPLATNÉ" in chk.evaluate(r, v)["action"][0]
