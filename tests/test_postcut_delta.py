"""Syntetické testy delta kroku 3 oddílu J (bez cen, bez sítě). R2 dle Dot POSTCUT-DELTA-R1."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "autopilot"))
import postcut_delta as pd  # noqa: E402

A = "a" * 40
B = "b" * 40
C = "c" * 40
AFTER = datetime(2027, 1, 2, 0, 10, tzinfo=timezone.utc)
BEFORE = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
OBS = "2026-12-31T15:04:52Z"


def ledger(**kw):
    d = {
        "cutoff": "2027-01-01T23:59Z",
        "section_b_commits": [{"sha": A, "exists_on_github_at": OBS},
                              {"sha": B, "exists_on_github_at": OBS}],
        "section_b_prs": [{"pr": 92, "head_sha": A, "observed_at": OBS},
                          {"pr": 93, "head_sha": B, "observed_at": OBS}],
    }
    d.update(kw)
    return d


PRS = [{"pr": 92, "head_sha": A}, {"pr": 93, "head_sha": B}]
SPRS = [92, 93]


def st(*a):
    return pd.compute(*a)["status"]


def test_no_delta_ok():
    r = pd.compute(ledger(), [A[:7], B], SPRS, PRS, AFTER)
    assert r["status"] == "OK" and r["push_check"] == []


def test_before_cut_needs_review():
    assert st(ledger(), [A], SPRS, PRS, BEFORE) == "NEEDS_REVIEW"


def test_new_commit_needs_push_check():
    r = pd.compute(ledger(), [A, C[:8]], SPRS, PRS, AFTER)
    assert r["status"] == "NEEDS_PUSH_CHECK"
    assert r["push_check"] == [{"kind": "commit", "id": C[:8], "reason": "není v předcutovém ledgeru"}]


def test_changed_and_new_pr_head():
    r = pd.compute(ledger(), [A], SPRS, [{"pr": 92, "head_sha": C}, {"pr": 93, "head_sha": B},
                                         {"pr": 200, "head_sha": C}], AFTER)
    kinds = sorted(x["kind"] for x in r["push_check"])
    assert r["status"] == "NEEDS_PUSH_CHECK" and kinds == ["pr_head", "pr_new"]


def test_missing_or_malformed_pr_head_fail_closed():
    assert st(ledger(), [A], SPRS, [{"pr": 92, "head_sha": A}], AFTER) == "NEEDS_REVIEW"
    assert st(ledger(), [A], SPRS, [{"pr": 92, "head_sha": A}, {"pr": 93, "head_sha": None}], AFTER) == "NEEDS_REVIEW"
    assert st(ledger(), [A], SPRS, None, AFTER) == "NEEDS_REVIEW"


def test_malformed_ledger_fail_closed():
    assert st(ledger(cutoff="x"), [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"
    assert st(ledger(section_b_commits=[]), [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"
    bad = ledger(section_b_commits=[{"sha": A, "exists_on_github_at": "2027-01-02T00:00:00Z"}])
    assert st(bad, [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"
    dup = ledger(section_b_prs=[{"pr": 92, "head_sha": A, "observed_at": OBS},
                                {"pr": 92, "head_sha": B, "observed_at": OBS}])
    assert st(dup, [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"


def test_ambiguous_prefix_not_matched():
    a2 = "a" * 39 + "f"
    led = ledger(section_b_commits=[{"sha": A, "exists_on_github_at": OBS},
                                    {"sha": a2, "exists_on_github_at": OBS}])
    assert st(led, ["aaaaaaa"], SPRS, PRS, AFTER) == "NEEDS_PUSH_CHECK"


def test_section_b_extraction():
    basis = f"## A.\n`{C[:7]}` PR #1\n## B. x\n| r | `{A[:7]}` `{B}`, PR #92 (+ PR #93) |\n## C. y\n`{C[:9]}` PR #5\n"
    assert pd.section_b_commits(basis) == sorted([A[:7], B])
    assert pd.section_b_prs(basis) == [92, 93]
    assert pd.section_b_commits("bez oddílů") is None and pd.section_b_prs("bez oddílů") is None
    assert st(ledger(), None, SPRS, PRS, AFTER) == "NEEDS_REVIEW"


# --- Dot R1 MAJOR 1: nové PR v aktuálním oddílu B ---
def test_new_pr_in_section_b_not_ignored():
    r = pd.compute(ledger(), [A], [92, 93, 300], PRS + [{"pr": 300, "head_sha": C}], AFTER)
    assert r["status"] == "NEEDS_PUSH_CHECK"
    assert r["push_check"][0]["kind"] == "pr_new" and r["push_check"][0]["id"] == "#300"
    # nové PR v B bez zjištěného headu => NEEDS_REVIEW (ne OK)
    assert st(ledger(), [A], [92, 93, 300], PRS, AFTER) == "NEEDS_REVIEW"
    assert st(ledger(), [A], None, PRS, AFTER) == "NEEDS_REVIEW"


# --- Dot R1 MAJOR 2: pevný cut, observed_at PR ---
def test_pinned_cutoff_and_pr_observed_at():
    assert st(ledger(cutoff="2027-01-05T00:00Z"), [A], SPRS, PRS, datetime(2027, 1, 6, tzinfo=timezone.utc)) == "NEEDS_REVIEW"
    assert st(ledger(cutoff="2026-12-01T00:00Z"), [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"
    late = ledger(section_b_prs=[{"pr": 92, "head_sha": A, "observed_at": "2027-01-02T00:00:00Z"},
                                 {"pr": 93, "head_sha": B, "observed_at": OBS}])
    assert st(late, [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"
    noobs = ledger(section_b_prs=[{"pr": 92, "head_sha": A}, {"pr": 93, "head_sha": B, "observed_at": OBS}])
    assert st(noobs, [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"
    short = ledger(section_b_prs=[{"pr": 92, "head_sha": A[:7], "observed_at": OBS},
                                  {"pr": 93, "head_sha": B, "observed_at": OBS}])
    assert st(short, [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"


# --- Dot R1 MAJOR 3: duplicity a krátké heady v current, ne-dict ledger ---
def test_duplicate_and_short_current_heads():
    assert st(ledger(), [A], SPRS, PRS + [{"pr": 92, "head_sha": C}], AFTER) == "NEEDS_REVIEW"
    assert st(ledger(), [A], SPRS, [{"pr": 92, "head_sha": C}] + PRS, AFTER) == "NEEDS_REVIEW"
    assert st(ledger(), [A], SPRS, [{"pr": 92, "head_sha": A[:7]}, {"pr": 93, "head_sha": B}], AFTER) == "NEEDS_REVIEW"
    assert st([1, 2], [A], SPRS, PRS, AFTER) == "NEEDS_REVIEW"
    assert st(ledger(), [A], SPRS, [{"pr": True, "head_sha": A}] + PRS, AFTER) == "NEEDS_REVIEW"


# --- CLI se stubem fetch ---
def _files(tmp_path, led, basis_prs="PR #92 (+ PR #93)"):
    lp = tmp_path / "ledger.json"
    lp.write_text(json.dumps(led), encoding="utf-8")
    bp = tmp_path / "basis.md"
    bp.write_text(f"## A.\n## B.\n| x | `{A[:7]}`, {basis_prs} |\n## C.\n", encoding="utf-8")
    return ["--ledger", str(lp), "--basis", str(bp), "--now", "2027-01-02T00:10Z"]


def test_cli_fetch_uses_section_b(tmp_path, capsys):
    asked = []

    def stub(nums):
        asked.append(list(nums))
        return [{"pr": n, "head_sha": {92: A, 93: B}.get(n, C)} for n in nums]

    args = _files(tmp_path, ledger(), "PR #92 (+ PR #93), PR #400")
    assert pd.main(args + ["--fetch-prs"], fetcher=stub) == 1
    assert asked == [[92, 93, 400]]
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "NEEDS_PUSH_CHECK" and out["push_check"][0]["id"] == "#400"

    assert pd.main(_files(tmp_path, ledger()) + ["--fetch-prs"], fetcher=stub) == 0


def test_cli_fail_closed(tmp_path, capsys):
    def boom(nums):
        raise RuntimeError("síť")

    assert pd.main(_files(tmp_path, ledger()) + ["--fetch-prs"], fetcher=boom) == 2
    assert pd.main(_files(tmp_path, [1, 2]) + ["--fetch-prs"], fetcher=lambda n: []) == 2
    assert pd.main(_files(tmp_path, "text") + ["--fetch-prs"], fetcher=lambda n: []) == 2
    args = _files(tmp_path, ledger())
    args[-1] = "2027-01-01T12:00Z"  # před cutem
    assert pd.main(args + ["--fetch-prs"], fetcher=lambda n: [{"pr": x, "head_sha": A} for x in n]) == 2
    capsys.readouterr()
