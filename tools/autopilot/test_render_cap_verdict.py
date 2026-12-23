from check_cap_review import parse
from render_cap_verdict import render

HEAD = "**FROZEN** test\n<!-- CAP-TABLE-START -->\n| ID | Datum | Položka | Třída | Verdikt | Commity |\n|---|---|---|---|---|---|\n"
TAIL = "<!-- CAP-TABLE-END -->\n"


def rows(*r):
    return parse(HEAD + "".join(r) + TAIL)


def test_preview_before_deadline_is_not_verdict():
    out = render(rows("| C1 | 2026-12-10 | x | TEST | NO-GO | abc1234 def5678 |\n"), "2026-12-23")
    assert out.startswith("# NÁHLED") and "Průběžně: CAP_FAIL" in out and "NEODESÍLAT" in out


def test_final_fail_proposes_slowdown_only():
    out = render(rows("| C1 | 2026-12-10 | x | TEST | NO-GO | abc1234 def5678 |\n",
                      "| C2 | 2026-12-11 | g | GATE | DONE | abc1234 |\n"), "2027-01-02")
    assert out.startswith("# VERDIKT") and "Verdikt: CAP_FAIL" in out
    assert "útlum" in out and "výslovném ano" in out and "NEODESÍLAT" not in out
    assert "| C2 |" not in out  # GATE se mezi testy neuvádí


def test_final_pass_asks_two_numbers():
    out = render(rows("| C1 | 2026-12-10 | x | TEST | PASS_3X | abc1234 def5678 |\n"), "2027-01-02")
    assert "Verdikt: CAP_PASS" in out and "2 čísla pro LIVE" in out and "C1" in out


def test_gate_done_never_passes():
    out = render(rows("| C1 | 2026-12-10 | g | GATE | DONE | abc1234 |\n"), "2027-01-02")
    assert "CAP_FAIL" in out and "TEST 0: žádný" in out
