"""Nezávislý přepočet průběžné kontroly RSI(2) (DODATEK 1): shoda s interim_review na syntetických datech,
odhalení podvrženého výsledku a změněného archivu. Není důkaz ziskovosti."""
import importlib.util
import json
import math
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FDIR = ROOT / "research" / "forward" / "rsi2_pullback"


def _mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


vf = _mod("rsi2_interim_verify", FDIR / "interim_verify.py")
t_int = _mod("t_int", ROOT / "tests" / "test_forward_rsi2_interim.py")
iv, t_fwd = t_int.iv, t_int.t_fwd


def _review(tmp_path, today):
    out, _ = t_int._setup(tmp_path, today)
    iv.main(["--cache", str(tmp_path / "c"), "--outdir", str(out)], fetcher=t_fwd.fetcher, today=today)
    return out


def test_indicators_match_runner():
    cl = [100 + 10 * math.sin(i / 7) + i * 0.05 for i in range(400)]
    a, b = vf.wilder_rsi_series(cl), iv.fwd.rsi_wilder(cl)
    assert all((x is None and y is None) or abs(x - y) < 1e-9 for x, y in zip(a, b))
    s = iv.fwd.sma(cl, 200)
    assert all((vf.sma_at(cl, i, 200) is None and s[i] is None) or abs(vf.sma_at(cl, i, 200) - s[i]) < 1e-9
               for i in range(len(cl)))


def test_poisson_independent():
    for s_, mu in ((0, 0.58), (3, 3.0), (0, 10.0), (7, 2.5)):
        assert abs(vf.pois_two_sided(s_, mu) - iv.poisson_two_sided(s_, mu)) < 1e-9


def test_shoda_prelim_and_final(tmp_path):
    for sub, today in (("p", date(2026, 12, 10)), ("f", date(2026, 12, 20))):
        out = _review(tmp_path / sub, today)
        res = vf.verify(tmp_path / sub / "c", out)
        assert res["verdict"] == "SHODA", res["differences"]
        assert res["S"] == json.loads((out / "interim_review.json").read_text())["K1"]["S"]
        assert "Nezávislý přepočet" in (out / "INTERIM_REVIEW.md").read_text()


def test_detects_tampered_result(tmp_path):
    out = _review(tmp_path, date(2026, 12, 10))
    js = out / "interim_review.json"
    rv = json.loads(js.read_text())
    rv["per_symbol"]["BTCUSDT"]["bt_signal_days"] += 1
    rv["K1"]["mu"] *= 1.01
    js.write_text(json.dumps(rv))
    res = vf.verify(tmp_path / "c", out)
    assert res["verdict"] == "NESHODA" and len(res["differences"]) >= 2


def test_detects_changed_archive(tmp_path):
    out = _review(tmp_path, date(2026, 12, 10))
    man = json.loads((out / "interim_review_data_source.json").read_text())["archives"]
    p = tmp_path / "c" / man[0]["url"].rsplit("/", 1)[1]
    p.write_bytes(p.read_bytes() + b"x")
    try:
        vf.verify(tmp_path / "c", out)
    except ValueError as e:
        assert "SHA-256" in str(e)
    else:
        raise AssertionError("změněný archiv musí selhat")
