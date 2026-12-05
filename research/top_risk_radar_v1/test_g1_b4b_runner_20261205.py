"""Synthetic tests for G1 B4b runner (LOCKED G0 -> pre-gate binding -> assembly -> evaluate_g1).

No market data, no network. Every verdict here is on synthetic rows and is NOT a G1 result.
"""
from __future__ import annotations

import copy
from datetime import timedelta

import numpy as np
import pytest

from research.g1_power_preflight import g1_runner_skeleton as sk
from research.top_risk_radar_v1 import g1_b4b_runner as rn
from research.top_risk_radar_v1 import g1_g0_data as g0
from research.top_risk_radar_v1 import g1_models as gm
from research.top_risk_radar_v1.g1_b3_loader import B3_FEATURES
from research.top_risk_radar_v1.g1_power_pregate import g1_power_pregate

START, END, AS_OF = g0.CALENDAR_START, g0.CALENDAR_END, g0.AS_OF


def synth_rows(seed=11, excluded_every=37, signal=1.2):
    rng = np.random.default_rng(seed)
    rows, k, i = [], START, 0
    while k <= END:
        base = {"decision_key_utc": k.isoformat(), "decision_at_utc": (k + timedelta(minutes=1)).isoformat()}
        if k + timedelta(minutes=1) + gm.HORIZON > AS_OF:
            rows.append({**base, "status": "excluded", "reason": "unmatured"})
        elif i % excluded_every == 5:
            rows.append({**base, "status": "excluded", "reason": "missing_minutes_in_horizon"})
        else:
            f = {n: float(rng.normal()) for n in B3_FEATURES}
            z = -2.0 + signal * f["xrp_realized_vol_30d"] - 0.6 * f["xrp_log_return_30d"]
            rows.append({**base, "status": "usable", "features": f, "y": int(rng.random() < 1 / (1 + np.exp(-z)))})
        k += timedelta(days=1)
        i += 1
    return rows


def synth_manifest():
    reports = [{"archive": g0.archive_name(s, ym), "sha256": "0" * 64, "symbol": s,
                "month": f"{ym[0]:04d}-{ym[1]:02d}", "bars": 1, "missing_minutes": 0, "zero_trade_minutes": 0,
                "truncated_close_bars": 0, "flagged_missing_gt_0_5pct": False}
               for ym in g0.months() for s in g0.SYMBOLS]
    return g0.build_manifest(reports, [], verdict="G0_PASS", invalid_reason=None, run_meta={"synthetic": True})


def synth_pregate(rows, manifest):
    keys, labels = rn.labels_from_rows(rows)
    p = g1_power_pregate(keys, labels, as_of=AS_OF)
    p["g0_manifest_sha256"] = manifest["manifest_sha256"]
    p["calendar"] = dict(manifest["calendar"])
    return p


ROWS = synth_rows()
MANIFEST = synth_manifest()
PREGATE = synth_pregate(ROWS, MANIFEST)
BASE = rn.run_g1_offline(ROWS, manifest=MANIFEST, pregate=PREGATE)


def _run(rows=None, manifest=None, pregate=None, **kw):
    return rn.run_g1_offline(ROWS if rows is None else rows, manifest=MANIFEST if manifest is None else manifest,
                             pregate=PREGATE if pregate is None else pregate, **kw)


def test_happy_path_reaches_evaluation_with_dry_label():
    assert PREGATE["verdict"] == "POWER_OK"
    assert BASE["stage"] == "evaluate"
    assert BASE["label"] == "DRY_RUN_NOT_A_RESULT"
    assert BASE["verdict"] in {"GO", "NO-GO", "INCONCLUSIVE", "INCONCLUSIVE_LOW_N", "INCONCLUSIVE_LOW_FOLDS"}
    assert BASE["evaluation"]["status"] == "SYNTHETIC_ONLY"
    assert [a["name"] for a in BASE["fold_audit"]] == ["2022", "2023", "2024", "2025", "2026"]
    assert BASE["labels_sha256"] == PREGATE["labels_sha256"]


def test_deterministic():
    assert _run() == BASE


def test_strong_synthetic_signal_is_go_and_noise_is_not_go():
    # Sanity of the composed pipeline on synthetic data only (not a G1 result).
    strong = synth_rows(seed=19, signal=1.6)          # pooled 22 >= 20 (D2 basis)
    out = _run(rows=strong, pregate=synth_pregate(strong, MANIFEST))
    assert out["verdict"] == "GO", out.get("reason") or out["evaluation"]
    noise = synth_rows(seed=5, signal=0.0)
    out = _run(rows=noise, pregate=synth_pregate(noise, MANIFEST))
    assert out["verdict"] != "GO"


def test_unlocked_or_tampered_manifest_is_invalid_before_fit(monkeypatch):
    called = []
    monkeypatch.setattr(rn, "fit_and_assemble", lambda *a, **k: called.append(1))
    bad = copy.deepcopy(MANIFEST)
    bad["status"] = "INVALID"
    out = _run(manifest=bad)
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "g0_locked")
    bad = copy.deepcopy(MANIFEST)
    bad["totals"]["XRPUSDT"]["bars"] += 1
    assert _run(manifest=bad)["stage"] == "g0_locked"
    assert called == []


@pytest.mark.parametrize("field,value,match", [
    ("verdict", "INVALID_RUN", "not POWER_OK"),
    ("g0_manifest_sha256", "f" * 64, "different G0 manifest"),
    ("labels_sha256", "e" * 64, "not the pre-gate labels"),
    ("as_of", "2026-10-01T00:00:00+00:00", "as_of"),
    ("version", "g1-power-pregate-v0", "version"),
])
def test_pregate_binding_fails_closed_before_fit(monkeypatch, field, value, match):
    called = []
    monkeypatch.setattr(rn, "fit_and_assemble", lambda *a, **k: called.append(1))
    p = copy.deepcopy(PREGATE)
    p[field] = value
    out = _run(pregate=p)
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "pregate_binding")
    assert match in out["reason"]
    assert called == []


def test_bound_power_no_go_stops_before_fit(monkeypatch):
    called = []
    monkeypatch.setattr(rn, "fit_and_assemble", lambda *a, **k: called.append(1))
    # v3: a genuine POWER_NO_GO (recomputed from rows), not a tampered verdict.
    rows = copy.deepcopy(ROWS)
    for r in rows:
        if r["status"] == "usable":
            r["y"] = 0
    p = synth_pregate(rows, MANIFEST)
    assert p["verdict"] == "POWER_NO_GO"
    out = _run(rows=rows, pregate=p)
    assert (out["verdict"], out["stage"]) == ("POWER_NO_GO", "pregate_binding")
    assert called == [] and "evaluation" not in out


def test_tampered_pregate_verdict_fails_recount_before_fit(monkeypatch):
    called = []
    monkeypatch.setattr(rn, "fit_and_assemble", lambda *a, **k: called.append(1))
    p = copy.deepcopy(PREGATE)
    p["verdict"] = "POWER_NO_GO"
    out = _run(pregate=p)
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "pregate_binding")
    assert "recount" in out["reason"] and called == []


def test_flipped_single_label_breaks_binding():
    rows = copy.deepcopy(ROWS)
    i = next(i for i, r in enumerate(rows) if r["status"] == "usable" and r["y"] == 0)
    rows[i]["y"] = 1
    out = _run(rows=rows)
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "pregate_binding")


def test_pregate_calendar_mismatch_fails_closed():
    p = copy.deepcopy(PREGATE)
    p["calendar"]["calendar_days"] -= 1
    assert _run(pregate=p)["stage"] == "pregate_binding"


def test_missing_calendar_day_is_invalid():
    rows = [r for r in ROWS if r["decision_key_utc"] != "2020-02-29T00:05:00+00:00"]
    out = _run(rows=rows, pregate=synth_pregate(rows, MANIFEST))
    assert out["verdict"] == "INVALID_RUN" and out["stage"] in {"pregate_binding", "fit_and_assemble"}


def test_calendar_bound_enforced(monkeypatch):
    real = rn.fit_and_assemble

    def shifted(rows, **kw):
        a = real(rows, **kw)
        a["calendar_days"] -= 1
        return a
    monkeypatch.setattr(rn, "fit_and_assemble", shifted)
    out = _run()
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "calendar_bound")


def test_tampered_pregate_fold_count_fails_recount():
    p = copy.deepcopy(PREGATE)
    p["folds"][0]["grouped_positive_episodes"] += 1
    out = _run(pregate=p)
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "pregate_binding")


def test_episode_mismatch_between_assembly_and_pregate_is_invalid(monkeypatch):
    real = rn.fit_and_assemble

    def bumped(*a, **k):
        asm = real(*a, **k)
        asm["folds"][0]["grouped_positive_episodes"] += 1
        return asm
    monkeypatch.setattr(rn, "fit_and_assemble", bumped)
    out = _run()
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "episode_reconciliation")


def test_episode_basis_flag_recorded_when_pooled_differs_from_fold_sum():
    fold_sum = sum(f["grouped_positive_episodes"] for f in PREGATE["folds"])
    flagged = any(f.startswith("EPISODE_COUNT_BASIS_DIFFERS") for f in BASE["flags"])
    assert flagged == (fold_sum != PREGATE["pooled_grouped_positive_episodes"])
    p = copy.deepcopy(PREGATE)
    p["pooled_grouped_positive_episodes"] = sk.MIN_TOTAL_EPISODES - 1
    out = _run(pregate=p)                               # v3: tampered pooled count never reaches LOW_N
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "pregate_binding")


def test_one_shot_guard_wrong_sha_is_invalid_and_right_sha_labels_run():
    sha = "a" * 40
    bad = _run(one_shot={"github_sha": "b" * 40, "locked_sha": sha, "confirm": f"G1-ONE-SHOT-{sha}"})
    assert (bad["verdict"], bad["stage"]) == ("INVALID_RUN", "one_shot_guard")
    ok = _run(one_shot={"github_sha": sha, "locked_sha": sha, "confirm": f"G1-ONE-SHOT-{sha}"})
    assert ok["label"] == "ONE_SHOT_GUARDED" and ok["stage"] == "evaluate"


def test_evaluator_receives_exact_assembly_folds(monkeypatch):
    seen = {}

    def spy(folds, **kw):
        seen["folds"], seen["kw"] = folds, kw
        return {"verdict": "SPY", "status": "SYNTHETIC_ONLY"}
    out = _run(evaluate=spy)
    assert out["verdict"] == "SPY"
    assert seen["kw"] == {"g0_ok": True, "pregate_status": "PASS"}
    assert [f["name"] for f in seen["folds"]] == [a["name"] for a in out["fold_audit"] if a["role"] == "SCORED"]


def test_unknown_row_status_is_invalid():
    rows = copy.deepcopy(ROWS)
    rows[10]["status"] = "maybe"
    assert _run(rows=rows)["verdict"] == "INVALID_RUN"


# --- Freeze manifest v4 D2 (Q65a): canonical LOW_N basis = pooled pre-gate episodes, before any fit ---

def test_low_n_on_pooled_stops_before_fit_even_if_fold_sum_passes(monkeypatch):
    rows = synth_rows(seed=11, signal=1.6)            # pre-gate: pooled 17, fold sum 21
    pg = synth_pregate(rows, MANIFEST)
    fold_sum = sum(f["grouped_positive_episodes"] for f in pg["folds"])
    assert pg["verdict"] == "POWER_OK" and pg["pooled_grouped_positive_episodes"] < sk.MIN_TOTAL_EPISODES <= fold_sum
    called = []
    monkeypatch.setattr(rn, "fit_and_assemble", lambda *a, **k: called.append(1))
    out = _run(rows=rows, pregate=pg)
    assert (out["verdict"], out["stage"]) == ("INCONCLUSIVE_LOW_N", "low_n_pooled")
    assert "LOW_N_PASSES_ONLY_ON_FOLD_SUM" in out["flags"] and out["low_n_basis"] == "pooled"
    assert called == [] and "evaluation" not in out


def test_low_n_pooled_passes_records_basis():
    assert BASE["low_n_basis"] == "pooled"
    assert BASE["low_n_episodes"] == PREGATE["pooled_grouped_positive_episodes"] >= sk.MIN_TOTAL_EPISODES


@pytest.mark.parametrize("value", [None, True, 21.0, -1, 10_000])
def test_invalid_pooled_count_is_invalid_run(value):
    pg = copy.deepcopy(PREGATE)
    pg["pooled_grouped_positive_episodes"] = value
    out = _run(pregate=pg)
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "pregate_binding")   # v3 recount first


# --- Runner v3 (freeze manifest v4 par. 12 MINOR, R1/R2) ---

def test_missing_pregate_calendar_is_fail_closed():
    p = copy.deepcopy(PREGATE)
    del p["calendar"]
    out = _run(pregate=p)
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "pregate_binding") and "calendar" in out["reason"]


def test_one_shot_requires_frozen_evaluator():
    sha = "a" * 40
    out = _run(one_shot={"github_sha": sha, "locked_sha": sha, "confirm": f"G1-ONE-SHOT-{sha}"},
               evaluate=lambda folds, **kw: {"verdict": "GO"})
    assert (out["verdict"], out["stage"]) == ("INVALID_RUN", "one_shot_guard")


def test_one_shot_result_is_labelled_real_data_not_synthetic():
    sha = "a" * 40
    out = _run(one_shot={"github_sha": sha, "locked_sha": sha, "confirm": f"G1-ONE-SHOT-{sha}"})
    assert out["evaluation"]["status"] == "ONE_SHOT_REAL_DATA"
    assert BASE["evaluation"]["status"] == "SYNTHETIC_ONLY"


def test_before_fit_hook_failure_stops_before_fit_and_does_not_consume(monkeypatch):
    called = []
    monkeypatch.setattr(rn, "fit_and_assemble", lambda *a, **k: called.append(1))

    def boom():
        raise RuntimeError("push rejected")
    out = _run(before_fit=boom)
    assert (out["verdict"], out["stage"], out["consumed"]) == ("INVALID_RUN", "consume", False)
    assert called == []


def test_before_fit_hook_runs_once_then_run_is_consumed():
    calls = []
    out = _run(before_fit=lambda: calls.append(1))
    assert calls == [1] and out["consumed"] is True and out["stage"] == "evaluate"
    assert len(out["_records"]) == 5 and out["verdict"] == BASE["verdict"]


def test_failure_after_hook_is_consumed(monkeypatch):
    def broken(*a, **k):
        raise ValueError("deterministic fit failure")
    monkeypatch.setattr(rn, "fit_and_assemble", broken)
    out = _run(before_fit=lambda: None)
    assert (out["verdict"], out["stage"], out["consumed"]) == ("INVALID_RUN", "fit_and_assemble", True)


def test_low_n_stops_before_hook(monkeypatch):
    rows = synth_rows(seed=11, signal=1.6)
    pg = synth_pregate(rows, MANIFEST)
    calls = []
    out = _run(rows=rows, pregate=pg, before_fit=lambda: calls.append(1))
    assert out["verdict"] == "INCONCLUSIVE_LOW_N" and calls == [] and out["consumed"] is False
