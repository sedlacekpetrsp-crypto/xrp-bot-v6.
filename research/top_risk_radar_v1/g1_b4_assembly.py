"""G1 bloker B4 (assembly half): loader rows + B1 fold records -> runner fold inputs.

PURE / OFFLINE / SYNTHETIC-QA ONLY. No network, no download, no real-data run,
no metric, no verdict, no trading. The evaluation half (BSS, CBB CI, verdict
order) is ``research/g1_power_preflight/g1_runner_skeleton.evaluate_g1``; this
module only builds its ``folds`` argument and fails closed on every defect that
review 6149462691 (PR #83, ChatGPT, 2026-12-02) requires B4 to check:

  R1 complete calendar   -- every UTC day in [calendar_start, calendar_end] has
                            exactly one loader row (usable or excluded with a
                            known reason); no row outside the interval.
  R2 canonical join keys -- predictions join labels ONLY via decision_key_utc;
                            decision_at_utc must agree; the set of predicted
                            keys must equal the set of usable test rows of the
                            fold exactly (no missing, no extra, no duplicate).
  R3 finite predictions  -- every p_* is a finite real; candidate in [0, 1],
                            reference in (0, 1); p_reference == p_<reference>.
  R3b recomputed preds   -- (review 7385828953, ChatGPT 2026-12-03) every
                            p_b1/p_b2/p_b3 is recomputed from the hashed fit
                            (intercept, standardised coef, scaler) and the
                            row's features; |stored - recomputed| <= 1e-12,
                            p_m0 == m0_probability exactly. A prediction can
                            therefore only be what the fit_sha256-bound model
                            implies for these features (hash alone is not
                            proof of inference).
  R4 all fold statuses   -- one record per frozen calendar fold (g1_folds), in
                            order, bounds and MODELS_VERSION identical; status
                            is a closed whitelist; fit_sha256 recomputes.
  R5 no silent fold drop -- a non-fitted fold with >= 1 usable test row is an
                            INVALID_RUN (it cannot be scored and must not
                            vanish); a fold with 0 usable test rows is kept in
                            the audit as EMPTY_TEST with its row counts and is
                            the ONLY fold kind not passed to the evaluator.

Any violation raises ``G1AssemblyError`` (=> INVALID_RUN). Labels are read only
here, after all fits are complete (B1 never reads test y).
"""
from __future__ import annotations

import hashlib
import json
import math
import numbers
from datetime import datetime, timedelta, timezone
from typing import Mapping, Sequence

from research.top_risk_radar_v1.episodes import group_positive_episodes
from research.top_risk_radar_v1.g1_b3_loader import EXCLUSION_REASONS, rows_sha256
from research.top_risk_radar_v1.g1_calendar_coverage import missing_g1_decision_days
from research.top_risk_radar_v1.g1_models import (
    MODELS_VERSION, REFERENCE_CANDIDATES, G1ModelError, _prepare, fit_all_folds, g1_folds,
)
from research.top_risk_radar_v1.g1_power_pregate import G1_EPISODE_SEPARATION

UTC = timezone.utc
MINUTE = timedelta(minutes=1)
ASSEMBLY_VERSION = "g1-b4-assembly-v1"
CANDIDATE = "B3"
PRED_FIELDS = ("p_m0", "p_b1", "p_b2", "p_b3", "p_reference")
# Closed whitelist of fit_fold statuses (g1_models.fit_fold).
_FIXED_STATUSES = {"fitted"} | {f"insufficient_class_support_{n}" for n in ("inner_train", "validation", "train")}
_PREFIX_STATUSES = ("constant_feature_inner_train_", "constant_feature_train_", "not_converged_train_")
_MODELS = ("B1", "B2", "B3")
RECOMPUTE_ABS_TOL = 1e-12


class G1AssemblyError(ValueError):
    """Any B4 assembly defect => G1 INVALID_RUN."""


def _status_known(status) -> bool:
    if not isinstance(status, str):
        return False
    if status in _FIXED_STATUSES:
        return True
    if any(status == p + m for p in _PREFIX_STATUSES for m in _MODELS):
        return True
    if status.startswith("not_converged_inner_"):
        m, _, c = status[len("not_converged_inner_"):].partition("_C")
        return m in _MODELS and c in {repr(x) for x in (0.01, 0.1, 1.0, 10.0)}
    return False


def _key(text, field="decision_key_utc") -> datetime:
    if not isinstance(text, str):
        raise G1AssemblyError(f"missing or non-string {field}")
    try:
        v = datetime.fromisoformat(text)
    except ValueError as exc:
        raise G1AssemblyError(f"bad {field} {text!r}") from exc
    if v.utcoffset() != timedelta(0):
        raise G1AssemblyError(f"{field} must be UTC")
    return v.astimezone(UTC)


def _finite(x, label: str) -> float:
    if isinstance(x, bool) or not isinstance(x, numbers.Real):
        raise G1AssemblyError(f"{label}: non-real prediction")
    v = float(x)
    if not math.isfinite(v):
        raise G1AssemblyError(f"{label}: non-finite prediction")
    return v


def _fit_sha(rec: Mapping) -> str:
    part = {k: rec[k] for k in ("validation_log_loss_grid", "validation_brier", "chosen_C", "reference",
                                "m0_probability", "fit")}
    return hashlib.sha256(json.dumps(part, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _recompute_models(rec: Mapping, name: str) -> dict:
    """Validate the hashed fit block and return {model: (features, intercept, coef, mean, std)}."""
    from research.top_risk_radar_v1.g1_models import MODEL_FEATURES
    fit = rec.get("fit")
    if not isinstance(fit, Mapping) or set(fit) != set(_MODELS):
        raise G1AssemblyError(f"{name}: fit block must contain exactly {_MODELS} (R3b)")
    out = {}
    for m in _MODELS:
        feats = MODEL_FEATURES[m]
        blk = fit[m]
        parts = []
        for part in ("coef_standardised", "scaler_mean", "scaler_std"):
            d = blk.get(part) if isinstance(blk, Mapping) else None
            if not isinstance(d, Mapping) or set(d) != set(feats):
                raise G1AssemblyError(f"{name}: fit {m}.{part} feature set mismatch (R3b)")
            parts.append([_finite(d[k], f"{name} fit {m}.{part}.{k}") for k in feats])
        if any(v <= 0.0 for v in parts[2]):
            raise G1AssemblyError(f"{name}: fit {m} scaler_std must be > 0 (R3b)")
        out[m] = (feats, _finite(blk.get("intercept"), f"{name} fit {m}.intercept"), *parts)
    return out


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def _recompute(models: dict, features: Mapping) -> dict:
    out = {}
    for m, (feats, b0, coef, mean, std) in models.items():
        z = math.fsum([b0] + [c * (float(features[k]) - mu) / sd for k, c, mu, sd in zip(feats, coef, mean, std)])
        out[f"p_{m.lower()}"] = _sigmoid(z)
    return out


def _check_calendar(rows: Sequence[Mapping], start: datetime, end: datetime) -> dict:
    """R1: one row per UTC day in [start, end]; structural row contract re-validated via B1 _prepare."""
    try:
        _prepare(rows)  # status whitelist, reasons, key/at identity, uniqueness, finite features
    except G1ModelError as exc:
        raise G1AssemblyError(f"row contract: {exc}") from exc
    keys = sorted(_key(r["decision_key_utc"]) for r in rows)
    try:
        missing = missing_g1_decision_days(keys, start=start, end=end)
    except ValueError as exc:
        raise G1AssemblyError(f"calendar: {exc}") from exc
    if missing:
        raise G1AssemblyError(f"calendar incomplete: {len(missing)} missing UTC days; first={missing[0].isoformat()}")
    return {"calendar_start": start.isoformat(), "calendar_end": end.isoformat(), "calendar_days": len(keys)}


def assemble_g1_folds(rows: Sequence[Mapping], records: Sequence[Mapping], *,
                      calendar_start: datetime, calendar_end: datetime) -> dict:
    """Return {"folds": [...evaluate_g1 inputs...], "fold_audit": [...], ...}; raise G1AssemblyError otherwise."""
    cal = _check_calendar(rows, calendar_start, calendar_end)
    by_key = {_key(r["decision_key_utc"]): r for r in rows}
    frozen = g1_folds()
    if len(records) != len(frozen):
        raise G1AssemblyError(f"{len(records)} fold records, expected {len(frozen)} (R4)")
    folds, audit = [], []
    for (t0, t1), rec in zip(frozen, records):
        if not isinstance(rec, Mapping):
            raise G1AssemblyError("fold record is not a mapping")
        name = str(t0.year)
        if rec.get("version") != MODELS_VERSION:
            raise G1AssemblyError(f"{name}: models version {rec.get('version')!r} != {MODELS_VERSION}")
        if rec.get("test_start") != t0.isoformat() or rec.get("test_end") != t1.isoformat():
            raise G1AssemblyError(f"{name}: fold bounds differ from frozen calendar folds (R4)")
        status = rec.get("status")
        if not _status_known(status):
            raise G1AssemblyError(f"{name}: unknown fold status {status!r} (R4)")
        # Calendar rows of this test year, by decision_at in [t0, t1) (same rule as fit_fold).
        test_rows = [(k, r) for k, r in sorted(by_key.items()) if t0 <= k + MINUTE < t1]
        usable = [(k, r) for k, r in test_rows if r["status"] == "usable"]
        excluded = {reason: 0 for reason in EXCLUSION_REASONS}
        for _, r in test_rows:
            if r["status"] == "excluded":
                excluded[r["reason"]] += 1
        if rec.get("n_test") != len(usable):
            raise G1AssemblyError(f"{name}: record n_test {rec.get('n_test')!r} != {len(usable)} usable test rows")
        preds = rec.get("predictions")
        if not isinstance(preds, list):
            raise G1AssemblyError(f"{name}: predictions must be a list")
        entry = {"name": name, "status": status, "calendar_test_rows": len(test_rows),
                 "usable_test_rows": len(usable), "excluded_test_rows": excluded}
        if not usable:
            if preds:
                raise G1AssemblyError(f"{name}: predictions without usable test rows")
            audit.append({**entry, "role": "EMPTY_TEST"})          # R5: explicit, never silent
            continue
        if status != "fitted":
            raise G1AssemblyError(f"{name}: status {status} with {len(usable)} usable test rows (R5)")
        ref = rec.get("reference")
        if ref not in REFERENCE_CANDIDATES:
            raise G1AssemblyError(f"{name}: reference {ref!r} not in {REFERENCE_CANDIDATES}")
        try:
            sha_ok = rec.get("fit_sha256") == _fit_sha(rec)
        except (KeyError, TypeError, ValueError) as exc:
            raise G1AssemblyError(f"{name}: fit record incomplete ({exc})") from exc
        if not sha_ok:
            raise G1AssemblyError(f"{name}: fit_sha256 mismatch (record altered after selection)")
        vb = rec.get("validation_brier")
        if not isinstance(vb, Mapping) or any(m not in vb for m in REFERENCE_CANDIDATES):
            raise G1AssemblyError(f"{name}: validation_brier missing for reference candidates (D1)")
        rule_ref = min(REFERENCE_CANDIDATES,
                       key=lambda m: (_finite(vb[m], f"{name} validation_brier {m}"), REFERENCE_CANDIDATES.index(m)))
        if ref != rule_ref:
            raise G1AssemblyError(f"{name}: reference {ref} != argmin validation Brier {rule_ref} (Delta7/D1)")
        models = _recompute_models(rec, name)
        p_m0 = _finite(rec.get("m0_probability"), f"{name} m0_probability")
        # R2: canonical join on decision_key_utc.
        joined = {}
        for p in preds:
            if not isinstance(p, Mapping):
                raise G1AssemblyError(f"{name}: prediction is not a mapping")
            k = _key(p.get("decision_key_utc"))
            if k in joined:
                raise G1AssemblyError(f"{name}: duplicate prediction key {k.isoformat()} (R2)")
            if _key(p.get("decision_at_utc"), "decision_at_utc") != k + MINUTE:
                raise G1AssemblyError(f"{name}: decision_at != key + 1 min at {k.isoformat()} (R2)")
            vals = {f: _finite(p.get(f), f"{name} {f} {k.isoformat()}") for f in PRED_FIELDS}   # R3
            if not all(0.0 <= v <= 1.0 for v in vals.values()):
                raise G1AssemblyError(f"{name}: probability outside [0,1] at {k.isoformat()} (R3)")
            if not 0.0 < vals["p_reference"] < 1.0:
                raise G1AssemblyError(f"{name}: reference probability not in (0,1) at {k.isoformat()} (R3)")
            if vals["p_reference"] != vals[f"p_{ref.lower()}"]:
                raise G1AssemblyError(f"{name}: p_reference != p_{ref.lower()} at {k.isoformat()} (R3)")
            joined[k] = vals
        want = {k for k, _ in usable}
        if set(joined) != want:
            miss, extra = sorted(want - set(joined)), sorted(set(joined) - want)
            raise G1AssemblyError(f"{name}: join mismatch, missing={len(miss)} extra={len(extra)} (R2)")
        # R3b: each stored prediction must equal the hashed model applied to the row's own features.
        for k, r in usable:
            vals = joined[k]
            if vals["p_m0"] != p_m0:
                raise G1AssemblyError(f"{name}: p_m0 != m0_probability at {k.isoformat()} (R3b)")
            for f, v in _recompute(models, r["features"]).items():
                if abs(vals[f] - v) > RECOMPUTE_ABS_TOL:
                    raise G1AssemblyError(f"{name}: {f} differs from recomputation at {k.isoformat()} (R3b)")
        y = []
        for k, r in usable:
            v = r.get("y")
            if type(v) is not int or v not in (0, 1):
                raise G1AssemblyError(f"{name}: invalid label at {k.isoformat()}")
            y.append(v)
        keys = [k for k, _ in usable]
        eps = group_positive_episodes(keys, [v == 1 for v in y], max_separation=G1_EPISODE_SEPARATION)
        folds.append({"name": name, "reference_name": ref, "reference_selected_before_test": True,
                      "decision_keys_utc": [k.isoformat() for k in keys], "y": y,
                      "p_candidate": [joined[k][f"p_{CANDIDATE.lower()}"] for k in keys],
                      "p_reference": [joined[k]["p_reference"] for k in keys],
                      "grouped_positive_episodes": len(eps)})
        audit.append({**entry, "role": "SCORED", "reference": ref, "fit_sha256": rec["fit_sha256"],
                      "grouped_positive_episodes": len(eps)})
    if not folds:
        raise G1AssemblyError("no scorable fold")
    return {"version": ASSEMBLY_VERSION, "models_version": MODELS_VERSION, "candidate": CANDIDATE,
            "rows_sha256": rows_sha256(rows), **cal, "fold_audit": audit, "folds": folds,
            "note": "Assembly only: no metric, no verdict. Evaluation = g1_runner_skeleton.evaluate_g1."}


def fit_and_assemble(rows: Sequence[Mapping], *, calendar_start: datetime, calendar_end: datetime,
                     records_out: list | None = None) -> dict:
    """Single B4 entry: the calendar is checked BEFORE any fit, then B1 fits, then assembly.

    ``records_out`` (optional) receives the B1 fold records (for one-shot artefacts / secondary metrics).
    """
    _check_calendar(rows, calendar_start, calendar_end)
    records = fit_all_folds(rows)
    if records_out is not None:
        records_out.extend(records)
    return assemble_g1_folds(rows, records, calendar_start=calendar_start, calendar_end=calendar_end)
