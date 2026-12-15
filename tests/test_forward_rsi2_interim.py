"""Průběžná kontrola forward RSI(2): mechanika na syntetických datech (není důkaz ziskovosti)."""
import importlib.util
import json
import shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FDIR = ROOT / "research" / "forward" / "rsi2_pullback"


def _mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


iv = _mod("rsi2_interim", FDIR / "interim_review.py")
t_fwd = _mod("t_fwd", ROOT / "tests" / "test_forward_rsi2.py")


def test_poisson():
    assert abs(iv.poisson_cdf(0, 2.0) - 0.1353352832) < 1e-9
    assert iv.poisson_two_sided(0, 0.0) == 1.0
    assert iv.poisson_two_sided(0, 10.0) < 0.001
    assert iv.poisson_two_sided(3, 3.0) == 1.0


def test_reference_hashes_and_counts():
    rets, counts = iv.load_reference(FDIR)
    assert counts == {"BTCUSDT": 57, "ETHUSDT": 52, "XRPUSDT": 49, "LTCUSDT": 45}
    assert len(rets[1]) == 203 and len(rets[2]) == 203


def _setup(tmp_path, today):
    out = tmp_path / "o"
    st = iv.fwd.run(["BTCUSDT"], tmp_path / "c", out, today=today, fetcher=t_fwd.fetcher)
    shutil.copytree(FDIR / "reference", out / "reference")
    return out, st


def test_prelim_then_final(tmp_path, monkeypatch):
    monkeypatch.setattr(iv.fwd, "fetch", t_fwd.fetcher)
    out, st = _setup(tmp_path, date(2026, 12, 10))
    res = iv.main(["--cache", str(tmp_path / "c"), "--outdir", str(out)], fetcher=t_fwd.fetcher, today=date(2026, 12, 10))
    assert res["status"] == "PRELIM" and res["window"][1] == "2026-12-09"
    assert res["K2"]["verdict"] == "OK"  # každý vstup = den po signálu
    assert res["K1"]["S"] >= res["K2"]["entries_x1_incl_open"]
    out2, st2 = _setup(tmp_path / "b", date(2026, 12, 20))
    res2 = iv.main(["--cache", str(tmp_path / "b" / "c"), "--outdir", str(out2)], fetcher=t_fwd.fetcher,
                   today=date(2026, 12, 20))
    assert res2["status"] == "FINAL" and res2["window"][1] == "2026-12-15"
    assert json.loads((out2 / "interim_review.json").read_text())["status"] == "FINAL"
    assert iv.main(["--cache", str(tmp_path / "b" / "c"), "--outdir", str(out2)], fetcher=t_fwd.fetcher) is None
    assert (out2 / "INTERIM_REVIEW.md").read_text().startswith("# Forward RSI(2)")


def test_zero_eligible_is_trivial_consistency():
    bars = [{"ts": int((date(2026, 11, 1) - date(1970, 1, 1)).days * 86400000 + i * 86400000),
             "open": 100 - i * 0.1, "high": 100, "low": 90, "close": 100 - i * 0.2} for i in range(260)]
    status = {"by_cost": {"x2": {"return_pct": 0.0}}, "open_positions": []}
    rets = {1: [1.0, -1.0, 2.0], 2: [0.5, -1.5, 1.5]}
    res = iv.review({"BTCUSDT": bars}, [], status, rets, {"BTCUSDT": 3}, date(2026, 12, 15))
    assert res["K1"]["verdict"].startswith("SOULAD (triviálně")
    assert res["K5"]["verdict"] == "nespuštěno" and res["decision"].startswith("pokračovat")


def test_k5_fires():
    status = {"by_cost": {"x2": {"return_pct": -12.0}}, "open_positions": []}
    res = iv.review({}, [], status, {1: [1.0, 2.0], 2: [1.0]}, {}, date(2026, 12, 15))
    assert res["K5"]["verdict"].startswith("SPUŠTĚNO") and "K5" in res["decision"]
