"""Synthetic unit tests for G1 bloker B1 (g1_models). No market data, no metrics on test rows."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from research.top_risk_radar_v1 import g1_models as gm
from research.top_risk_radar_v1.baselines import LabelRow, fit_m0
from research.top_risk_radar_v1.g1_b3_loader import B3_FEATURES

UTC = timezone.utc
T2024 = datetime(2024, 1, 1, tzinfo=UTC)
T2025 = datetime(2025, 1, 1, tzinfo=UTC)


def synth_rows(start=datetime(2018, 5, 1, tzinfo=UTC), end=datetime(2026, 10, 18, tzinfo=UTC), seed=7):
    rng = np.random.default_rng(seed)
    rows, d = [], start
    while d < end:
        f = {k: float(rng.normal()) for k in B3_FEATURES}
        z = -2.0 + 1.2 * f["xrp_realized_vol_30d"] - 0.6 * f["xrp_log_return_30d"]
        y = int(rng.random() < 1.0 / (1.0 + np.exp(-z)))
        key = d.replace(hour=0, minute=5)
        rows.append({"decision_key_utc": key.isoformat(), "decision_at_utc": (key + timedelta(minutes=1)).isoformat(),
                     "status": "usable", "features": f, "y": y})
        d += timedelta(days=1)
    return rows


ROWS = synth_rows()


def _at(row):
    return datetime.fromisoformat(row["decision_at_utc"])


def _fit_part(rec):
    return {k: rec[k] for k in ("chosen_C", "reference", "fit", "m0_probability", "validation_log_loss_grid",
                                "fit_sha256")}


def test_deterministic_and_fitted():
    a = gm.fit_fold(ROWS, T2024, T2025)
    b = gm.fit_fold(copy.deepcopy(ROWS), T2024, T2025)
    assert a["status"] == "fitted" and a == b
    assert a["n_test"] == 366 and len(a["predictions"]) == 366
    assert set(a["chosen_C"]) == {"B1", "B2", "B3"} and all(c in gm.C_GRID for c in a["chosen_C"].values())


def test_test_rows_never_influence_fit():
    base = gm.fit_fold(ROWS, T2024, T2025)
    rows = copy.deepcopy(ROWS)
    for r in rows:
        if _at(r) >= T2024:
            r["y"] = "NOT-READ"  # an invalid label would raise if it were ever read
            r["features"] = {k: v * 50.0 + 3.0 for k, v in r["features"].items()}
    pert = gm.fit_fold(rows, T2024, T2025)
    assert _fit_part(pert) == _fit_part(base)
    assert [p["p_b3"] for p in pert["predictions"]] != [p["p_b3"] for p in base["predictions"]]


def test_purge_embargo_zone_excluded_and_boundary_exact():
    cutoff = T2024 - gm.HORIZON - gm.EMBARGO
    base = gm.fit_fold(ROWS, T2024, T2025)
    rows = copy.deepcopy(ROWS)
    for r in rows:
        if cutoff < _at(r) < T2024:  # purge/embargo zone: labels unknowable at T
            r["y"] = 1 - r["y"]
            r["features"] = {k: 9.0 for k in r["features"]}
    assert _fit_part(gm.fit_fold(rows, T2024, T2025)) == _fit_part(base)
    # A row exactly at d + 336 h + 14 d == T is eligible; one minute later it is not.
    edge = [{"decision_key_utc": (cutoff - timedelta(minutes=1)).isoformat(), "decision_at_utc": cutoff.isoformat(),
             "status": "usable", "y": 1,
             "features": {k: 0.0 for k in B3_FEATURES}}]
    late = [dict(edge[0], decision_key_utc=cutoff.isoformat(), decision_at_utc=(cutoff + timedelta(minutes=1)).isoformat())]
    prep = gm._prepare(edge + late)
    assert [d for d, _ in gm._eligible(prep, T2024)] == [cutoff]


def test_fast_positive_with_incomplete_horizon_never_in_train():
    # Block B: a positive that hit early, horizon not complete before T + embargo, must not enter train.
    rows = copy.deepcopy(ROWS)
    fast = T2024 - timedelta(days=3) + timedelta(minutes=6)
    rows = [r for r in rows if _at(r).date() != fast.date()]
    rows.append({"decision_key_utc": (fast - timedelta(minutes=1)).isoformat(), "decision_at_utc": fast.isoformat(),
                 "tag": "fast", "status": "usable", "y": 1,
                 "label_available_at": (fast + timedelta(hours=2)).isoformat(),
                 "features": {k: 25.0 for k in B3_FEATURES}})
    rec = gm.fit_fold(rows, T2024, T2025)
    clean = gm.fit_fold([r for r in rows if r.get("tag") != "fast"], T2024, T2025)
    assert _fit_part(rec) == _fit_part(clean)


def test_c_selected_by_validation_only_and_reference_rule():
    rec = gm.fit_fold(ROWS, T2024, T2025)
    for m, c in rec["chosen_C"].items():
        grid = rec["validation_log_loss_grid"][m]
        assert grid[repr(c)] == min(grid.values())
    vl = rec["validation_log_loss"]
    vb = rec["validation_brier"]
    assert rec["reference"] in gm.REFERENCE_CANDIDATES  # B3 is never the reference
    # Delta7 / freeze v4 D1: reference = argmin inner-validation Brier (ties -> M0, B1, B2)
    assert rec["reference_rule"] == "argmin_validation_brier_delta7"
    assert vb[rec["reference"]] == min(vb[m] for m in gm.REFERENCE_CANDIDATES)
    # Perturbing ONLY inner-train-excluded validation labels changes selection inputs (validation is used) ...
    val_start, val_end = (datetime.fromisoformat(x) for x in rec["validation_window"])
    rows = copy.deepcopy(ROWS)
    for r in rows:
        if val_start <= _at(r) <= val_end:
            r["y"] = 1 - r["y"]
    assert gm.fit_fold(rows, T2024, T2025)["validation_log_loss"] != vl


def test_scaler_from_train_only():
    rec = gm.fit_fold(ROWS, T2024, T2025)
    train = [r for r in ROWS if _at(r) + gm.HORIZON + gm.EMBARGO <= T2024]
    x = np.array([r["features"]["xrp_realized_vol_30d"] for r in train])
    assert rec["fit"]["B1"]["scaler_mean"]["xrp_realized_vol_30d"] == pytest.approx(x.mean(), abs=1e-12)
    assert rec["fit"]["B1"]["scaler_std"]["xrp_realized_vol_30d"] == pytest.approx(x.std(), abs=1e-12)
    assert rec["n_train"] == len(train)


def test_m0_matches_baselines_fit_m0():
    rec = gm.fit_fold(ROWS, T2024, T2025)
    # fit_m0 has no embargo and a strict cut-off: shift by the embargo and one minute to get the same set.
    lab = [LabelRow(_at(r), _at(r) + gm.HORIZON, r["y"]) for r in ROWS if _at(r) < T2024]
    m0 = fit_m0(lab, target="downside", test_start=T2024 - gm.EMBARGO + timedelta(minutes=1))
    assert m0["n_train"] == rec["n_train"] and m0["probability"] == pytest.approx(rec["m0_probability"])


def test_predictions_only_in_test_window_and_ordered():
    rec = gm.fit_fold(ROWS, T2024, T2025)
    ds = [datetime.fromisoformat(p["decision_at_utc"]) for p in rec["predictions"]]
    assert ds == sorted(ds) and all(T2024 <= d < T2025 for d in ds)
    for p in rec["predictions"]:
        assert 0.0 < p["p_b3"] < 1.0 and p["p_reference"] == p[f"p_{rec['reference'].lower()}"]


def test_single_class_fold_fails_closed_without_predictions():
    rows = copy.deepcopy(ROWS)
    for r in rows:
        r["y"] = 0
    rec = gm.fit_fold(rows, T2024, T2025)
    assert rec["status"].startswith("insufficient_class_support") and rec["predictions"] == []


def test_constant_feature_fails_closed():
    rows = copy.deepcopy(ROWS)
    for r in rows:
        r["features"]["xrp_realized_vol_30d"] = 0.5
    rec = gm.fit_fold(rows, T2024, T2025)
    assert rec["status"].startswith("constant_feature") and rec["predictions"] == []


@pytest.mark.parametrize("mutate", [
    lambda r: r["features"].__setitem__("xrp_log_return_1d", float("nan")),
    lambda r: r["features"].pop("btc_realized_vol_30d"),
    lambda r: r.__setitem__("decision_at_utc", "2020-01-01T00:06:00"),
])
def test_structural_defects_raise(mutate):
    rows = copy.deepcopy(ROWS)
    mutate(rows[100])
    with pytest.raises(gm.G1ModelError):
        gm.fit_fold(rows, T2024, T2025)


def test_duplicate_decision_and_invalid_train_label_raise():
    with pytest.raises(gm.G1ModelError):
        gm.fit_fold(ROWS + [copy.deepcopy(ROWS[50])], T2024, T2025)
    rows = copy.deepcopy(ROWS)
    rows[50]["y"] = True
    with pytest.raises(gm.G1ModelError):
        gm.fit_fold(rows, T2024, T2025)


def test_excluded_rows_ignored():
    rows = copy.deepcopy(ROWS) + [{"decision_key_utc": "2019-01-01T00:05:00+00:00", "decision_at_utc": "2019-01-01T00:06:00+00:00",
                                   "status": "excluded", "reason": "missing_minutes_in_horizon"}]
    rows = [r for r in rows if not (r["status"] == "usable" and r["decision_at_utc"].startswith("2019-01-01"))]
    assert gm.fit_fold(rows, T2024, T2025)["status"] == "fitted"


def test_all_folds_expanding():
    recs = gm.fit_all_folds(ROWS)
    assert [r["test_start"][:4] for r in recs] == ["2022", "2023", "2024", "2025", "2026"]
    assert all(r["status"] == "fitted" for r in recs)
    ntr = [r["n_train"] for r in recs]
    assert ntr == sorted(ntr) and len(set(ntr)) == len(ntr)


# Review 7301278019 (kolo 2): closed status whitelist, identity by decision_key_utc, KeyError -> G1ModelError.
@pytest.mark.parametrize("mutate", [
    lambda r: r.__setitem__("status", "Usable"),
    lambda r: r.pop("status"),
    lambda r: r.__setitem__("status", None),
    lambda r: r.update(status="excluded", reason="made_up"),
    lambda r: r.update(status="excluded", reason=None),
    lambda r: r.pop("decision_key_utc"),
    lambda r: r.pop("decision_at_utc"),
    lambda r: r.__setitem__("decision_key_utc", 12345),
    lambda r: r.__setitem__("decision_key_utc", "2020-02-30T00:05:00+00:00"),
    lambda r: r.__setitem__("decision_key_utc", r["decision_at_utc"]),  # at != key + 1 min
])
def test_loader_contract_violations_raise(mutate):
    rows = copy.deepcopy(ROWS)
    mutate(rows[100])
    with pytest.raises(gm.G1ModelError):
        gm.fit_fold(rows, T2024, T2025)


def test_duplicate_key_with_different_status_raises():
    dup = {"decision_key_utc": ROWS[200]["decision_key_utc"], "decision_at_utc": ROWS[200]["decision_at_utc"],
           "status": "excluded", "reason": "unmatured"}
    with pytest.raises(gm.G1ModelError):
        gm.fit_fold(copy.deepcopy(ROWS) + [dup], T2024, T2025)


def test_non_mapping_row_raises():
    with pytest.raises(gm.G1ModelError):
        gm.fit_fold(copy.deepcopy(ROWS) + [["not", "a", "row"]], T2024, T2025)


def test_all_known_exclusion_reasons_accepted_and_ignored():
    rows = copy.deepcopy(ROWS)
    for i, reason in enumerate(gm.EXCLUSION_REASONS):
        rows[300 + i] = {"decision_key_utc": rows[300 + i]["decision_key_utc"],
                         "decision_at_utc": rows[300 + i]["decision_at_utc"], "status": "excluded", "reason": reason}
    rec = gm.fit_fold(rows, T2024, T2025)
    assert rec["status"] == "fitted" and rec["n_train"] == gm.fit_fold(ROWS, T2024, T2025)["n_train"] - len(gm.EXCLUSION_REASONS)



def test_reference_brier_is_recomputable_and_tie_prefers_simpler(monkeypatch):
    # D1: validation_brier[m] is the mean squared error of the chosen-C model on validation rows.
    rec = gm.fit_fold(ROWS, T2024, T2025)
    assert set(rec["validation_brier"]) == {"M0", "B1", "B2", "B3"}
    assert all(0.0 < v < 1.0 for v in rec["validation_brier"].values())
    # Tie: force identical Brier for all candidates -> M0 (simplest) must be chosen.
    monkeypatch.setattr(gm, "_brier", lambda y, p: 0.25)
    assert gm.fit_fold(ROWS, T2024, T2025)["reference"] == "M0"


def test_reference_follows_brier_not_log_loss(monkeypatch):
    # Mutant guard: if selection used log loss, making B2 best on Brier only would not select B2.
    real = gm._brier
    calls = {"n": 0}

    def fake(y, p):
        calls["n"] += 1
        # order of calls: M0, then chosen-C B1, B2, B3 -> make B2 (3rd call) strictly best
        return 0.0001 if calls["n"] == 3 else real(y, p) + 0.5
    monkeypatch.setattr(gm, "_brier", fake)
    assert gm.fit_fold(ROWS, T2024, T2025)["reference"] == "B2"
