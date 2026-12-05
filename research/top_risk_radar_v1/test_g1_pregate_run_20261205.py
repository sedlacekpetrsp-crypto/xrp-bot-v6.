"""Synthetic tests for the G1 power pre-gate run. No network, no real data, no model."""
from __future__ import annotations

import copy
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from research.top_risk_radar_v1 import g1_g0_data as g0
from research.top_risk_radar_v1 import g1_pregate_run as pr
from research.top_risk_radar_v1.g1_power_pregate import g1_power_pregate

UTC = timezone.utc
MANIFEST = json.loads((Path(__file__).parent / "g0_run_20261205b" / "data_manifest.json").read_text())
AS_OF = g0.AS_OF


def _grid():
    return pr.decision_grid(g0.CALENDAR_START, g0.CALENDAR_END, g0.calendar_days())


def _rows(decisions, seed=1, p_pos=0.03, p_exc=0.05):
    rnd = random.Random(seed)
    rows = []
    for d in decisions:
        r = {"decision_key_utc": d.isoformat(), "decision_at_utc": (d + timedelta(minutes=1)).isoformat(),
             "features": {"secret_feature": 1.23}, "reference_price": 0.5}
        if d + timedelta(days=14, minutes=1) > AS_OF:
            r.update(status="excluded", reason="unmatured")
        elif rnd.random() < p_exc:
            r.update(status="excluded", reason="missing_minutes_in_horizon")
        else:
            r.update(status="usable", y=int(rnd.random() < p_pos))
        rows.append(r)
    return rows


def test_grid_matches_locked_calendar():
    g = _grid()
    assert len(g) == 3106 and g[0] == g0.CALENDAR_START and g[-1] == g0.CALENDAR_END
    with pytest.raises(pr.PregateRunError):
        pr.decision_grid(g0.CALENDAR_START, g0.CALENDAR_END, 3105)


def test_labels_from_rows_strict():
    g = _grid()[:3]
    rows = _rows(g, p_exc=0)
    assert pr.labels_from_rows(rows, g) == [bool(r["y"]) for r in rows]
    bad = copy.deepcopy(rows); bad[1]["y"] = True
    with pytest.raises(pr.PregateRunError):
        pr.labels_from_rows(bad, g)
    bad = copy.deepcopy(rows); bad[1]["status"] = "maybe"
    with pytest.raises(pr.PregateRunError):
        pr.labels_from_rows(bad, g)
    bad = copy.deepcopy(rows); bad[0], bad[1] = bad[1], bad[0]
    with pytest.raises(pr.PregateRunError):
        pr.labels_from_rows(bad, g)
    bad = copy.deepcopy(rows); bad[2] = {"decision_key_utc": g[2].isoformat(), "status": "excluded"}
    with pytest.raises(pr.PregateRunError):
        pr.labels_from_rows(bad, g)


def test_labels_csv_has_no_features_or_prices():
    g = _grid()[:50]
    text = pr.labels_csv(_rows(g))
    assert "secret_feature" not in text and "0.5" not in text and "1.23" not in text
    assert text.splitlines()[0] == "decision_key_utc,status,reason,y"


@pytest.mark.parametrize("seed,p_pos", [(1, 0.03), (2, 0.01), (3, 0.002), (4, 0.1)])
def test_independent_recount_matches_pregate(seed, p_pos):
    g = _grid()
    rows = _rows(g, seed=seed, p_pos=p_pos)
    labels = pr.labels_from_rows(rows, g)
    art = g1_power_pregate(g, labels, as_of=AS_OF)
    rc = pr.independent_recount(pr.labels_csv(rows), AS_OF)
    pr.check_recount(art, rc)  # must not raise
    assert rc["verdict"] == art["verdict"]


def test_check_recount_detects_tampering():
    g = _grid()
    rows = _rows(g, seed=5)
    labels = pr.labels_from_rows(rows, g)
    art = g1_power_pregate(g, labels, as_of=AS_OF)
    rc = pr.independent_recount(pr.labels_csv(rows), AS_OF)
    for mut in ("pooled", "fold", "sha", "verdict"):
        a = copy.deepcopy(art)
        if mut == "pooled":
            a["pooled_grouped_positive_episodes"] += 1
        elif mut == "fold":
            a["folds"][0]["grouped_positive_episodes"] += 1
        elif mut == "sha":
            a["labels_sha256"] = "0" * 64
        else:
            a["verdict"] = "POWER_OK" if a["verdict"] == "POWER_NO_GO" else "POWER_NO_GO"
        with pytest.raises(pr.PregateRunError):
            pr.check_recount(a, rc)


def test_run_pregate_wiring_ok(monkeypatch):
    g = _grid()
    rows = _rows(g, seed=7, p_pos=0.05)
    monkeypatch.setattr(pr, "build_g1_rows", lambda x, b, d, a: rows)
    art, text = pr.run_pregate(None, MANIFEST, {"code_commit": "t"}, loader=lambda f, m: ("x", "b", {}))
    assert art["verdict"] in ("POWER_OK", "POWER_NO_GO")
    assert art["independent_recount"]["status"] == "MATCH"
    assert art["g0_manifest_sha256"] == MANIFEST["manifest_sha256"]
    assert art["uses_features"] is False and art["uses_predictions"] is False
    assert "secret_feature" not in json.dumps(art) and "secret_feature" not in text
    assert art["exclusions"]["rows"] == 3106
    md = pr.render_md(art)
    assert art["verdict"] in md


def test_run_pregate_tampered_manifest_invalid():
    m = copy.deepcopy(MANIFEST)
    m["archives"][0]["sha256"] = "f" * 64
    art, text = pr.run_pregate(None, m, {}, loader=lambda f, mm: pytest.fail("loader must not run"))
    assert art["verdict"] == "INVALID_RUN" and text == ""
    m = copy.deepcopy(MANIFEST); m["status"] = "DRAFT"
    assert pr.run_pregate(None, m, {}, loader=lambda f, mm: None)[0]["verdict"] == "INVALID_RUN"


def test_run_pregate_loader_or_row_defect_invalid(monkeypatch):
    def bad_loader(f, m):
        raise pr.PregateRunError("archive SHA-256 differs")
    assert pr.run_pregate(None, MANIFEST, {}, loader=bad_loader)[0]["verdict"] == "INVALID_RUN"
    g = _grid()
    rows = _rows(g)
    rows[10]["status"] = "weird"
    monkeypatch.setattr(pr, "build_g1_rows", lambda x, b, d, a: rows)
    art, _ = pr.run_pregate(None, MANIFEST, {}, loader=lambda f, m: ("x", "b", {}))
    assert art["verdict"] == "INVALID_RUN" and "status" in art["reasons"][0]


def test_load_series_rejects_bad_checksum():
    def fetch(url):
        return b"not-a-zip" if not url.endswith(".CHECKSUM") else ("0" * 64 + "  x.zip").encode()
    with pytest.raises(pr.PregateRunError):
        pr.load_series(fetch, MANIFEST)


def test_load_series_rejects_download_failure():
    def fetch(url):
        raise OSError("boom")
    with pytest.raises(pr.PregateRunError, match="download failed"):
        pr.load_series(fetch, MANIFEST)


def test_episode_lengths_descriptive():
    g = _grid()
    labels = [None] * len(g)
    i0 = g.index(datetime(2023, 3, 1, 0, 5, tzinfo=UTC))
    for k in (0, 1, 2, 20):
        labels[i0 + k] = True
    out = pr.episode_lengths(g, labels, AS_OF)
    assert out == {"n": 2, "min": 1, "median": 2.0, "max": 3, "mean": 2.0}


def test_run_pregate_recount_mismatch_is_invalid(monkeypatch):
    g = _grid()
    rows = _rows(g, seed=9)
    monkeypatch.setattr(pr, "build_g1_rows", lambda x, b, d, a: rows)
    real = pr.independent_recount

    def skewed(text, as_of):
        rc = real(text, as_of)
        rc["pooled"] += 1
        return rc
    monkeypatch.setattr(pr, "independent_recount", skewed)
    art, text = pr.run_pregate(None, MANIFEST, {}, loader=lambda f, m: ("x", "b", {}))
    assert art["verdict"] == "INVALID_RUN" and "recount" in art["reasons"][0] and text == ""
