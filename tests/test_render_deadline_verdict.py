import datetime as dt
import importlib.util
import pathlib

_p = pathlib.Path(__file__).resolve().parents[1] / "tools" / "autopilot" / "render_deadline_verdict.py"
_spec = importlib.util.spec_from_file_location("rdv", _p)
rdv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rdv)

BASIS = """# X
## B. Pokusy
| Hypotéza | Commit | Hrana | Verdikt |
|---|---|---|---|
| H1 | `abc1234` | x | NO-GO G0 |
| H2 | `abc1235` | y | INCONCLUSIVE, spotřebováno |
| H3 | `abc1236` | z | ZAMÍTNUTO (N +5) |
## C. Jinde
"""
CHECK = {"basis": "b.md", "verdict": "MATCH", "commits_checked": 3, "n_final_recount": 496}
UTC = dt.timezone.utc
AFTER = dt.datetime(2027, 1, 2, 8, 0, tzinfo=UTC)
BEFORE = dt.datetime(2026, 12, 30, 4, 0, tzinfo=UTC)


def test_section_b_rows_and_no_pass():
    rows = rdv.parse_section_b(BASIS)
    assert [h for h, _ in rows] == ["H1", "H2", "H3"]
    assert not any(rdv.passed(v) for _, v in rows)


def test_passed_classification():
    assert rdv.passed("PASS (G1–G8)")
    assert rdv.passed("GO")
    assert not rdv.passed("NO-GO G0")
    assert not rdv.passed("INCONCLUSIVE")


def test_before_deadline_is_draft_even_with_final():
    txt = rdv.render(CHECK, BASIS, BEFORE, True, None)
    assert txt.startswith("# NÁVRH VERDIKTU")
    assert "NEPROŠLO" in txt and "0/3" in txt and "N 496" in txt


def test_after_deadline_final_and_forward_line():
    s = {"days": 12, "blocks": 72, "last_day": "2026-12-31",
         "x1": {"gross_bp_per_block": -9.5, "cost_bp_per_block": 17.6, "net_return": -0.18, "missing_legs": 1},
         "x2": {"net_return": -0.27}}
    txt = rdv.render(CHECK, BASIS, AFTER, True, s)
    assert txt.startswith("# VERDIKT: ")
    assert "NEPOČÍTÁ se do kritéria A" in txt and "hrubě -9.50 bp/blok" in txt
    assert "chybějící nohy 1" in txt


def test_mismatch_refuses(tmp_path):
    p = tmp_path / "c.json"
    p.write_text('{"verdict": "MISMATCH"}', encoding="utf-8")
    assert rdv.main(["--check-json", str(p)]) == 2
