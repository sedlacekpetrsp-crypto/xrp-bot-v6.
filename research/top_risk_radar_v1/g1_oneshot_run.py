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
import os
import re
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
CONSUMED_TAG = "g1-oneshot-consumed-20261205"     # pushed atomically with the marker; survives branch rewrites
WORKFLOW_FILE = "g1-performance-oneshot.yml"
RESULT_PATH = f"{OUT_DIR}/result.json"
G0_MANIFEST_PATH = f"{RADAR}/g0_run_20261205b/data_manifest.json"
PREGATE_PATH = f"{RADAR}/pregate_run_20261205/power_pregate.json"
FREEZE_PATH = f"{RADAR}/G1_FREEZE_MANIFEST_V4_20261205.md"
FROZEN_FILES = ("freeze_manifest", "g0_manifest", "pregate")
FROZEN_PATHS = {"freeze_manifest": FREEZE_PATH, "g0_manifest": G0_MANIFEST_PATH, "pregate": PREGATE_PATH}
BSS_RECOUNT_TOL = 1e-9
CI_WORKFLOW_FILE = "xrp-radar-unit-tests.yml"      # exact-SHA CI that must be green on the locked commit (par. 10/2)
LOCKED_MARK = "**LOCKED"                            # review #177 M1: manifest line 1 at the locked commit
UNLOCKED_WORDS = ("NEZAMČENO", "NÁVRH")
RUN_STEP_NAME = "One-shot run (guard first)"        # review #177 m2: step names are part of the guard contract
NOT_CONSUMED_STEP_NAME = "Not consumed (guard or pre-fit stop)"


class GuardError(ValueError):
    """Guard failure before any download or fit (run NOT consumed)."""


class GitError(RuntimeError):
    """git failure with the push token redacted (review #177 m1: no token in result.json / stdout artefacts)."""


def _redact(text: str) -> str:
    tok = os.environ.get("PUSH_TOKEN")
    text = str(text)
    if tok:
        text = text.replace(tok, "***")
    return re.sub(r"x-access-token:[^@\s'\"]+@", "x-access-token:***@", text)


def _hex40(x) -> bool:
    return isinstance(x, str) and len(x) == 40 and all(c in "0123456789abcdef" for c in x)


def check_lock(lock: Mapping, facts: Mapping) -> str:
    """R1/R2 guard on pre-collected facts. Returns the locked SHA or raises GuardError.

    facts: github_sha, github_ref, event ("push"|"workflow_dispatch"), confirm_input (dispatch only),
    remote_head_sha, locked_is_ancestor (bool), parents_of_github_sha (list of parent SHAs),
    changed_paths (``git diff --no-renames --name-only`` locked..github_sha),
    remote_paths_present (subset of {MARKER_PATH, RESULT_PATH} in the remote head tree),
    history_paths_touched (marker/result/out-dir paths touched anywhere in the remote branch history),
    consumed_tag_present (bool, remote tag CONSUMED_TAG), previous_successful_runs (ids of earlier
    successful runs of this workflow, Actions API), file_sha256 {path: sha256 at github_sha}.
    Review #176 BLOCKER 1: GITHUB_SHA must be the DIRECT single-parent child of the locked commit.
    Review #177 M1: freeze_first_line (manifest line 1 at GITHUB_SHA == locked tree) must be LOCKED,
    locked_commit_paths (``git diff --name-only locked^ locked``) must be exactly the manifest, and
    locked_ci_success (Actions API: successful CI_WORKFLOW_FILE run with head_sha == locked) must be True.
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
    present = set(facts.get("remote_paths_present") or ()) | set(facts.get("history_paths_touched") or ())
    if present:
        raise GuardError(f"ONE_SHOT_ALREADY_CONSUMED: remote branch has/had {sorted(present)}")
    if facts.get("consumed_tag_present") is not False:
        raise GuardError(f"ONE_SHOT_ALREADY_CONSUMED: tag {CONSUMED_TAG} exists or was not checked")
    prev = facts.get("previous_successful_runs")
    if not isinstance(prev, list) or prev:
        raise GuardError(f"ONE_SHOT_ALREADY_CONSUMED: earlier successful runs {prev!r} (or API not checked)")
    pcons = facts.get("previous_consuming_runs")
    if not isinstance(pcons, list) or pcons:
        raise GuardError(f"ONE_SHOT_ALREADY_CONSUMED: earlier runs/attempts that may have consumed {pcons!r} "
                         "(or API not checked)")
    if facts.get("remote_head_sha") != gsha:
        raise GuardError("GITHUB_SHA is not the current remote head of the one-shot branch")
    if gsha == locked:
        raise GuardError("GITHUB_SHA == locked_sha: G1_LOCK.json must be committed after the locked commit")
    if facts.get("locked_is_ancestor") is not True:
        raise GuardError("locked commit is not an ancestor of GITHUB_SHA")
    if facts.get("parents_of_github_sha") != [locked]:
        raise GuardError("GITHUB_SHA must be the direct single-parent child of the locked commit")
    if sorted(facts.get("changed_paths") or ()) != [LOCK_PATH]:
        raise GuardError(f"diff locked..GITHUB_SHA must be exactly {LOCK_PATH}, got {sorted(facts.get('changed_paths') or ())}")
    first = facts.get("freeze_first_line")
    if not isinstance(first, str) or LOCKED_MARK not in first or any(w in first for w in UNLOCKED_WORDS):
        raise GuardError("NOT_LOCKED: freeze manifest line 1 at the locked commit is not LOCKED")
    if facts.get("locked_commit_paths") != [FREEZE_PATH]:
        raise GuardError(f"NOT_LOCKED: the locked commit must change exactly {FREEZE_PATH}")
    if facts.get("locked_ci_success") is not True:
        raise GuardError("NOT_LOCKED: no successful exact-SHA CI run on the locked commit (or API not checked)")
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
        # Review #176 MAJOR 3: rebuild candidate (B3) and reference (p_<reference_name>) from the model
        # columns instead of trusting the p_candidate / p_reference columns the evaluator scored.
        ref_col = {"M0": "p_m0", "B1": "p_b1", "B2": "p_b2"}[row["reference_name"]]
        c, r = float(row["p_b3"]), float(row[ref_col])
        if c != float(row["p_candidate"]) or r != float(row["p_reference"]):
            raise ValueError(f"candidate/reference mapping differs at {row['fold']} {row['decision_key_utc']}")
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
        # review #177 m5: CI is not recounted automatically => no interpretation before an independent recount.
        body["ci_recount"] = "PENDING_MANUAL"
        body["interpretation"] = "BLOCKED_UNTIL_INDEPENDENT_CI_RECOUNT (different code, same predictions.csv)"
        files["metrics_by_fold.csv"] = metrics_by_fold_csv(ev, sec if "per_fold" in sec else None)
        files["ci.json"] = json.dumps({"ci95": ev.get("ci95"), "ci95_go_only": ev.get("ci95_go_only"),
                                       "frozen_config": ev.get("frozen_config")}, sort_keys=True, indent=2) + "\n"
        try:
            rc = independent_bss_recount(files["predictions.csv"])
            ref_by_fold = {str(datetime.fromisoformat(r["test_start"]).year): r.get("reference") for r in recs}
            probs = compare_recount(ev, rc)
            probs += [f"fold {pf['name']} reference {pf['reference']} != record {ref_by_fold.get(pf['name'])}"
                      for pf in ev.get("per_fold", []) if ref_by_fold.get(pf["name"]) != pf["reference"]]
        except (ValueError, KeyError) as exc:
            rc, probs = {}, [f"{type(exc).__name__}: {exc}"]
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
    cp = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if check and cp.returncode != 0:
        raise GitError(_redact(f"git {' '.join(args)} failed rc={cp.returncode}: {cp.stderr.strip()[:500]}"))
    return cp


def _remote() -> str:
    """Push/fetch URL. Checkout runs with persist-credentials: false; the token is injected only here."""
    tok, repo = os.environ.get("PUSH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    return f"https://x-access-token:{tok}@github.com/{repo}.git" if tok and repo else "origin"


def previous_successful_runs(current_run_id: str) -> list:
    """Actions API (read-only): ids of earlier successful runs of this workflow on any branch."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    out = subprocess.run(["gh", "api", f"repos/{repo}/actions/workflows/{WORKFLOW_FILE}/runs?status=success&per_page=100",
                          "--jq", ".workflow_runs[].id"], capture_output=True, text=True, check=True).stdout
    return [x for x in out.split() if x and x != str(current_run_id)]


def classify_previous_runs(runs_jobs: Sequence[tuple]) -> list:
    """Review #177 m2 (fail-closed): ids of earlier runs/attempts that MAY have consumed the one-shot.

    runs_jobs: [(label, [job dicts from the Actions jobs API, filter=all])]. A job is CLEARED only if it
    never started the run step (the step named RUN_STEP_NAME is PRESENT with conclusion "skipped", or the
    job never ran: no steps, conclusion in {None, "skipped"} and no started_at), or the NOT_CONSUMED step
    concluded "success". Everything else (renamed/missing run step, a job cancelled/failed with no step data
    even before start, failure/cancelled/timed_out after the run step, lost runner,
    a consumed success) counts as possibly consumed, independent of the tag/marker on the branch.
    """
    bad = []
    for label, jobs in runs_jobs:
        for j in jobs or []:
            steps = j.get("steps") or []
            if not steps:
                if j.get("conclusion") in (None, "skipped") and j.get("started_at") in (None, ""):
                    continue
                bad.append(label)
                break
            # review #178 MAJOR: "not ran" only if the run step is PRESENT and skipped (a renamed/missing step
            # is possibly consumed); otherwise only the NOT_CONSUMED step concluding success clears the job.
            run_skipped = any(st.get("name") == RUN_STEP_NAME and st.get("conclusion") == "skipped" for st in steps)
            cleared = any(st.get("name") == NOT_CONSUMED_STEP_NAME and st.get("conclusion") == "success"
                          for st in steps)
            if not run_skipped and not cleared:
                bad.append(label)
                break
    return bad


def _gh_json(path: str) -> dict:
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def previous_consuming_runs(current_run_id: str, current_attempt: str) -> list:
    """Actions API (read-only), review #177 m2: every earlier run of WORKFLOW_FILE (any status/conclusion)
    and every earlier attempt of the current run, classified fail-closed by ``classify_previous_runs``."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    data = _gh_json(f"repos/{repo}/actions/workflows/{WORKFLOW_FILE}/runs?per_page=100")
    runs = data.get("workflow_runs") or []
    if int(data.get("total_count", 0)) > len(runs):
        return ["TOO_MANY_RUNS_UNCHECKED"]
    pairs = []
    for r in runs:
        rid = str(r["id"])
        jd = _gh_json(f"repos/{repo}/actions/runs/{rid}/jobs?filter=all&per_page=100")
        jobs = jd.get("jobs") or []
        if int(jd.get("total_count", 0)) > len(jobs):         # review #178 m: no silent second page
            return [f"{rid}/TOO_MANY_JOBS_UNCHECKED"]
        if rid == str(current_run_id):
            jobs = [j for j in jobs if str(j.get("run_attempt")) != str(current_attempt)]
            rid = f"{rid}/earlier-attempt"
        pairs.append((rid, jobs))
    return classify_previous_runs(pairs)


def locked_ci_success(locked: str) -> bool:
    """Actions API (read-only): a successful exact-SHA CI run on the locked commit (par. 10/2)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    out = subprocess.run(["gh", "api", f"repos/{repo}/actions/workflows/{CI_WORKFLOW_FILE}/runs?head_sha={locked}"
                          "&status=success&per_page=100", "--jq", ".workflow_runs[].head_sha"],
                         capture_output=True, text=True, check=True).stdout
    return locked in out.split()


def collect_facts(github_sha: str, github_ref: str, event: str, confirm_input: Optional[str],
                  lock: Mapping, *, remote: Optional[str] = None,
                  runs: Callable[[], list] = lambda: []) -> dict:
    remote = remote or _remote()
    rref = f"refs/remotes/origin/{ONESHOT_BRANCH}"
    _git("fetch", "--no-tags", remote, f"+refs/heads/{ONESHOT_BRANCH}:{rref}")
    head = _git("rev-parse", rref).stdout.strip()
    present = [p for p in (MARKER_PATH, RESULT_PATH) if _git("cat-file", "-e", f"{head}:{p}", check=False).returncode == 0]
    touched = sorted({x for x in _git("log", "--format=", "--name-only", head, "--", OUT_DIR).stdout.splitlines() if x})
    tag = bool(_git("ls-remote", "--tags", remote, f"refs/tags/{CONSUMED_TAG}").stdout.strip())
    locked = lock.get("locked_sha") if isinstance(lock, Mapping) else None
    anc, changed = False, None
    parents = _git("rev-list", "--parents", "-n", "1", github_sha).stdout.split()[1:]
    if _hex40(locked):
        anc = _git("merge-base", "--is-ancestor", locked, github_sha, check=False).returncode == 0
        if anc:
            changed = [x for x in _git("diff", "--no-renames", "--name-only", locked, github_sha).stdout.splitlines() if x]
    lpaths = None
    if _hex40(locked) and _git("cat-file", "-e", f"{locked}^", check=False).returncode == 0:
        lpaths = [x for x in _git("diff", "--no-renames", "--name-only", f"{locked}^", locked).stdout.splitlines() if x]
    first = None
    if Path(FREEZE_PATH).exists():
        first = (Path(FREEZE_PATH).read_text(encoding="utf-8").splitlines() or [""])[0]
    shas = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in FROZEN_PATHS.values() if Path(p).exists()}
    return {"github_sha": github_sha, "github_ref": github_ref, "event": event, "confirm_input": confirm_input,
            "remote_head_sha": head, "remote_paths_present": present, "history_paths_touched": touched,
            "consumed_tag_present": tag, "previous_successful_runs": runs(), "previous_consuming_runs": None,
            "locked_is_ancestor": anc,
            "parents_of_github_sha": parents, "changed_paths": changed, "file_sha256": shas,
            "freeze_first_line": first, "locked_commit_paths": lpaths, "locked_ci_success": None}


def real_build_rows(manifest: Mapping) -> Callable[[], list]:
    def build():
        from research.top_risk_radar_v1.g1_b3_loader import build_g1_rows
        from research.top_risk_radar_v1.g1_pregate_run import decision_grid, load_series
        start, end, as_of = g0.verify_locked_manifest(manifest)
        xrp, btc, _ = load_series(g0._http_fetch, manifest)          # includes assert_archives_match
        return build_g1_rows(xrp, btc, decision_grid(start, end, manifest["calendar"]["calendar_days"]), as_of)
    return build


def push_marker(meta: Mapping, *, remote: Optional[str] = None) -> Callable[[], None]:
    """Commit CONSUMED.json and push it atomically with CONSUMED_TAG (no force).

    Review #176 MAJOR 2: if the push fails, the local marker commit and file are removed, so a failed
    hook never leaves a marker that a later step could commit — review #178: ONLY when ``git ls-remote``
    succeeds and shows CONSUMED_TAG absent; otherwise (tag landed, or remote state unknown) the marker is
    kept and the run is consumed (main() writes a consumed INVALID_RUN result).
    """
    def hook():
        Path(OUT_DIR).mkdir(parents=True, exist_ok=True)
        Path(MARKER_PATH).write_text(json.dumps({**meta, "consumed_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                                                 "note": "G1 one-shot consumed: fit started"}, sort_keys=True, indent=2) + "\n")
        before = _git("rev-parse", "HEAD").stdout.strip()
        try:
            _git("add", MARKER_PATH)
            _git("-c", "user.name=g1-oneshot-bot", "-c", "user.email=g1-oneshot-bot@users.noreply.github.com",
                 "commit", "-m", "G1 one-shot: CONSUMED marker (fit starts) [skip ci]")
            _git("tag", CONSUMED_TAG)
            _git("push", "--atomic", remote or _remote(), f"HEAD:refs/heads/{ONESHOT_BRANCH}", f"refs/tags/{CONSUMED_TAG}")
        except Exception:
            # review #178 m: the server may have accepted the atomic push although the client saw an error.
            # Keep the marker (consumed, fail-closed) unless ls-remote positively shows the tag is absent.
            ls = _git("ls-remote", "--tags", remote or _remote(), f"refs/tags/{CONSUMED_TAG}", check=False)
            if ls.returncode != 0 or ls.stdout.strip():
                raise
            _git("tag", "-d", CONSUMED_TAG, check=False)
            _git("reset", "--hard", before, check=False)
            Path(MARKER_PATH).unlink(missing_ok=True)
            raise
    return hook


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--github-sha", required=True)
    ap.add_argument("--github-ref", required=True)
    ap.add_argument("--event", required=True)
    ap.add_argument("--confirm", default=None)
    ap.add_argument("--run-id", default="unknown")
    ap.add_argument("--run-attempt", default="1")
    a = ap.parse_args(list(argv) if argv is not None else None)
    lock = json.loads(Path(LOCK_PATH).read_text()) if Path(LOCK_PATH).exists() else {}
    meta = {"run_id": a.run_id, "started_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": "data.binance.vision spot monthly klines 1m (re-download, LOCKED G0 match)"}
    try:
        facts = collect_facts(a.github_sha, a.github_ref, a.event, a.confirm, lock)
        manifest = json.loads(Path(G0_MANIFEST_PATH).read_text())
        pregate = json.loads(Path(PREGATE_PATH).read_text())
        facts = {**facts, "previous_successful_runs": previous_successful_runs(a.run_id),
                 "previous_consuming_runs": previous_consuming_runs(a.run_id, a.run_attempt)}
        if _hex40(lock.get("locked_sha")):
            facts["locked_ci_success"] = locked_ci_success(lock["locked_sha"])
        result, files = run_oneshot(lock, facts, manifest=manifest, pregate=pregate,
                                    build_rows=real_build_rows(manifest),
                                    before_fit=push_marker({**meta, "github_sha": a.github_sha}), meta=meta)
    except GuardError as exc:
        print("G1_ONESHOT_GUARD_FAIL (not consumed):", _redact(exc))
        return 7
    except Exception as exc:  # noqa: BLE001 - before the hook nothing is consumed; marker decides
        consumed = Path(MARKER_PATH).exists()
        print("G1_ONESHOT_ERROR", "(consumed)" if consumed else "(not consumed)", _redact(f"{type(exc).__name__}: {exc}"))
        if not consumed:
            return 8
        # R2: consumed then crashed => final INVALID_RUN result (review #176 MINOR).
        files = build_outputs({"verdict": "INVALID_RUN", "stage": "after_consume", "consumed": True, "flags": [],
                               "reason": _redact(f"{type(exc).__name__}: {exc}")}, [], {**meta, "github_sha": a.github_sha})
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
