"""Testy vyhodnocení #112 na SYNTETICKÝCH datech (NE důkaz ziskovosti, žádná síť)."""
import csv
import math
import random
from datetime import date, timedelta

import numpy as np
import pytest

from research.volatility_harvest import evaluate as ev
from research.volatility_harvest.fetch_data import months, parse_kline_rows


def _write(tmp, drop=None, dup=None):
    rnd = random.Random(1)
    d0 = {"XRPUSDT": "2020-08-01", "BTCUSDT": "2020-08-01", "SOLUSDT": "2020-08-11", "HBARUSDT": "2020-08-01"}
    for s, st in d0.items():
        p, d, rows = 1.0, date.fromisoformat(st), []
        while d.isoformat() <= ev.END:
            o = p
            p *= math.exp(rnd.gauss(0, 0.04))
            if d.isoformat() != drop or s != "SOLUSDT":
                rows.append((d.isoformat(), o, p))
            if d.isoformat() == dup and s == "BTCUSDT":
                rows.append((d.isoformat(), o, p))
            d += timedelta(days=1)
        with open(tmp / f"{s}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["day", "open", "close"])
            w.writerows(rows)


@pytest.fixture
def small_boot(monkeypatch):
    monkeypatch.setattr(ev, "BOOT_REPS", 200)


def test_full_pipeline_synthetic(tmp_path, small_boot):
    _write(tmp_path)
    out = ev.evaluate(ev.load(tmp_path))
    assert out["g1"] and out["common_start"] == "2020-08-11"
    assert len(out["candidates"]) == 16
    assert out["replay_max_abs_err"] < 1e-6
    for c in out["candidates"]:
        assert set(c["gates"]) == {"G2", "G3", "G4", "G5", "G6", "G7_DSR"}
        assert set(c["years_x2"]) == set(range(2021, 2027))
        # vyšší náklady nesmí zlepšit přírůstek u denního rebalance
        if c["rule"] == "daily":
            assert c["seg"]["holdout_x3"]["inc_log"] <= c["seg"]["holdout_x1"]["inc_log"] + 1e-12
    assert out["verdict"] in ("NO-GO", "GO (jen do forward PAPER, viz §5)")
    (tmp_path / "out").mkdir()
    ev.write(out, str(tmp_path / "out"))
    assert (tmp_path / "out" / "RESULTS.md").read_text().count("|") > 50


def test_g1_gap_fails_closed(tmp_path):
    _write(tmp_path, drop="2024-03-05")
    out = ev.evaluate(ev.load(tmp_path))
    assert not out["g1"] and out["verdict"].startswith("INCONCLUSIVE") and out["candidates"] == []


def test_g1_duplicate_fails_closed(tmp_path):
    _write(tmp_path, dup="2022-01-01")
    out = ev.evaluate(ev.load(tmp_path))
    assert not out["g1"]


def test_bootstrap_indices_valid_and_reproducible():
    a = ev.stationary_bootstrap_idx(50, 30, 20, 7)
    b = ev.stationary_bootstrap_idx(50, 30, 20, 7)
    assert (a == b).all() and a.min() >= 0 and a.max() < 50


def test_dsr_monotone_in_trials():
    r = np.random.default_rng(0).normal(0.001, 0.01, 400)
    assert ev.dsr(r, 0.01, 10) > ev.dsr(r, 0.01, 1000)


def test_parse_kline_ms_and_us():
    ms = "1704067200000,1,2,0.5,1.5,10,1704153599999,0,0,0,0,0\n"
    us = "1735689600000000,1,2,0.5,1.7,10,1735775999999999,0,0,0,0,0\n"
    assert parse_kline_rows(ms) == [("2024-01-01", 1.0, 1.5)]
    assert parse_kline_rows(us) == [("2025-01-01", 1.0, 1.7)]


def test_months_range():
    m = list(months())
    assert m[0] == (2020, 8) and m[-1] == (2026, 11) and len(m) == 76
