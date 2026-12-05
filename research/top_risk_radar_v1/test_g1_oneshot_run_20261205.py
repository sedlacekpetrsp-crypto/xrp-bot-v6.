"""Synthetic dry-run tests for the G1 one-shot run (manifest v4 par. 9, R1/R2, D4).

No network, no market data, no git. Every verdict here is on synthetic rows and is NOT a G1 result.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from research.top_risk_radar_v1 import g1_oneshot_run as os1
from research.top_risk_radar_v1 import g1_secondary_metrics as sm
from research.top_risk_radar_v1.test_g1_b4b_runner_20261205 import BASE, MANIFEST, PREGATE, ROWS

LOCKED = "c" * 40
HEAD = "d" * 40
SHAS = {"freeze_manifest": "1" * 64, "g0_manifest": "2" * 64, "pregate": "3" * 64}
LOCK = {"version": os1.LOCK_VERSION, "locked_sha": LOCKED, "confirm": f"G1-ONE-SHOT-{LOCKED}", "files_sha256": SHAS}


def facts(**kw):
    f = {"github_sha": HEAD, "github_ref": f"refs/heads/{os1.ONESHOT_BRANCH}", "event": "push",
         "confirm_input": None, "remote_head_sha": HEAD, "remote_paths_present": [],
         "locked_is_ancestor": True, "changed_paths": [os1.LOCK_PATH], "parents_of_github_sha": [LOCKED],
         "history_paths_touched": [], "consumed_tag_present": False, "previous_successful_runs": [],
         "previous_consuming_runs": [],
         "file_sha256": {os1.FROZEN_PATHS[k]: v for k, v in SHAS.items()},
         "freeze_first_line": "# Top Risk Radar V1 — G1 freeze manifest v4 — **LOCKED**",
         "locked_commit_paths": [os1.FREEZE_PATH], "locked_ci_success": True}
    f.update(kw)
    return f


def run(lock=LOCK, fx=None, hook=None, calls=None):
    calls = [] if calls is None else calls

    def rows():
        calls.append("rows")
        return ROWS
    return os1.run_oneshot(lock, fx or facts(), manifest=MANIFEST, pregate=PREGATE, build_rows=rows,
                           before_fit=hook or (lambda: calls.append("hook")), meta={"run_id": "synthetic"})


RESULT, FILES = run()
BODY = json.loads(FILES["result.json"])


def test_dry_run_reaches_verdict_identical_to_offline_runner():
    assert BODY["verdict"] == BASE["verdict"] and BODY["consumed"] is True
    assert BODY["evaluation"]["status"] == "ONE_SHOT_REAL_DATA" and BODY["label"] == "ONE_SHOT_GUARDED"
    assert BODY["evaluation"]["pooled_bss"] == pytest.approx(BASE["evaluation"]["pooled_bss"], abs=0)
    assert BODY["oneshot"]["locked_sha"] == LOCKED and BODY["oneshot"]["github_sha"] == HEAD


def test_all_par9_artefacts_and_sha256sums():
    want = {"result.json", "predictions.csv", "folds.json", "episodes.csv", "metrics_by_fold.csv",
            "ci.json", "command_log.txt", "SHA256SUMS"}
    assert set(FILES) == want
    sums = dict(reversed(line.split("  ")) for line in FILES["SHA256SUMS"].splitlines())
    assert set(sums) == want - {"SHA256SUMS"}
    for n, h in sums.items():
        assert hashlib.sha256(FILES[n].encode()).hexdigest() == h


def test_independent_recount_matches_and_is_separate_code():
    rc = BODY["independent_bss_recount"]
    assert rc["status"] == "MATCH" and rc["problems"] == []
    assert abs(rc["pooled"] - BODY["evaluation"]["pooled_bss"]) < 1e-12
    src = Path(os1.__file__).read_text()
    body = src[src.index("def independent_bss_recount"):src.index("def compare_recount")]
    assert "evaluate_g1" not in body and "stratified" not in body and "_bss(" not in body


def test_recount_mismatch_turns_verdict_invalid(monkeypatch):
    real = os1.independent_bss_recount

    def off(text):
        rc = real(text)
        rc["pooled"] += 1e-6
        return rc
    monkeypatch.setattr(os1, "independent_bss_recount", off)
    _, files = run()
    body = json.loads(files["result.json"])
    assert body["verdict"] == "INVALID_RUN" and "BSS_RECOUNT_MISMATCH" in body["flags"]
    assert body["verdict_before_recount"] == BASE["verdict"]


def test_predictions_csv_rows_match_assembly_and_records():
    rd = list(csv.DictReader(io.StringIO(FILES["predictions.csv"])))
    asm = RESULT["_assembly"]
    assert len(rd) == sum(len(f["y"]) for f in asm["folds"])
    for row in rd:
        assert row["p_candidate"] == row["p_b3"]
        assert row["p_reference"] == row["p_" + row["reference_name"].lower()]


def test_folds_json_carries_selection_and_fit_sha():
    fj = json.loads(FILES["folds.json"])
    assert len(fj) == 5 and all("fit_sha256" in f and "chosen_C" in f and "reference" in f for f in fj)
    assert all("predictions" not in f for f in fj)


def test_secondary_metrics_present_and_not_in_verdict():
    sec = BODY["secondary"]
    assert sec["affects_verdict"] is False and len(sec["per_fold"]) == len(RESULT["_assembly"]["folds"])
    for pf in sec["per_fold"]:
        assert pf["n_train_predictions"] > 0 and 0 < pf["alarm_threshold_p90_train"] < 1
    assert sum(b["n"] for b in sec["reliability_candidate_pooled"]) == sec["pooled"]["n"]


@pytest.mark.parametrize("lock_mut,fx_kw,needle", [
    ({"version": "x"}, {}, "version"),
    ({"locked_sha": "C" * 40}, {}, "40-hex"),
    ({"confirm": "G1-ONE-SHOT-" + "e" * 40}, {}, "token"),
    ({}, {"event": "workflow_dispatch", "confirm_input": "nope"}, "dispatch"),
    ({}, {"event": "schedule"}, "not allowed"),
    ({}, {"github_ref": "refs/tags/x"}, "branch"),
    ({}, {"github_ref": "refs/heads/main"}, "branch"),
    ({}, {"remote_paths_present": [os1.MARKER_PATH]}, "ALREADY_CONSUMED"),
    ({}, {"remote_paths_present": [os1.RESULT_PATH]}, "ALREADY_CONSUMED"),
    ({}, {"remote_head_sha": "e" * 40}, "remote head"),
    ({}, {"github_sha": LOCKED, "remote_head_sha": LOCKED}, "committed after"),
    ({}, {"locked_is_ancestor": False}, "ancestor"),
    ({}, {"changed_paths": [os1.LOCK_PATH, "research/top_risk_radar_v1/g1_models.py"]}, "exactly"),
    ({}, {"changed_paths": []}, "exactly"),
    ({}, {"parents_of_github_sha": ["e" * 40]}, "direct"),
    ({}, {"parents_of_github_sha": [LOCKED, "e" * 40]}, "direct"),
    ({}, {"history_paths_touched": [os1.MARKER_PATH]}, "ALREADY_CONSUMED"),
    ({}, {"consumed_tag_present": True}, "ALREADY_CONSUMED"),
    ({}, {"consumed_tag_present": None}, "ALREADY_CONSUMED"),
    ({}, {"previous_successful_runs": ["123"]}, "ALREADY_CONSUMED"),
    ({}, {"previous_successful_runs": None}, "ALREADY_CONSUMED"),
    # review #177 m2: earlier failed/cancelled/timed-out run (or earlier attempt) that may have consumed
    ({}, {"previous_consuming_runs": ["456"]}, "ALREADY_CONSUMED"),
    ({}, {"previous_consuming_runs": None}, "ALREADY_CONSUMED"),
    ({"files_sha256": {**SHAS, "pregate": "9" * 64}}, {}, "SHA-256"),
    # review #177 M1: the locked commit must really be LOCKED, lock-only, with green exact-SHA CI
    ({}, {"freeze_first_line": "# G1 freeze manifest v4 — **NÁVRH, NEZAMČENO, NESPUŠTĚNO**"}, "NOT_LOCKED"),
    ({}, {"freeze_first_line": "# G1 freeze manifest v4 — **LOCKED** (NEZAMČENO)"}, "NOT_LOCKED"),
    ({}, {"freeze_first_line": None}, "NOT_LOCKED"),
    ({}, {"locked_commit_paths": [os1.FREEZE_PATH, "research/top_risk_radar_v1/g1_models.py"]}, "NOT_LOCKED"),
    ({}, {"locked_commit_paths": None}, "NOT_LOCKED"),
    ({}, {"locked_ci_success": None}, "NOT_LOCKED"),
    ({}, {"locked_ci_success": False}, "NOT_LOCKED"),
])
def test_guard_fails_closed_before_download_and_hook(lock_mut, fx_kw, needle):
    calls = []
    with pytest.raises(os1.GuardError, match=needle):
        run(lock={**LOCK, **lock_mut}, fx=facts(**fx_kw), calls=calls)
    assert calls == []


def test_missing_lock_file_is_guard_failure():
    with pytest.raises(os1.GuardError):
        run(lock={})


def test_dispatch_with_correct_token_is_accepted():
    _, files = run(fx=facts(event="workflow_dispatch", confirm_input=LOCK["confirm"]))
    assert json.loads(files["result.json"])["consumed"] is True


def test_recount_detects_candidate_reference_mismapping():
    text = FILES["predictions.csv"]
    lines = text.splitlines()
    hdr = lines[0].split(",")
    row = lines[1].split(",")
    row[hdr.index("p_reference")] = row[hdr.index("p_b3")]
    with pytest.raises(ValueError, match="mapping"):
        os1.independent_bss_recount("\n".join([lines[0], ",".join(row), *lines[2:]]) + "\n")


def test_hook_failure_is_not_consumed_and_produces_no_metrics():
    def boom():
        raise RuntimeError("non-fast-forward")
    res, files = run(hook=boom)
    body = json.loads(files["result.json"])
    assert (body["verdict"], body["stage"], body["consumed"]) == ("INVALID_RUN", "consume", False)
    assert "predictions.csv" not in files and "secondary" not in body


# --- workflow trigger audit (B8 for the new workflow) ---

WF = (Path(__file__).resolve().parents[2] / ".github/workflows/g1-performance-oneshot.yml").read_text()


def test_workflow_triggers_are_lock_push_and_dispatch_only():
    on = WF[WF.index("\non:"):WF.index("\npermissions:")]
    assert re.findall(r"^  (\w+):", on, re.M) == ["push", "workflow_dispatch"]
    assert "schedule" not in on and "pull_request" not in on and "workflow_run" not in on
    assert f"branches: [{os1.ONESHOT_BRANCH}]" in on
    assert re.findall(r"- '([^']+)'", on) == [os1.LOCK_PATH]


def test_workflow_limits_and_pins():
    assert "cancel-in-progress: false" in WF and "timeout-minutes: 60" in WF
    assert "python-version: '3.11'" in WF
    # Q67d: exact package set without resolver + actions pinned to full commit SHA
    assert "pip install --no-deps --only-binary=:all: -r research/top_risk_radar_v1/g1_requirements_lock.txt && python -m pip check && python -m pip freeze" in WF
    lock = (Path(__file__).resolve().parent / "g1_requirements_lock.txt").read_text()
    pins = dict(re.findall(r"^([a-z0-9_-]+)==(\S+)$", lock, re.M))
    assert {k: pins.get(k) for k in ("numpy", "scikit-learn", "pytest", "scipy", "joblib", "threadpoolctl")} == {
        "numpy": "2.1.3", "scikit-learn": "1.5.2", "pytest": "8.3.3",
        "scipy": "1.17.1", "joblib": "1.6.0", "threadpoolctl": "3.8.0"}
    assert all(not ln.strip() or ln.startswith("#") or re.fullmatch(r"[a-z0-9_-]+==\S+", ln)
               for ln in lock.splitlines())                 # only exact pins, no ranges/extra options
    uses = re.findall(r"uses: (\S+)", WF)
    assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u) for u in uses)
    # run #177: a plain-scalar `run:` containing ": " is invalid YAML (workflow silently never runs) => block scalars only
    root = Path(__file__).resolve().parents[2] / ".github/workflows"
    for wf in (WF, (root / "xrp-radar-unit-tests.yml").read_text()):
        assert not re.search(r"^\s*run: (?!\|).*: ", wf, re.M)
    assert "fetch-depth: 0" in WF and "secrets." not in WF
    # no ${{ }} expression inside any run: block (script injection); inputs only via env
    for block in re.findall(r"run: \|\n((?:          .*\n?)+)", WF):
        assert "${{ github.event" not in block
    assert "CONSUMED.json" in WF and "--force" not in WF and "persist-credentials: false" in WF
    assert "'consumed') is True" in WF                     # commit only a consumed result


# --- review #177 m2: classification of earlier runs/attempts (fail-closed) ---

def _st(name, conclusion, status="completed"):
    return {"name": name, "status": status, "conclusion": conclusion}


def _job(*steps, conclusion="failure", started="2026-12-06T00:00:00Z"):
    return {"steps": list(steps), "conclusion": conclusion, "started_at": started}


R, NC = os1.RUN_STEP_NAME, os1.NOT_CONSUMED_STEP_NAME


@pytest.mark.parametrize("jobs,bad", [
    ([], False),                                                       # 0 jobs (invalid YAML runs of #177)
    ([_job(conclusion=None, started=None)], False),                    # queued, never ran
    ([_job(_st("Set up job", "success"), _st(R, "skipped"), _st(NC, "skipped"))], False),  # pip/tests failed
    ([_job(_st(R, "success"), _st(NC, "success"))], False),            # guard refused / POWER_NO_GO before fit
    ([_job(_st(R, "success"), _st(NC, "skipped"), conclusion="success")], True),  # consumed success
    ([_job(_st(R, "success"), _st(NC, "skipped"))], True),             # consumed then failed
    ([_job(_st(R, "cancelled"), _st(NC, "skipped"), conclusion="cancelled")], True),
    ([_job(_st(R, None, status="in_progress"))], True),                # lost runner / timed out mid-step
    ([_job(conclusion="timed_out")], True),                            # ran but no step data => fail-closed
    ([_job(_st(R, "success"), _st(NC, "failure"))], True),
    ([_job(_st("Set up job", "success"), _st("Run renamed step", "success"))], True),   # review #178 MAJOR
    ([_job(_st("Set up job", "success"), conclusion="success")], True),
    ([_job(_st(R, "success"), _st(NC, "success")), _job(_st(R, "success"), _st(NC, "skipped"))], True),
])
def test_classify_previous_runs_fail_closed(jobs, bad):
    assert os1.classify_previous_runs([("42", jobs)]) == (["42"] if bad else [])


def test_previous_consuming_runs_includes_earlier_attempts_of_current_run(monkeypatch):
    consumed = _job(_st(R, "success"), _st(NC, "skipped"), conclusion="success")
    consumed["run_attempt"] = 1
    current = _job(_st(R, None, status="in_progress"), conclusion=None)
    current["run_attempt"] = 2
    api = {"runs?per_page=100": {"total_count": 1, "workflow_runs": [{"id": 77}]},
           "77/jobs": {"jobs": [consumed, current]}}
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(os1, "_gh_json", lambda path: next(v for k, v in api.items() if path.endswith(k) or k in path))
    assert os1.previous_consuming_runs("77", "2") == ["77/earlier-attempt"]
    api["77/jobs"] = {"jobs": [current]}
    assert os1.previous_consuming_runs("77", "2") == []
    api["77/jobs"] = {"total_count": 101, "jobs": [current]}
    assert os1.previous_consuming_runs("77", "2") == ["77/TOO_MANY_JOBS_UNCHECKED"]
    api["runs?per_page=100"] = {"total_count": 101, "workflow_runs": [{"id": 77}]}
    assert os1.previous_consuming_runs("77", "2") == ["TOO_MANY_RUNS_UNCHECKED"]


def test_workflow_step_names_match_guard_contract():
    # no PyYAML in the pinned set (g1_requirements_lock.txt) => plain-text checks on the step list
    blocks = re.split(r"\n      - ", WF[WF.index("    steps:"):])
    names = [m.group(1) if (m := re.match(r"name: (.+)", b)) else None for b in blocks]
    i, j = names.index(os1.RUN_STEP_NAME), names.index(os1.NOT_CONSUMED_STEP_NAME)
    assert j == i + 1 and "\n        id: run\n" in blocks[i]
    assert "\n        if: always() && steps.run.outputs.consumed == 'false'\n" in blocks[j]
    assert 'echo "consumed=false"' in blocks[i] and '--run-attempt "$GITHUB_RUN_ATTEMPT"' in blocks[i]


def test_m5_ci_recount_pending_manual_blocks_interpretation():
    assert BODY["ci_recount"] == "PENDING_MANUAL"
    assert BODY["interpretation"].startswith("BLOCKED_UNTIL_INDEPENDENT_CI_RECOUNT")


# --- secondary metric units ---

def test_average_precision_known_values():
    assert sm.average_precision([1, 0, 1, 0], [0.9, 0.8, 0.7, 0.1]) == pytest.approx((1 + 2 / 3) / 2)
    assert sm.average_precision([0, 0], [0.5, 0.4]) is None
    assert sm.average_precision([1, 0], [0.5, 0.5]) == pytest.approx(0.5)


def test_episode_precision_recall_and_undefined():
    d0 = datetime(2024, 1, 1)
    keys = [d0 + timedelta(days=i) for i in range(60)]
    y = [1 if i in (5, 6, 40) else 0 for i in range(60)]
    alert = [i in (6, 25) for i in range(60)]
    c = sm.episode_counts(keys, y, alert)
    assert (c["positive_episodes"], c["positive_episodes_hit"], c["alert_episodes"], c["alert_episodes_true"]) == (2, 1, 2, 1)
    r = sm._ratios(sm.episode_counts(keys, y, [False] * 60))
    assert r["episode_precision"] == "UNDEFINED" and r["episode_recall"] == 0.0


def test_log_loss_and_reliability():
    assert sm.log_loss([1, 0], [0.5, 0.5]) == pytest.approx(0.6931471805599453)
    rel = sm.reliability([1, 0, 1], [0.05, 0.95, 1.0])
    assert rel[0]["n"] == 1 and rel[9]["n"] == 2 and rel[9]["observed"] == 0.5


# --- real git wiring on a temporary repo with a bare remote (review #176 BLOCKER 1 / MAJOR 2) ---

import subprocess


def _g(cwd, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    bare, work = tmp_path / "remote.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", "-b", os1.ONESHOT_BRANCH, str(work)], check=True)
    for path in os1.FROZEN_PATHS.values():
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        (work / path).write_text("frozen " + path)
    _g(work, "add", "-A")
    _g(work, "commit", "-qm", "locked")
    locked = _g(work, "rev-parse", "HEAD")
    (work / os1.LOCK_PATH).write_text("{}")
    _g(work, "add", "-A")
    _g(work, "commit", "-qm", "lock")
    _g(work, "remote", "add", "origin", str(bare))
    _g(work, "push", "-q", "origin", f"HEAD:refs/heads/{os1.ONESHOT_BRANCH}")
    monkeypatch.chdir(work)
    return work, bare, locked


def _facts(work, bare, locked):
    head = _g(work, "rev-parse", "HEAD")
    return os1.collect_facts(head, f"refs/heads/{os1.ONESHOT_BRANCH}", "push", None, {"locked_sha": locked},
                             remote=str(bare))


def test_git_facts_fresh_lock_commit(repo):
    work, bare, locked = repo
    f = _facts(work, bare, locked)
    assert f["parents_of_github_sha"] == [locked] and f["changed_paths"] == [os1.LOCK_PATH]
    assert f["remote_head_sha"] == f["github_sha"] and f["consumed_tag_present"] is False
    assert f["history_paths_touched"] == [] and f["remote_paths_present"] == []


def test_marker_push_then_rerun_by_deleting_results_is_refused(repo):
    work, bare, locked = repo
    os1.push_marker({"run_id": "1"}, remote=str(bare))()
    assert _g(work, "ls-remote", "--tags", str(bare))                      # tag pushed atomically
    # BLOCKER 1 scenario: delete the out dir, touch the lock file, ordinary push
    _g(work, "rm", "-rq", os1.OUT_DIR)
    (work / os1.LOCK_PATH).write_text("{ }")
    _g(work, "commit", "-qam", "rerun attempt")
    _g(work, "push", "-q", "origin", f"HEAD:refs/heads/{os1.ONESHOT_BRANCH}")
    f = _facts(work, bare, locked)
    assert f["changed_paths"] == [os1.LOCK_PATH]                          # tree diff alone would pass
    assert f["parents_of_github_sha"] != [locked]
    assert os1.MARKER_PATH in f["history_paths_touched"] and f["consumed_tag_present"] is True


def test_force_push_back_to_lock_commit_still_refused_by_tag(repo):
    work, bare, locked = repo
    lock_commit = _g(work, "rev-parse", "HEAD")
    os1.push_marker({"run_id": "1"}, remote=str(bare))()
    _g(work, "reset", "-q", "--hard", lock_commit)
    _g(work, "push", "-qf", "origin", f"HEAD:refs/heads/{os1.ONESHOT_BRANCH}")
    f = _facts(work, bare, locked)
    assert f["parents_of_github_sha"] == [locked] and f["history_paths_touched"] == []
    assert f["consumed_tag_present"] is True


def test_failed_marker_push_rolls_back_local_marker(repo):
    # push rejected by the reachable remote (pre-receive hook) and ls-remote shows no tag => not consumed
    work, bare, locked = repo
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    head = _g(work, "rev-parse", "HEAD")
    with pytest.raises(os1.GitError):
        os1.push_marker({"run_id": "1"}, remote=str(bare))()
    assert _g(work, "rev-parse", "HEAD") == head and not (work / os1.MARKER_PATH).exists()
    assert _g(work, "tag", "-l") == "" and _g(work, "status", "--porcelain") == ""


def test_marker_push_error_with_unknown_remote_state_keeps_marker(repo):
    # review #178: remote unreachable after the push error => cannot prove the push did not land => consumed
    work, bare, locked = repo
    with pytest.raises(os1.GitError):
        os1.push_marker({"run_id": "1"}, remote=str(work / "does-not-exist.git"))()
    assert (work / os1.MARKER_PATH).exists()


def test_marker_push_error_but_tag_landed_keeps_marker(repo, monkeypatch):
    # review #178: the server accepted the atomic push, the client saw an error => consumed, no rollback
    work, bare, locked = repo
    real = os1._git

    def flaky(*args, check=True):
        cp = real(*args, check=check)
        if args[:2] == ("push", "--atomic"):
            raise os1.GitError("simulated client-side error after server accepted the push")
        return cp
    monkeypatch.setattr(os1, "_git", flaky)
    with pytest.raises(os1.GitError):
        os1.push_marker({"run_id": "1"}, remote=str(bare))()
    assert (work / os1.MARKER_PATH).exists()
    assert _g(bare, "tag", "-l") == os1.CONSUMED_TAG


def test_git_error_redacts_token(repo, monkeypatch):
    work, bare, locked = repo
    monkeypatch.setenv("PUSH_TOKEN", "ghs_SECRET123")
    url = "https://x-access-token:ghs_SECRET123@127.0.0.1:9/none.git"
    with pytest.raises(os1.GitError) as ei:
        os1._git("push", url, "HEAD:refs/heads/x")
    assert "ghs_SECRET123" not in str(ei.value) and "***" in str(ei.value)
    assert "SECRET" not in os1._redact("x-access-token:SECRETX@github.com")       # URL form, any token
    assert "SECRET" not in os1._redact("fatal: bad token ghs_SECRET123 in header")  # bare env token


def test_git_facts_locked_commit_paths_and_first_line(repo):
    work, bare, locked = repo
    f = _facts(work, bare, locked)
    # fixture's locked commit adds all frozen files (not a lock-only commit) => guard would refuse
    assert sorted(f["locked_commit_paths"] or []) != [os1.FREEZE_PATH] or f["locked_commit_paths"] is None
    assert f["freeze_first_line"] == "frozen " + os1.FREEZE_PATH and f["locked_ci_success"] is None

