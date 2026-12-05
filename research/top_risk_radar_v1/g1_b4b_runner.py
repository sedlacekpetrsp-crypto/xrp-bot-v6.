"""G1 bloker B4b: one offline pipeline LOCKED G0 -> pre-gate binding -> fit+assembly -> evaluate_g1.

PURE / OFFLINE. No network, no download, no CLI, no workflow, no artefact write.
This module only *composes* already reviewed parts in the frozen order:

  1. ``g1_g0_data.verify_locked_manifest``      LOCKED G0_PASS, self SHA, frozen calendar
  2. pre-gate binding (new, this module)        power_pregate.json must carry the
                                                same G0 manifest SHA, the same calendar, and a
                                                labels_sha256 equal to the fingerprint recomputed
                                                from the rows handed to the runner (same labels);
                                                bound POWER_NO_GO -> verdict POWER_NO_GO, no fit
  3. ``g1_b4_assembly.fit_and_assemble``         calendar checked BEFORE any fit, B1 fit, R1-R5
  4. ``g1_g0_data.assert_calendar_bound``       assembly calendar == LOCKED G0 calendar
  5. per-fold episode reconciliation (new)      assembly episodes per fold == pre-gate per fold
  6. ``g1_runner_skeleton.evaluate_g1``          BSS / stratified CBB CI / frozen verdict order

Any defect in steps 1-5 -> verdict INVALID_RUN (never a metric). Step 6 keeps its own
fail-closed verdict order unchanged.

Real-data use is NOT enabled here. Without a ``one_shot`` guard the result is labelled
``DRY_RUN_NOT_A_RESULT``. A performance run additionally needs B5/B6, a LOCKED G1 freeze
manifest and a separate one-shot workflow (manifest par. 9) -- none of which exist yet.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Callable, Mapping, Optional, Sequence

from research.g1_power_preflight.g1_runner_skeleton import (
    MIN_TOTAL_EPISODES, InvalidRun, check_one_shot_guard, evaluate_g1,
)
from research.top_risk_radar_v1 import g1_g0_data as g0
from research.top_risk_radar_v1.g1_b4_assembly import G1AssemblyError, fit_and_assemble
from research.top_risk_radar_v1.g1_power_pregate import PREGATE_VERSION, labels_fingerprint

RUNNER_VERSION = "g1-b4b-runner-v2"  # v2: LOW_N on pooled pre-gate episodes before fit (D2)
PREGATE_PASS = "POWER_OK"          # pre-gate artefact verdict that maps to evaluate_g1(pregate_status="PASS")


class G1RunnerError(ValueError):
    """Any binding defect before evaluation (=> INVALID_RUN)."""


def labels_from_rows(rows: Sequence[Mapping]) -> tuple[list[datetime], list[Optional[bool]]]:
    """Decision keys and pre-gate style labels (None = excluded) from B3 loader rows, in key order."""
    out = []
    for r in rows:
        k = datetime.fromisoformat(r["decision_key_utc"])
        if r.get("status") == "usable":
            y = r.get("y")
            if type(y) is not int or y not in (0, 1):
                raise G1RunnerError(f"invalid label at {r['decision_key_utc']}")
            out.append((k, y == 1))
        elif r.get("status") == "excluded":
            out.append((k, None))
        else:
            raise G1RunnerError(f"unknown row status {r.get('status')!r}")
    out.sort(key=lambda t: t[0])
    return [k for k, _ in out], [lab for _, lab in out]


def bind_pregate(pregate: Mapping, manifest: Mapping, rows: Sequence[Mapping]) -> dict:
    """Fail closed unless the pre-gate artefact was computed on exactly this G0 manifest and these labels."""
    if not isinstance(pregate, Mapping):
        raise G1RunnerError("pre-gate artefact missing")
    if pregate.get("version") != PREGATE_VERSION:
        raise G1RunnerError(f"pre-gate version {pregate.get('version')!r} != {PREGATE_VERSION}")
    if pregate.get("verdict") not in (PREGATE_PASS, "POWER_NO_GO"):
        raise G1RunnerError(f"pre-gate verdict {pregate.get('verdict')!r} is not {PREGATE_PASS}")
    if pregate.get("g0_manifest_sha256") != manifest.get("manifest_sha256"):
        raise G1RunnerError("pre-gate was computed on a different G0 manifest")
    if pregate.get("as_of") != manifest["calendar"]["as_of"]:
        raise G1RunnerError("pre-gate as_of differs from LOCKED G0 as_of")
    cal = pregate.get("calendar")
    if cal is not None and dict(cal) != dict(manifest["calendar"]):
        raise G1RunnerError("pre-gate calendar differs from LOCKED G0 calendar")
    keys, labels = labels_from_rows(rows)
    try:
        fp = labels_fingerprint(keys, labels)
    except ValueError as exc:
        raise G1RunnerError(f"labels fingerprint: {exc}") from exc
    if pregate.get("labels_sha256") != fp:
        raise G1RunnerError("labels_sha256 differs: runner rows are not the pre-gate labels")
    per_year = {}
    for f in pregate.get("folds") or []:
        per_year[str(f["test_year"])] = f["grouped_positive_episodes"]
    if not per_year:
        raise G1RunnerError("pre-gate artefact has no folds")
    return {"verdict": pregate["verdict"], "labels_sha256": fp, "per_fold_episodes": per_year,
            "pooled_grouped_positive_episodes": pregate.get("pooled_grouped_positive_episodes")}


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False, default=str).encode()).hexdigest()


def run_g1_offline(rows: Sequence[Mapping], *, manifest: Mapping, pregate: Mapping,
                   one_shot: Optional[Mapping] = None,
                   evaluate: Callable = evaluate_g1) -> dict:
    """Compose the G1 pipeline. Never raises: every defect before evaluation is INVALID_RUN."""
    base = {"runner_version": RUNNER_VERSION,
            "label": "DRY_RUN_NOT_A_RESULT" if one_shot is None else "ONE_SHOT_GUARDED",
            "g0_manifest_sha256": manifest.get("manifest_sha256") if isinstance(manifest, Mapping) else None,
            "flags": []}
    stage = "init"
    try:
        stage = "one_shot_guard"
        if one_shot is not None:
            try:
                check_one_shot_guard(one_shot.get("github_sha"), one_shot.get("locked_sha"),
                                     one_shot.get("confirm"))
            except InvalidRun as exc:
                raise G1RunnerError(str(exc)) from exc
        stage = "g0_locked"
        start, end, _ = g0.verify_locked_manifest(manifest)
        stage = "pregate_binding"
        bound = bind_pregate(pregate, manifest, rows)
        base["labels_sha256"] = bound["labels_sha256"]
        if bound["verdict"] != PREGATE_PASS:
            # A correctly bound POWER_NO_GO stops before any fit or metric (manifest v2 Delta4).
            return {**base, "verdict": "POWER_NO_GO", "stage": stage, "reason": "pre-gate POWER_NO_GO"}
        stage = "low_n_pooled"
        pg_fold_sum = sum(bound["per_fold_episodes"].values())
        pooled = bound["pooled_grouped_positive_episodes"]
        if isinstance(pooled, bool) or not isinstance(pooled, int) or not 0 <= pooled <= pg_fold_sum:
            raise G1RunnerError(f"pre-gate pooled episodes {pooled!r} invalid (must be int in [0, {pg_fold_sum}])")
        base["low_n_basis"] = "pooled"
        base["low_n_episodes"] = pooled
        if pooled != pg_fold_sum:
            # An episode spanning a fold boundary counts in both folds of the per-fold sum but once pooled.
            base["flags"].append(f"EPISODE_COUNT_BASIS_DIFFERS:fold_sum_{pg_fold_sum}_pooled_{pooled}")
        if pooled < MIN_TOTAL_EPISODES:
            # Freeze manifest v4 D2 (Q65a): canonical LOW_N basis = pooled grouped OOS episodes of the
            # bound pre-gate; checked BEFORE any fit (v1 par. 7). pooled <= fold sum, so evaluate_g1's
            # fold-sum LOW_N check can never be the binding one afterwards.
            if pg_fold_sum >= MIN_TOTAL_EPISODES:
                base["flags"].append("LOW_N_PASSES_ONLY_ON_FOLD_SUM")
            return {**base, "verdict": "INCONCLUSIVE_LOW_N", "stage": stage,
                    "reason": f"pooled grouped episodes {pooled} < {MIN_TOTAL_EPISODES} (D2)"}
        stage = "fit_and_assemble"
        assembly = fit_and_assemble(rows, calendar_start=start, calendar_end=end)
        stage = "calendar_bound"
        g0.assert_calendar_bound(assembly, manifest)
        stage = "episode_reconciliation"
        asm_eps = {f["name"]: f["grouped_positive_episodes"] for f in assembly["folds"]}
        for a in assembly["fold_audit"]:
            asm_eps.setdefault(a["name"], 0)          # EMPTY_TEST folds have 0 scored episodes
        if asm_eps != bound["per_fold_episodes"]:
            raise G1RunnerError(f"per-fold episodes assembly {asm_eps} != pre-gate {bound['per_fold_episodes']}")
    except (G1RunnerError, G1AssemblyError, g0.G0Error, KeyError, TypeError, ValueError) as exc:
        return {**base, "verdict": "INVALID_RUN", "stage": stage, "reason": f"{type(exc).__name__}: {exc}"}
    stage = "evaluate"
    result = evaluate(assembly["folds"], g0_ok=True, pregate_status="PASS")
    return {**base, "stage": stage, "verdict": result["verdict"],
            "rows_sha256": assembly["rows_sha256"], "assembly_sha256": _sha(assembly),
            "fold_audit": assembly["fold_audit"], "evaluation": result}
