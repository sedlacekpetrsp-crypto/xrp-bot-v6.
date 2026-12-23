import pytest

from check_cap_review import parse, validate, verdict

HEAD = "**FROZEN** test\n<!-- CAP-TABLE-START -->\n| ID | Datum | Položka | Třída | Verdikt | Commity |\n|---|---|---|---|---|---|\n"
TAIL = "<!-- CAP-TABLE-END -->\n"


def sheet(*rows):
    return HEAD + "".join(rows) + TAIL


def test_fail_without_pass():
    rows = parse(sheet("| C1 | 2026-12-10 | x | TEST | NO-GO | abc1234 def5678 |\n"))
    assert validate(rows) == [] and verdict(rows) == "CAP_FAIL"


def test_pass_needs_test_class_and_two_commits():
    rows = parse(sheet("| C1 | 2026-12-10 | x | TEST | PASS_3X | abc1234 def5678 |\n"))
    assert validate(rows) == [] and verdict(rows) == "CAP_PASS"
    bad = parse(sheet("| C1 | 2026-12-10 | x | GATE | PASS_3X | abc1234 |\n"))
    errs = validate(bad)
    assert any("jen u třídy TEST" in e for e in errs) and any("protokolu i výsledku" in e for e in errs)


def test_gate_pass_does_not_count():
    rows = parse(sheet("| C1 | 2026-12-10 | x | GATE | DONE | abc1234 |\n"))
    assert verdict(rows) == "CAP_FAIL"


def test_date_window_and_duplicates_and_unknown():
    rows = parse(sheet("| C1 | 2026-12-03 | x | TEST | FAIL | abc1234 |\n",
                       "| C1 | 2027-01-02 | y | FOO | MAYBE | zz |\n"))
    errs = validate(rows)
    assert sum("okno" in e for e in errs) == 2
    assert any("duplicitní" in e for e in errs)
    assert any("třída" in e for e in errs) and any("verdikt" in e for e in errs)
    assert any("neplatný hash" in e for e in errs)


def test_missing_commit_detected():
    rows = parse(sheet("| C1 | 2026-12-10 | x | TEST | FAIL | abc1234 |\n"))
    assert validate(rows, commit_exists=lambda h: False) == ["C1: commit abc1234 neexistuje"]


def test_requires_frozen_header():
    with pytest.raises(ValueError):
        parse(sheet().replace("**FROZEN**", "DRAFT"))
