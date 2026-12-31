"""Syntetické testy delta kroku 3 oddílu J (bez cen, bez sítě)."""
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


def ledger(**kw):
    d = {
        "cutoff": "2027-01-01T23:59Z",
        "section_b_commits": [{"sha": A, "exists_on_github_at": "2026-12-31T15:04:52Z"},
                              {"sha": B, "exists_on_github_at": "2026-12-31T15:04:52Z"}],
        "section_b_prs": [{"pr": 92, "head_sha": A}, {"pr": 93, "head_sha": B}],
    }
    d.update(kw)
    return d


PRS = [{"pr": 92, "head_sha": A}, {"pr": 93, "head_sha": B}]


def test_no_delta_ok():
    r = pd.compute(ledger(), [A[:7], B], PRS, AFTER)
    assert r["status"] == "OK" and r["push_check"] == []


def test_before_cut_needs_review():
    assert pd.compute(ledger(), [A], PRS, BEFORE)["status"] == "NEEDS_REVIEW"


def test_new_commit_needs_push_check():
    r = pd.compute(ledger(), [A, C[:8]], PRS, AFTER)
    assert r["status"] == "NEEDS_PUSH_CHECK"
    assert r["push_check"] == [{"kind": "commit", "id": C[:8], "reason": "není v předcutovém ledgeru"}]


def test_changed_and_new_pr_head():
    r = pd.compute(ledger(), [A], [{"pr": 92, "head_sha": C}, {"pr": 93, "head_sha": B},
                                   {"pr": 200, "head_sha": C}], AFTER)
    kinds = sorted(x["kind"] for x in r["push_check"])
    assert r["status"] == "NEEDS_PUSH_CHECK" and kinds == ["pr_head", "pr_new"]


def test_missing_or_malformed_pr_head_fail_closed():
    assert pd.compute(ledger(), [A], [{"pr": 92, "head_sha": A}], AFTER)["status"] == "NEEDS_REVIEW"
    assert pd.compute(ledger(), [A], [{"pr": 92, "head_sha": A}, {"pr": 93, "head_sha": None}],
                      AFTER)["status"] == "NEEDS_REVIEW"
    assert pd.compute(ledger(), [A], None, AFTER)["status"] == "NEEDS_REVIEW"


def test_malformed_ledger_fail_closed():
    assert pd.compute(ledger(cutoff="x"), [A], PRS, AFTER)["status"] == "NEEDS_REVIEW"
    assert pd.compute(ledger(section_b_commits=[]), [A], PRS, AFTER)["status"] == "NEEDS_REVIEW"
    bad = ledger(section_b_commits=[{"sha": A, "exists_on_github_at": "2027-01-02T00:00:00Z"}])
    r = pd.compute(bad, [A], PRS, AFTER)
    assert r["status"] == "NEEDS_REVIEW"  # doloženo až po cutu => v ledgeru se nepočítá
    dup = ledger(section_b_prs=[{"pr": 92, "head_sha": A}, {"pr": 92, "head_sha": B}])
    assert pd.compute(dup, [A], PRS, AFTER)["status"] == "NEEDS_REVIEW"


def test_ambiguous_prefix_not_matched():
    a2 = "a" * 39 + "f"
    led = ledger(section_b_commits=[{"sha": A, "exists_on_github_at": "2026-12-31T15:00:00Z"},
                                    {"sha": a2, "exists_on_github_at": "2026-12-31T15:00:00Z"}])
    r = pd.compute(led, ["aaaaaaa"], PRS, AFTER)
    assert r["status"] == "NEEDS_PUSH_CHECK"


def test_section_b_extraction():
    basis = f"## A.\n`{C[:7]}`\n## B. x\n| r | `{A[:7]}` `{B}` |\n## C. y\n`{C[:9]}`\n"
    assert pd.section_b_commits(basis) == sorted([A[:7], B])
    assert pd.section_b_commits("bez oddílů") is None
    assert pd.compute(ledger(), None, PRS, AFTER)["status"] == "NEEDS_REVIEW"
