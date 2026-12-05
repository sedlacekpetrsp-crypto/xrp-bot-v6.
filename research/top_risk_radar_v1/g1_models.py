"""G1 bloker B1: fit M0/B1/B2/B3 + inner chronological validation (manifest v1 par. 4-5).

PURE / OFFLINE / SYNTHETIC-QA ONLY. No network, no download, no real-data run,
no metrics on test rows, no verdict, no trading. Input = usable rows exactly as
emitted by ``g1_b3_loader.build_g1_rows`` (status, decision_at_utc, features, y).

Frozen contract (manifest v1 par. 4-5, review 7116398159 on PR #77):
  * Models: M0 = train prevalence; B1 = LogReg(rv30); B2 = LogReg(ret7, ret30,
    dd30); B3 = LogReg(9 frozen features). sklearn LogisticRegression, lbfgs, L2.
  * Standardisation (mean, population std) computed ONLY from the rows the model
    is fitted on (inner train for validation, outer train for the final fit).
  * Train eligibility for a cut-off T: decision_at + 336 h + 14 d <= T, applied
    to positives and negatives identically (revision 0326 block B; a fast
    positive near the boundary never enters early). Labels of other rows are
    never read.
  * Inner validation = decisions in the last 365 days of the outer-train span:
    [T - 336 h - 14 d - 365 d, T - 336 h - 14 d]; inner train uses the same
    rule against the validation start. The window is defined by T only, never
    by data.
  * C in {0.01, 0.1, 1, 10} per model by inner-validation log loss; ties -> the
    smaller C (stronger regularisation). Reference = argmin inner-validation mean
    BRIER loss over M0/B1/B2 at their chosen C (manifest v3 Delta7; ties -> M0, B1,
    B2 order, i.e. the simpler model); B3 is never a reference. (v1 par. 5 said log
    loss; Delta7 replaced it before any real-data fit -- freeze manifest v4 D1.)
  * Test rows (T <= decision_at < test_end): only features are read; y is never
    touched, so test outcomes cannot influence scaler, C, coefficients or the
    reference. The verdict/metrics belong to the G1 runner (bloker B4), not here.
  * Fail-closed: structural defects raise ``G1ModelError`` (=> INVALID_RUN);
    a fold whose inner train, validation or outer train lacks both classes, or
    has a constant feature, returns an explicit non-fitted status and NO
    predictions (never imputed, never silently skipped).
"""
from __future__ import annotations

import hashlib
import json
import math
import warnings
from datetime import datetime, timedelta, timezone
from typing import Mapping, Sequence

import numpy as np
import sklearn
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss

from research.top_risk_radar_v1.g1_b3_loader import B1_FEATURES, B2_FEATURES, B3_FEATURES, EXCLUSION_REASONS

UTC = timezone.utc
MINUTE = timedelta(minutes=1)
HORIZON = timedelta(hours=336)
EMBARGO = timedelta(days=14)
VALIDATION_SPAN = timedelta(days=365)
C_GRID = (0.01, 0.1, 1.0, 10.0)
MAX_ITER = 1000
MODEL_FEATURES = {"B1": B1_FEATURES, "B2": B2_FEATURES, "B3": B3_FEATURES}
REFERENCE_CANDIDATES = ("M0", "B1", "B2")
TEST_YEARS = (2022, 2023, 2024, 2025, 2026)
MODELS_VERSION = "g1-b1-models-v2"  # v2: reference by validation Brier (Delta7, D1)


class G1ModelError(ValueError):
    """Structural input defect => G1 INVALID_RUN (never a per-fold status)."""


def _utc(text, field: str = "decision_at_utc") -> datetime:
    if not isinstance(text, str):
        raise G1ModelError(f"missing or non-string {field}")
    try:
        value = datetime.fromisoformat(text)
    except ValueError as exc:
        raise G1ModelError(f"bad {field} {text!r}") from exc
    if value.utcoffset() != timedelta(0):
        raise G1ModelError(f"{field} must be UTC")
    return value.astimezone(UTC)


def _prepare(rows: Sequence[Mapping]) -> list[tuple[datetime, Mapping]]:
    """Validate the loader contract for EVERY row, then return usable rows sorted by decision_at.

    Review 7301278019 (MAJOR): status is a closed whitelist {usable, excluded}; an
    excluded row needs a known loader reason; identity = decision_key_utc (the
    output join key) with decision_at_utc == key + 1 min, both unique over all rows.
    Any violation raises G1ModelError, so a defect can never silently change the cohort.
    """
    out, seen_at, seen_key = [], set(), set()
    for row in rows:
        if not isinstance(row, Mapping):
            raise G1ModelError("row is not a mapping")
        key = _utc(row.get("decision_key_utc"), "decision_key_utc")
        d = _utc(row.get("decision_at_utc"))
        if d != key + MINUTE:
            raise G1ModelError(f"decision_at != decision_key + 1 min at {key.isoformat()}")
        if key in seen_key or d in seen_at:
            raise G1ModelError(f"duplicate decision {key.isoformat()}")
        seen_key.add(key)
        seen_at.add(d)
        status = row.get("status")
        if status == "excluded":
            if row.get("reason") not in EXCLUSION_REASONS:
                raise G1ModelError(f"unknown exclusion reason at {key.isoformat()}")
            continue  # excluded rows carry no label and never enter a fit
        if status != "usable":
            raise G1ModelError(f"unknown status {status!r} at {key.isoformat()}")
        feats = row.get("features")
        if not isinstance(feats, Mapping) or tuple(sorted(feats)) != tuple(sorted(B3_FEATURES)):
            raise G1ModelError(f"feature set mismatch at {d.isoformat()}")
        for k in B3_FEATURES:
            v = feats[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise G1ModelError(f"non-finite feature {k} at {d.isoformat()}")
        out.append((d, row))
    out.sort(key=lambda t: t[0])
    return out


def _label(row: Mapping, d: datetime) -> int:
    y = row.get("y")
    if type(y) is not int or y not in (0, 1):
        raise G1ModelError(f"invalid label at {d.isoformat()}")
    return y


def _eligible(prepared, cutoff: datetime, start: datetime | None = None):
    """Rows whose full horizon + embargo ends at or before ``cutoff``."""
    return [(d, r) for d, r in prepared
            if d + HORIZON + EMBARGO <= cutoff and (start is None or d >= start)]


def _xy(block, features, with_y: bool):
    x = np.array([[float(r["features"][k]) for k in features] for _, r in block], dtype=float)
    y = np.array([_label(r, d) for d, r in block], dtype=int) if with_y else None
    return x, y


def _fit_logreg(x, y, c: float):
    mean = x.mean(axis=0)
    std = x.std(axis=0)  # population std, train rows only
    if np.any(std == 0.0):
        return None
    model = LogisticRegression(C=c, solver="lbfgs", max_iter=MAX_ITER)
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        try:
            model.fit((x - mean) / std, y)
        except ConvergenceWarning:
            return {"converged": False}
    return {"converged": True, "model": model, "mean": mean, "std": std}


def _predict(fit, x):
    return fit["model"].predict_proba((x - fit["mean"]) / fit["std"])[:, 1]


def _ll(y, p) -> float:
    return float(log_loss(y, p, labels=[0, 1]))


def _brier(y, p) -> float:
    return float(np.mean((np.asarray(p, dtype=float) - y) ** 2))


def _both_classes(y) -> bool:
    return y is not None and len(y) > 0 and 0 < int(y.sum()) < len(y)


def fit_fold(rows: Sequence[Mapping], test_start: datetime, test_end: datetime) -> dict:
    """Fit one expanding-window fold; return selection record + test predictions (no test metrics)."""
    if test_start.utcoffset() != timedelta(0) or test_end.utcoffset() != timedelta(0) or test_end <= test_start:
        raise G1ModelError("bad fold bounds")
    prepared = _prepare(rows)
    val_end = test_start - HORIZON - EMBARGO           # last admissible outer-train decision
    val_start = val_end - VALIDATION_SPAN
    outer = _eligible(prepared, test_start)
    val = [(d, r) for d, r in outer if d >= val_start]
    inner = _eligible(prepared, val_start)
    test = [(d, r) for d, r in prepared if test_start <= d < test_end]
    rec = {"version": MODELS_VERSION, "sklearn": sklearn.__version__, "test_start": test_start.isoformat(),
           "test_end": test_end.isoformat(), "validation_window": [val_start.isoformat(), val_end.isoformat()],
           "n_inner_train": len(inner), "n_validation": len(val), "n_train": len(outer), "n_test": len(test),
           "n_comparisons": {"reference_candidates": len(REFERENCE_CANDIDATES), "c_grid_per_model": len(C_GRID)},
           "predictions": []}
    x_in_all, y_in = _xy(inner, B3_FEATURES, True)
    x_val_all, y_val = _xy(val, B3_FEATURES, True)
    x_tr_all, y_tr = _xy(outer, B3_FEATURES, True)
    rec.update(pos_inner_train=int(y_in.sum()) if len(inner) else 0,
               pos_validation=int(y_val.sum()) if len(val) else 0,
               pos_train=int(y_tr.sum()) if len(outer) else 0)
    for name, y in (("inner_train", y_in), ("validation", y_val), ("train", y_tr)):
        if not _both_classes(y):
            rec["status"] = f"insufficient_class_support_{name}"
            return rec
    idx = {k: i for i, k in enumerate(B3_FEATURES)}

    def cols(x, feats):
        return x[:, [idx[k] for k in feats]]

    # Inner validation: M0 + C grid per model (validation labels only, never test).
    p_m0_inner = float(y_in.mean())
    p_val_m0 = np.full(len(y_val), p_m0_inner)
    val_ll = {"M0": _ll(y_val, p_val_m0)}
    val_brier = {"M0": _brier(y_val, p_val_m0)}
    grid, chosen, val_pred = {}, {}, {}
    for m, feats in MODEL_FEATURES.items():
        grid[m] = {}
        for c in C_GRID:
            fit = _fit_logreg(cols(x_in_all, feats), y_in, c)
            if fit is None:
                rec["status"] = f"constant_feature_inner_train_{m}"
                return rec
            if not fit["converged"]:
                rec["status"] = f"not_converged_inner_{m}_C{c}"
                return rec
            p_val = _predict(fit, cols(x_val_all, feats))
            grid[m][repr(c)] = _ll(y_val, p_val)
            val_pred.setdefault(m, {})[repr(c)] = p_val
        best = min(C_GRID, key=lambda c: (grid[m][repr(c)], c))
        chosen[m] = best
        val_ll[m] = grid[m][repr(best)]
        val_brier[m] = _brier(y_val, val_pred[m][repr(best)])
    reference = min(REFERENCE_CANDIDATES, key=lambda m: (val_brier[m], REFERENCE_CANDIDATES.index(m)))
    rec.update(validation_log_loss_grid=grid, validation_log_loss=val_ll, validation_brier=val_brier,
               chosen_C=chosen, reference=reference, reference_rule="argmin_validation_brier_delta7")

    # Final refit on the full outer train with the chosen C; scaler from outer train only.
    p_m0 = float(y_tr.mean())
    finals, coefs = {}, {}
    for m, feats in MODEL_FEATURES.items():
        fit = _fit_logreg(cols(x_tr_all, feats), y_tr, chosen[m])
        if fit is None:
            rec["status"] = f"constant_feature_train_{m}"
            return rec
        if not fit["converged"]:
            rec["status"] = f"not_converged_train_{m}"
            return rec
        finals[m] = fit
        coefs[m] = {"intercept": float(fit["model"].intercept_[0]),
                    "coef_standardised": dict(zip(feats, map(float, fit["model"].coef_[0]))),
                    "scaler_mean": dict(zip(feats, map(float, fit["mean"]))),
                    "scaler_std": dict(zip(feats, map(float, fit["std"])))}
    rec.update(m0_probability=p_m0, fit=coefs)
    rec["fit_sha256"] = hashlib.sha256(json.dumps(
        {k: rec[k] for k in ("validation_log_loss_grid", "validation_brier", "chosen_C", "reference",
                             "m0_probability", "fit")},
        sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    if test:
        x_te_all, _ = _xy(test, B3_FEATURES, False)  # y of test rows is never read
        preds = {"M0": np.full(len(test), p_m0)}
        for m, feats in MODEL_FEATURES.items():
            preds[m] = _predict(finals[m], cols(x_te_all, feats))
        for i, (d, r) in enumerate(test):
            rec["predictions"].append({"decision_key_utc": r["decision_key_utc"], "decision_at_utc": d.isoformat(),
                                       **{f"p_{m.lower()}": float(preds[m][i]) for m in preds},
                                       "p_reference": float(preds[reference][i])})
    rec["status"] = "fitted"
    return rec


def g1_folds(last_year: int = 2026) -> list[tuple[datetime, datetime]]:
    """Calendar-year test folds (manifest v1 par. 4); maturity is enforced by the loader (unmatured rows)."""
    return [(datetime(y, 1, 1, tzinfo=UTC), datetime(y + 1, 1, 1, tzinfo=UTC)) for y in TEST_YEARS if y <= last_year]


def fit_all_folds(rows: Sequence[Mapping]) -> list[dict]:
    return [fit_fold(rows, s, e) for s, e in g1_folds()]
