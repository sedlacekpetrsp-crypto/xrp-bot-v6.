"""G1 one-shot performance run (freeze manifest v4 par. 9 + R1/R2) -- PAPER research only.

NOTHING here may run on real data before the G1 freeze manifest is LOCKED and ``G1_LOCK.json`` is
committed (R1). Without the lock file the guard stops before any download (not consumed).

Order (all fail closed):
  0. R1 guard  ``check_lock``: lock file version/SHA/confirm token; the run happens on the one-shot
     branch head (remote head == GITHUB_SHA); the locked commit is an ancestor of GITHUB_SHA and the
     diff locked..GITHUB_SHA is exactly ``G1_LOCK.json``; frozen input files match their SHA-256 in
     the lock; R2: no consumption marker / result on the REMOTE branch.
  1. re-download 204 archives per LOCKED G0 -> ``assert_archives_match`` -> ``build_g1_rows``.
  2. ``run_g1_offline`` (runner v3) with ``one_shot`` and a ``before_fit`` hook that commits + pushes
     ``CONSUMED.json`` (R2: everything before the hook does NOT consume the run; from the hook on, the
     run is consumed whatever happens; a deterministic failure after it is a final INVALID_RUN).
  3. secondary metrics (no verdict influence), artefacts, SHA-256 of every artefact.
  4. independent recount of per-fold and pooled BSS from ``predictions.csv`` with separate code; any
     mismatch => INVALID_RUN (manifest par. 9: mandatory before interpretation).

G1 != profitability. GO = passing an exploratory screen only; no P/L, no trading candidate.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional, Sequence

from research.top_risk_radar_v1 import g1_g0_data as g0
from research.top_risk_radar_v1.g1_b4b_runner import run_g1_offline
from research.top_risk_radar_v1.g1_secondary_metrics import group_days, secondary_metrics

UTC = timezone.utc
ONESHOT_VERSION = "g1-oneshot-v1"
LOCK_VERSION = "g1-lock-v1"
ONESHOT_BRANCH = "research/g1-oneshot-20261205"
RADAR = "research/top_risk_radar_v1"
LOCK_PATH = f"{RADAR}/G1_LOCK.json"
OUT_DIR = f"{RADAR}/g1_oneshot_run"
MARKER_PATH = f"{OUT_DIR}/CONSUMED.json"
RESULT_PATH = f"{OUT_DIR}/result.json"
G0_MANIFEST_PATH = f"{RADAR}/g0_run_20261205b/data_manifest.json"
PREGATE_PATH = f"{RADAR}/pregate_run_20261205/power_pregate.json"
FREEZE_PATH = f"{RADAR}/G1_FREEZE_MANIFEST_V4_20261205.md"
FROZEN_FILES = ("freeze_manifest", "g0_manifest", "pregate")
FROZEN_PATHS = {"freeze_manifest": FREEZE_PATH, "g0_manifest": G0_MANIFEST_PATH, "pregate": PREGATE_PATH}
BSS_RECOUNT_TOL = 1e-9


class GuardError(ValueError):
    """Guard failure before any download or fit (run NOT consumed)."""


def _hex40(x) -> bool:
    return isinstance(x, str) and len(x) == 40 and all(c in "0123456789abcdef" for c in x)


def check_lock(lock: Mapping, facts: Mapping) -> str:
    """R1/R2 guard on pre-collected facts. Returns the locked SHA or raises GuardError.

    facts: github_sha, github_ref, event ("push"|"workflow_dispatch"), confirm_input (dispatch only),
    remote_head_sha, locked_is_ancestor (bool), changed_paths (locked..github_sha),
    remote_paths_present (subset of {MARKER_PATH, RESULT_PATH} found on the remote branch head),
    file_sha256 {FROZEN_PATHS value: sha256 of the file at github_sha}.
    """
    if not isinstance(lock, Mapping) or lock.get("version") != LOCK_VERSION:
        raise GuardError(f"lock file missing or version != {LOCK_VERSION}")
    locked = lock.get("locked_sha")
    gsha = facts.get("github_sha")
    if not _hex40(locked) or not _hex40(gsha):
        raise GuardError("locked_sha and GITHUB_SHA must be full lowercase 40-hex SHAs")
    token = f"G1-ONE-SHOT-{locked}"
    if lock.get("confirm") != token:
        raise GuardError("lock confirm token != G1-ONE-SHOT-<locked_sha>")
    event = facts.get("event")
    if event == "workflow_dispatch":
        if facts.get("confirm_input") != token:
            raise GuardError("dispatch confirm input != lock token")
    elif event != "push":
        raise GuardError(f"event {event!r} not allowed")
    if facts.get("github_ref") != f"refs/heads/{ONESHOT_BRANCH}":
        raise GuardError(f"ref {facts.get('github_ref')!r} is not the one-shot branch")
    present = set(facts.get("remote_paths_present") or ())
    if present:
        raise GuardError(f"ONE_SHOT_ALREADY_CONSUMED: remote branch has {sorted(present)}")
    if facts.get("remote_head_sha") != gsha:
        raise GuardError("GITHUB_SHA is not the current remote head of the one-shot branch")
    if gsha == locked:
        raise GuardError("GITHUB_SHA == locked_sha: G1_LOCK.json must be committed after the locked commit")
    if facts.get("locked_is_ancestor") is not True:
        raise GuardError("locked commit is not an ancestor of GITHUB_SHA")
    if sorted(facts.get("changed_paths") or ()) != [LOCK_PATH]:
        raise GuardError(f"diff locked..GITHUB_SHA must be exactly {LOCK_PATH}, got {sorted(facts.get('changed_paths') or ())}")
    shas = facts.get("file_sha256") or {}
    for key in FROZEN_FILES:
        want = (lock.get("files_sha256") or {}).get(key)
        if not (isinstance(want, str) and len(want) == 64) or shas.get(FROZEN_PATHS[key]) != want:
            raise GuardError(f"frozen file {FROZEN_PATHS[key]} SHA-256 differs from lock")
    return locked


# ---------------------------------------------------------------- artefacts

def predictions_csv(assembly: Mapping, records: Sequence[Mapping]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["fold", "decision_key_utc", "y", "reference_name", "p_m0", "p_b1", "p_b2", "p_b3",
                "p_candidate", "p_reference"])
    by_year = {datetime.fromisoformat(r["test_start"]).year: r for r in records}
    for f in assembly["folds"]:
        preds = {p["decision_key_utc"]: p for p in by_year[int(f["name"])]["predictions"]}
        for k, y, pc, pr in zip(f["decision_keys_utc"], f["y"], f["p_candidate"], f["p_reference"]):
            p = preds[k]
            w.writerow([f["name"], k, y, f["reference_name"], repr(p["p_m0"]), repr(p["p_b1"]), repr(p["p_b2"]),
                        repr(p["p_b3"]), repr(pc), repr(pr)])
    return buf.getvalue()


def folds_json(records: Sequence[Mapping]) -> list[dict]:
    keep = ("version", "sklearn", "status", "test_start", "test_end", "validation_window", "n_inner_train",
            "n_validation", "n_train", "n_test", "pos_inner_train", "pos_validation", "pos_train",
            "n_comparisons", "validation_log_loss_grid", "validation_log_loss", "validation_brier", "chosen_C",
            "reference", "reference_rule", "m0_probability", "fit", "fit_sha256")
    return [{k: r[k] for k in keep if k in r} for r in records]


def episodes_csv(assembly: Mapping) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["fold", "episode", "first_positive_day", "last_positive_day", "positive_days"])
    for f in assembly["folds"]:
        days = [datetime.fromisoformat(k) for k, y in zip(f["decision_keys_utc"], f["y"]) if y == 1]
        for i, e in enumerate(group_days(days), 1):
            w.writerow([f["name"], i, e[0].isoformat(), e[-1].isoformat(), len(e)])
    return buf.getvalue()


def metrics_by_fold_csv(evaluation: Mapping, secondary: Optional[Mapping]) -> str:
    sec = {p["name"]: p for p in (secondary or {}).get("per_fold", [])}
    cols = ["log_loss_candidate", "log_loss_reference", "pr_auc_candidate", "pr_auc_reference",
            "alarm_threshold_p90_train", "episode_precision", "episode_recall"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["fold", "n", "episodes", "evaluable", "reference", "bss", *cols])
    for pf in evaluation.get("per_fold", []):
        s = sec.get(pf["name"], {})
        w.writerow([pf["name"], pf["n"], pf["episodes"], pf["evaluable"], pf["reference"], repr(pf["bss"]),
                    *[s.get(c, "") for c in cols]])
    return buf.getvalue()


def independent_bss_recount(pred_csv: str) -> dict:
    """Separate code path: per-fold and pooled BSS straight from predictions.csv (Brier sums)."""
    rd = csv.DictReader(io.StringIO(pred_csv))
    sums: dict[str, list[list[float]]] = {}
    for row in rd:
        y = int(row["y"])
        c, r = float(row["p_candidate"]), float(row["p_reference"])
        s = sums.setdefault(row["fold"], [[], []])
        s[0].append((c - y) ** 2)
        s[1].append((r - y) ** 2)
    per = {k: 1.0 - math.fsum(v[0]) / math.fsum(v[1]) for k, v in sums.items()}
    pooled = 1.0 - math.fsum(x for v in sums.values() for x in v[0]) / math.fsum(x for v in sums.values() for x in v[1])
    return {"per_fold": per, "pooled": pooled}


def compare_recount(evaluation: Mapping, recount: Mapping) -> list[str]:
    probs = []
    if not math.isclose(evaluation["pooled_bss"], recount["pooled"], rel_tol=0, abs_tol=BSS_RECOUNT_TOL):
        probs.append(f"pooled {evaluation['pooled_bss']!r} != {recount['pooled']!r}")
    ev = {pf["name"]: pf["bss"] for pf in evaluation.get("per_fold", [])}
    if set(ev) != set(recount["per_fold"]):
        probs.append("fold sets differ")
    for k in ev.keys() & recount["per_fold"].keys():
        if not math.isclose(ev[k], recount["per_fold"][k], rel_tol=0, abs_tol=BSS_RECOUNT_TOL):
            probs.append(f"fold {k} {ev[k]!r} != {recount['per_fold'][k]!r}")
    return probs


def _strip(result: Mapping) -> dict:
    """result.json body: no per-day arrays (they are in predictions.csv)."""
    out = {k: v for k, v in result.items() if not k.startswith("_")}
    return out


def build_outputs(result: Mapping, rows: Sequence[Mapping], meta: Mapping) -> dict[str, str]:
    """-> {file name: text}. Secondary metrics and recount only when an evaluation with metrics exists."""
    files: dict[str, str] = {}
    body = _strip(result)
    asm, recs = result.get("_assembly"), result.get("_records") or []
    ev = result.get("evaluation") or {}
    if asm is not None and recs:
        files["predictions.csv"] = predictions_csv(asm, recs)
        files["folds.json"] = json.dumps(folds_json(recs), sort_keys=True, indent=2) + "\n"
        files["episodes.csv"] = episodes_csv(asm)
    if "pooled_bss" in ev:
        try:
            sec = secondary_metrics(rows, asm, recs)
        except Exception as exc:  # noqa: BLE001 - secondary never changes the verdict
            sec = {"status": "SECONDARY_FAILED", "reason": f"{type(exc).__name__}: {exc}"}
            body["flags"] = list(body.get("flags", [])) + ["SECONDARY_FAILED"]
        body["secondary"] = sec
        files["metrics_by_fold.csv"] = metrics_by_fold_csv(ev, sec if "per_fold" in sec else None)
        files["ci.json"] = json.dumps({"ci95": ev.get("ci95"), "ci95_go_only": ev.get("ci95_go_only"),
                                       "frozen_config": ev.get("frozen_config")}, sort_keys=True, indent=2) + "\n"
        rc = independent_bss_recount(files["predictions.csv"])
        probs = compare_recount(ev, rc)
        body["independent_bss_recount"] = {"status": "MISMATCH" if probs else "MATCH", "problems": probs, **rc}
        if probs:
            body["verdict_before_recount"] = body["verdict"]
            body["verdict"] = "INVALID_RUN"
            body["flags"] = list(body.get("flags", [])) + ["BSS_RECOUNT_MISMATCH"]
    body["oneshot"] = dict(meta)
    body["oneshot_version"] = ONESHOT_VERSION
    body["note"] = ("EXPLORATORY_SCREEN. G1 != profitability; GO = screen passed only; no P/L, no trading "
                    "candidate without a new frozen protocol. PAPER research only.")
    files["result.json"] = json.dumps(body, sort_keys=True, indent=2, default=str, allow_nan=False) + "\n"
    files["command_log.txt"] = "\n".join(f"{k}: {v}" for k, v in sorted(meta.items())) + "\n"
    files["SHA256SUMS"] = "".join(f"{hashlib.sha256(t.encode()).hexdigest()}  {n}\n" for n, t in sorted(files.items()))
    return files


def run_oneshot(lock: Mapping, facts: Mapping, *, manifest: Mapping, pregate: Mapping,
                build_rows: Callable[[], Sequence[Mapping]], before_fit: Callable[[], None],
                meta: Mapping) -> tuple[dict, dict[str, str]]:
    """Guard -> rows -> runner -> outputs. GuardError propagates (nothing written, not consumed)."""
    locked = check_lock(lock, facts)
    rows = build_rows()
    one_shot = {"github_sha": locked, "locked_sha": locked, "confirm": lock["confirm"]}  # content == locked (R1)
    result = run_g1_offline(rows, manifest=manifest, pregate=pregate, one_shot=one_shot, before_fit=before_fit)
    meta = {**meta, "locked_sha": locked, "github_sha": facts["github_sha"], "event": facts["event"]}
    return result, build_outputs(result, rows, meta)


# ---------------------------------------------------------------- real wiring (CI only)

def _git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=check)


def collect_facts(github_sha: str, github_ref: str, event: str, confirm_input: Optional[str],
                  lock: Mapping) -> dict:
    _git("fetch", "--no-tags", "origin", f"+refs/heads/{ONESHOT_BRANCH}:refs/remotes/origin/{ONESHOT_BRANCH}")
    remote = f"refs/remotes/origin/{ONESHOT_BRANCH}"
    head = _git("rev-parse", remote).stdout.strip()
    present = [p for p in (MARKER_PATH, RESULT_PATH) if _git("cat-file", "-e", f"{head}:{p}", check=False).returncode == 0]
    locked = lock.get("locked_sha") if isinstance(lock, Mapping) else None
    anc, changed = False, None
    if _hex40(locked):
        anc = _git("merge-base", "--is-ancestor", locked, github_sha, check=False).returncode == 0
        changed = [x for x in _git("diff", "--name-only", locked, github_sha).stdout.splitlines() if x]
    shas = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in FROZEN_PATHS.values() if Path(p).exists()}
    return {"github_sha": github_sha, "github_ref": github_ref, "event": event, "confirm_input": confirm_input,
            "remote_head_sha": head, "remote_paths_present": present, "locked_is_ancestor": anc,
            "changed_paths": changed, "file_sha256": shas}


def real_build_rows(manifest: Mapping) -> Callable[[], list]:
    def build():
        from research.top_risk_radar_v1.g1_b3_loader import build_g1_rows
        from research.top_risk_radar_v1.g1_pregate_run import decision_grid, load_series
        start, end, as_of = g0.verify_locked_manifest(manifest)
        xrp, btc, _ = load_series(g0._http_fetch, manifest)          # includes assert_archives_match
        return build_g1_rows(xrp, btc, decision_grid(start, end, manifest["calendar"]["calendar_days"]), as_of)
    return build


def push_marker(meta: Mapping) -> Callable[[], None]:
    def hook():
        Path(OUT_DIR).mkdir(parents=True, exist_ok=True)
        Path(MARKER_PATH).write_text(json.dumps({**meta, "consumed_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                                                 "note": "G1 one-shot consumed: fit started"}, sort_keys=True, indent=2) + "\n")
        _git("add", MARKER_PATH)
        _git("-c", "user.name=g1-oneshot-bot", "-c", "user.email=g1-oneshot-bot@users.noreply.github.com",
             "commit", "-m", "G1 one-shot: CONSUMED marker (fit starts) [skip ci]")
        _git("push", "origin", f"HEAD:refs/heads/{ONESHOT_BRANCH}")      # non-fast-forward => hook fails => not consumed
    return hook


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--github-sha", required=True)
    ap.add_argument("--github-ref", required=True)
    ap.add_argument("--event", required=True)
    ap.add_argument("--confirm", default=None)
    ap.add_argument("--run-id", default="unknown")
    a = ap.parse_args(list(argv) if argv is not None else None)
    lock = json.loads(Path(LOCK_PATH).read_text()) if Path(LOCK_PATH).exists() else {}
    meta = {"run_id": a.run_id, "started_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": "data.binance.vision spot monthly klines 1m (re-download, LOCKED G0 match)"}
    try:
        facts = collect_facts(a.github_sha, a.github_ref, a.event, a.confirm, lock)
        manifest = json.loads(Path(G0_MANIFEST_PATH).read_text())
        pregate = json.loads(Path(PREGATE_PATH).read_text())
        result, files = run_oneshot(lock, facts, manifest=manifest, pregate=pregate,
                                    build_rows=real_build_rows(manifest),
                                    before_fit=push_marker({**meta, "github_sha": a.github_sha}), meta=meta)
    except GuardError as exc:
        print("G1_ONESHOT_GUARD_FAIL (not consumed):", exc)
        return 7
    except Exception as exc:  # noqa: BLE001 - before the hook nothing is consumed; marker decides
        consumed = Path(MARKER_PATH).exists()
        print("G1_ONESHOT_ERROR", "(consumed)" if consumed else "(not consumed)", f"{type(exc).__name__}: {exc}")
        return 8
    out = Path(OUT_DIR)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out / name).write_text(text)
    body = json.loads(files["result.json"])
    print("G1_ONESHOT_VERDICT", body["verdict"], "consumed" if body.get("consumed") else "not-consumed",
          "stage", body.get("stage"))
    return 0 if body.get("consumed") else 9


if __name__ == "__main__":
    sys.exit(main())
