"""Synthetic tests for G1 bloker B4 assembly (review 6149462691 R1-R5). No market data, no metric, no verdict."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from research.top_risk_radar_v1 import g1_b4_assembly as ga
from research.top_risk_radar_v1 import g1_models as gm
from research.top_risk_radar_v1.g1_b3_loader import B3_FEATURES
from research.top_risk_radar_v1.g1_power_pregate import g1_power_pregate

UTC = timezone.utc
START = datetime(2018, 5, 1, 0, 5, tzinfo=UTC)
END = datetime(2026, 10, 17, 0, 5, tzinfo=UTC)


def synth_rows(start=START, end=END, seed=11, excluded_every=37):
    rng = np.random.default_rng(seed)
    rows, k, i = [], start, 0
    while k <= end:
        base = {"decision_key_utc": k.isoformat(), "decision_at_utc": (k + timedelta(minutes=1)).isoformat()}
        if k + timedelta(minutes=1) + gm.HORIZON > end + timedelta(minutes=1):
            rows.append({**base, "status": "excluded", "reason": "unmatured"})
        elif i % excluded_every == 5:
            rows.append({**base, "status": "excluded", "reason": "missing_minutes_in_horizon"})
        else:
            f = {n: float(rng.normal()) for n in B3_FEATURES}
            z = -2.0 + 1.2 * f["xrp_realized_vol_30d"] - 0.6 * f["xrp_log_return_30d"]
            y = int(rng.random() < 1.0 / (1.0 + np.exp(-z)))
            rows.append({**base, "status": "usable", "features": f, "y": y})
        k += timedelta(days=1)
        i += 1
    return rows


ROWS = synth_rows()
RECORDS = gm.fit_all_folds(ROWS)
BASE = ga.assemble_g1_folds(ROWS, RECORDS, calendar_start=START, calendar_end=END)


def _assemble(rows=None, records=None):
    return ga.assemble_g1_folds(ROWS if rows is None else rows, RECORDS if records is None else records,
                                calendar_start=START, calendar_end=END)


def _recs():
    return copy.deepcopy(RECORDS)


def test_happy_path_all_folds_scored_and_joined():
    assert [a["role"] for a in BASE["fold_audit"]] == ["SCORED"] * 5
    assert [f["name"] for f in BASE["folds"]] == ["2022", "2023", "2024", "2025", "2026"]
    by_key = {r["decision_key_utc"]: r for r in ROWS}
    for f, rec in zip(BASE["folds"], RECORDS):
        assert len(f["y"]) == len(f["p_candidate"]) == len(f["p_reference"]) == rec["n_test"]
        assert f["y"] == [by_key[k]["y"] for k in f["decision_keys_utc"]]
        preds = {p["decision_key_utc"]: p for p in rec["predictions"]}
        assert f["p_candidate"] == [preds[k]["p_b3"] for k in f["decision_keys_utc"]]
        assert f["reference_name"] == rec["reference"]
    a2026 = BASE["fold_audit"][-1]
    assert a2026["excluded_test_rows"]["unmatured"] > 0  # explicit, not silently missing
    assert BASE["calendar_days"] == (END - START).days + 1


def test_episode_counts_match_power_pregate():
    keys = [datetime.fromisoformat(r["decision_key_utc"]) for r in ROWS]
    labels = [None if r["status"] != "usable" else bool(r["y"]) for r in ROWS]
    pre = g1_power_pregate(keys, labels, as_of=END + timedelta(minutes=1))
    pre_by_year = {str(f["test_year"]): f["grouped_positive_episodes"] for f in pre["folds"]}
    for f in BASE["folds"]:
        assert f["grouped_positive_episodes"] == pre_by_year[f["name"]]


def test_deterministic():
    assert _assemble() == BASE


# R1 complete calendar
def test_missing_calendar_day_fails_closed():
    rows = [r for r in ROWS if r["decision_key_utc"] != "2023-06-01T00:05:00+00:00"]
    with pytest.raises(ga.G1AssemblyError, match="calendar incomplete"):
        _assemble(rows=rows)


def test_row_outside_calendar_fails_closed():
    with pytest.raises(ga.G1AssemblyError, match="calendar"):
        ga.assemble_g1_folds(ROWS, RECORDS, calendar_start=START + timedelta(days=1), calendar_end=END)


def test_calendar_checked_before_any_fit(monkeypatch):
    called = []
    monkeypatch.setattr(ga, "fit_all_folds", lambda rows: called.append(1) or RECORDS)
    rows = ROWS[:100] + ROWS[101:]
    with pytest.raises(ga.G1AssemblyError):
        ga.fit_and_assemble(rows, calendar_start=START, calendar_end=END)
    assert called == []


def test_unknown_row_status_fails_closed():
    rows = copy.deepcopy(ROWS)
    rows[10]["status"] = "skipped"
    with pytest.raises(ga.G1AssemblyError, match="row contract"):
        _assemble(rows=rows)


# R2 canonical join keys
def test_missing_prediction_fails_closed():
    recs = _recs()
    recs[1]["predictions"].pop(50)
    recs[1]["n_test"] -= 0  # n_test unchanged => join mismatch must be detected
    with pytest.raises(ga.G1AssemblyError, match="join mismatch"):
        _assemble(records=recs)


def test_duplicate_prediction_fails_closed():
    recs = _recs()
    recs[2]["predictions"][7] = copy.deepcopy(recs[2]["predictions"][6])
    with pytest.raises(ga.G1AssemblyError, match="duplicate prediction key"):
        _assemble(records=recs)


def test_prediction_key_of_excluded_row_fails_closed():
    recs = _recs()
    excl = next(r for r in ROWS if r["status"] == "excluded" and r["decision_key_utc"].startswith("2023"))
    p = dict(recs[1]["predictions"][0], decision_key_utc=excl["decision_key_utc"],
             decision_at_utc=excl["decision_at_utc"])
    recs[1]["predictions"][0] = p
    with pytest.raises(ga.G1AssemblyError, match="join mismatch"):
        _assemble(records=recs)


def test_key_at_identity_mismatch_fails_closed():
    recs = _recs()
    p = recs[0]["predictions"][3]
    p["decision_at_utc"] = (datetime.fromisoformat(p["decision_at_utc"]) + timedelta(minutes=1)).isoformat()
    with pytest.raises(ga.G1AssemblyError, match="decision_at != key"):
        _assemble(records=recs)


def test_join_is_by_key_not_position():
    recs = _recs()
    recs[3]["predictions"].reverse()
    out = _assemble(records=recs)
    assert out["folds"] == BASE["folds"]


# R3 finite predictions
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), None, "0.2", True, 1.5, -0.1])
def test_non_finite_or_out_of_range_candidate_fails_closed(bad):
    recs = _recs()
    recs[0]["predictions"][0]["p_b3"] = bad
    with pytest.raises(ga.G1AssemblyError):
        _assemble(records=recs)


def test_reference_value_must_match_reference_model():
    recs = _recs()
    p = recs[0]["predictions"][0]
    p["p_reference"] = min(0.99, p["p_reference"] + 1e-3)
    with pytest.raises(ga.G1AssemblyError, match="p_reference != "):
        _assemble(records=recs)


# R4 all fold statuses
def test_wrong_fold_count_or_order_or_version_fails_closed():
    with pytest.raises(ga.G1AssemblyError, match="fold records"):
        _assemble(records=_recs()[:-1])
    recs = _recs()
    recs[0], recs[1] = recs[1], recs[0]
    with pytest.raises(ga.G1AssemblyError, match="bounds"):
        _assemble(records=recs)
    recs = _recs()
    recs[2]["version"] = "g1-b1-models-v0"
    with pytest.raises(ga.G1AssemblyError, match="models version"):
        _assemble(records=recs)


@pytest.mark.parametrize("status", ["FITTED", "ok", None, "not_converged_inner_B4_C1.0", "insufficient_class_support_test"])
def test_unknown_fold_status_fails_closed(status):
    recs = _recs()
    recs[1]["status"] = status
    with pytest.raises(ga.G1AssemblyError, match="unknown fold status"):
        _assemble(records=recs)


def test_known_status_whitelist_is_exhaustive_for_fit_fold():
    for s in ("fitted", "insufficient_class_support_validation", "constant_feature_train_B2",
              "not_converged_inner_B3_C0.01", "not_converged_train_B1", "constant_feature_inner_train_B3"):
        assert ga._status_known(s)


def test_tampered_reference_detected_by_fit_sha():
    recs = _recs()
    other = next(m for m in gm.REFERENCE_CANDIDATES if m != recs[0]["reference"])
    recs[0]["reference"] = other
    for p in recs[0]["predictions"]:
        p["p_reference"] = p[f"p_{other.lower()}"]
    with pytest.raises(ga.G1AssemblyError, match="fit_sha256 mismatch"):
        _assemble(records=recs)


def test_reference_not_argmin_validation_brier_fails_even_with_resealed_sha():
    # Freeze v4 D1 (Delta7): a record whose reference is not argmin validation Brier is rejected,
    # even if the fit hash was recomputed after the change.
    recs = _recs()
    other = next(m for m in gm.REFERENCE_CANDIDATES if m != recs[0]["reference"])
    recs[0]["reference"] = other
    for p in recs[0]["predictions"]:
        p["p_reference"] = p[f"p_{other.lower()}"]
    recs[0]["fit_sha256"] = ga._fit_sha(recs[0])
    with pytest.raises(ga.G1AssemblyError, match="argmin validation Brier"):
        _assemble(records=recs)


def test_missing_validation_brier_fails_closed():
    recs = _recs()
    del recs[0]["validation_brier"]
    with pytest.raises(ga.G1AssemblyError, match="fit record incomplete"):
        _assemble(records=recs)


def test_n_test_mismatch_fails_closed():
    recs = _recs()
    recs[4]["n_test"] += 1
    with pytest.raises(ga.G1AssemblyError, match="n_test"):
        _assemble(records=recs)


# R5 no silent fold drop
def test_non_fitted_fold_with_usable_rows_is_invalid_not_dropped():
    recs = _recs()
    recs[2] = {k: v for k, v in recs[2].items()
               if k in ("version", "sklearn", "test_start", "test_end", "n_test")}
    recs[2].update(status="insufficient_class_support_train", predictions=[])
    with pytest.raises(ga.G1AssemblyError, match="R5"):
        _assemble(records=recs)


def test_empty_test_fold_is_explicit_in_audit():
    rows = copy.deepcopy(ROWS)
    for r in rows:
        if r["decision_key_utc"] >= "2026":
            r.pop("features", None)
            r.pop("y", None)
            r.update(status="excluded", reason="unmatured")
    recs = gm.fit_all_folds(rows)
    out = ga.assemble_g1_folds(rows, recs, calendar_start=START, calendar_end=END)
    assert [f["name"] for f in out["folds"]] == ["2022", "2023", "2024", "2025"]
    last = out["fold_audit"][-1]
    assert last["name"] == "2026" and last["role"] == "EMPTY_TEST" and last["usable_test_rows"] == 0
    assert last["calendar_test_rows"] == sum(last["excluded_test_rows"].values()) > 0


def test_empty_test_fold_with_predictions_fails_closed():
    rows = copy.deepcopy(ROWS)
    for r in rows:
        if r["decision_key_utc"] >= "2026":
            r.pop("features", None)
            r.pop("y", None)
            r.update(status="excluded", reason="unmatured")
    recs = gm.fit_all_folds(rows)
    recs[-1]["predictions"] = copy.deepcopy(RECORDS[-1]["predictions"][:1])
    with pytest.raises(ga.G1AssemblyError, match="predictions without usable"):
        ga.assemble_g1_folds(rows, recs, calendar_start=START, calendar_end=END)


def test_invalid_test_label_caught_at_assembly():
    rows = copy.deepcopy(ROWS)
    r = next(r for r in rows if r["status"] == "usable" and r["decision_key_utc"].startswith("2026"))
    r["y"] = 2  # 2026 rows are test-only; B1 never reads test y, so only B4 can catch it
    recs = gm.fit_all_folds(rows)
    with pytest.raises(ga.G1AssemblyError, match="invalid label"):
        ga.assemble_g1_folds(rows, recs, calendar_start=START, calendar_end=END)


# R3b (review 7385828953): predictions are bound to the hashed fit + row features.
@pytest.mark.parametrize("field,delta", [("p_b3", None), ("p_b3", 1e-9), ("p_b1", 1e-6), ("p_b2", -1e-6)])
def test_prediction_mutation_with_unchanged_keys_and_sha_fails_closed(field, delta):
    recs = _recs()
    p = recs[2]["predictions"][10]
    if delta is None:  # ChatGPT static counterexample: p_b3 = 0.123 (0.124 if equal)
        p[field] = 0.124 if p[field] == 0.123 else 0.123
    else:
        p[field] = p[field] + delta
    if recs[2]["reference"] == field[2:].upper():
        p["p_reference"] = p[field]
    assert recs[2]["fit_sha256"] == RECORDS[2]["fit_sha256"]
    with pytest.raises(ga.G1AssemblyError, match="R3b"):
        _assemble(records=recs)


def test_p_m0_mutation_fails_closed():
    recs = _recs()
    p = recs[0]["predictions"][0]
    p["p_m0"] = p["p_m0"] + 1e-6
    if recs[0]["reference"] == "M0":
        p["p_reference"] = p["p_m0"]
    with pytest.raises(ga.G1AssemblyError, match="R3b"):
        _assemble(records=recs)


def test_row_features_changed_after_fit_fails_closed():
    rows = copy.deepcopy(ROWS)
    r = next(r for r in rows if r["status"] == "usable" and r["decision_key_utc"].startswith("2026"))
    r["features"]["xrp_realized_vol_30d"] += 0.5  # test-only row: fits unchanged, inference input changed
    with pytest.raises(ga.G1AssemblyError, match="R3b"):
        ga.assemble_g1_folds(rows, RECORDS, calendar_start=START, calendar_end=END)


def test_fit_block_shape_and_scaler_validated():
    recs = _recs()
    recs[1]["fit"]["B2"]["scaler_std"]["xrp_drawdown_30d"] = 0.0
    with pytest.raises(ga.G1AssemblyError):
        _assemble(records=recs)
    recs = _recs()
    del recs[1]["fit"]["B1"]
    with pytest.raises(ga.G1AssemblyError):
        _assemble(records=recs)


def test_recomputation_order_independent_join_still_holds():
    recs = _recs()
    for r in recs:
        r["predictions"].reverse()
    assert _assemble(records=recs)["folds"] == BASE["folds"]
