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
    assert [h for h, _, _ in rows] == ["H1", "H2", "H3"]
    assert not any(rdv.passed(v, c) for _, v, c in rows)


def test_passed_classification_fail_closed():
    # Dot DOT-20261230-0430-DEADLINE-RENDER-R1 MAJOR 1: holé GO / data-only / G0 PASS nejsou PROŠLO
    for v in ["PASS (G1–G8)", "GO", "GO archivace", "GO data-only", "PASS G0; holdout neotevřen",
              "PROŠLO", "HOLD", "UNKNOWN", "NO-GO G0", "INCONCLUSIVE",
              "FULL_OOS_PASS frozen=abc1234 costs=x1,x2 gates=ALL"]:
        assert not rdv.passed(v, "`abc1234`"), v
    ok = "FULL_OOS_PASS frozen=abc1234 costs=x1,x2,x3 gates=ALL"
    assert rdv.passed(ok, "`abc1234`, PR #1")
    assert not rdv.passed(ok, "`fff9999`")  # identita nesedí s citovaným commitem


def test_before_deadline_is_draft_even_with_final():
    txt = rdv.render(CHECK, BASIS, BEFORE, True, None)
    assert txt.startswith("# NÁVRH VERDIKTU")
    assert "NEPROŠLO" in txt and "0/3" in txt and "N 496" in txt
    assert "> [NÁVRH — NEODESÍLAT] " in txt and "\nText notifikace:\n" not in txt


def test_after_deadline_final_and_forward_line():
    s = {"days": 12, "blocks": 72, "last_day": "2026-12-31",
         "x1": {"gross_bp_per_block": -9.5, "cost_bp_per_block": 17.6, "net_return": -0.18, "missing_legs": 1},
         "x2": {"net_return": -0.27}}
    txt = rdv.render(CHECK, BASIS, AFTER, True, s)
    assert txt.startswith("# VERDIKT: ")
    assert "\nText notifikace:\n" in txt and "NEODESÍLAT" not in txt
    assert "NEPOČÍTÁ se do kritéria A" in txt and "hrubě -9.50 bp/blok" in txt
    assert "chybějící nohy 1" in txt


def test_mismatch_refuses(tmp_path):
    p = tmp_path / "c.json"
    p.write_text('{"verdict": "MISMATCH"}', encoding="utf-8")
    assert rdv.main(["--check-json", str(p)]) == 2


import hashlib
import json
import subprocess
import sys

_c = pathlib.Path(__file__).resolve().parents[1] / "tools" / "autopilot" / "check_deadline_basis.py"


def _setup(tmp_path, basis=BASIS, checked_at="2027-01-02T08:00:00Z", **over):
    b = tmp_path / "b.md"
    b.write_text(basis, encoding="utf-8")
    r = tmp_path / "r.md"
    r.write_text("registr\n", encoding="utf-8")
    chk = dict(CHECK, basis=str(b), registry=str(r), problems=[], checked_at=checked_at,
               basis_sha256=hashlib.sha256(b.read_bytes()).hexdigest(),
               registry_sha256=hashlib.sha256(r.read_bytes()).hexdigest())
    chk.update(over)
    p = tmp_path / "c.json"
    p.write_text(json.dumps(chk), encoding="utf-8")
    return b, r, p


def test_valid_check_renders(tmp_path, capsys):
    _, _, p = _setup(tmp_path)
    assert rdv.main(["--check-json", str(p), "--now", "2027-01-02T08:00:00Z", "--final"]) == 0
    assert capsys.readouterr().out.startswith("# VERDIKT: ")


def test_stale_match_changed_basis_refuses(tmp_path):
    b, _, p = _setup(tmp_path)
    b.write_text(BASIS.replace("NO-GO G0", "FULL_OOS_PASS frozen=abc1234 costs=x1,x2,x3 gates=ALL"), encoding="utf-8")
    assert rdv.main(["--check-json", str(p)]) == 2


def test_changed_registry_refuses(tmp_path):
    _, r, p = _setup(tmp_path)
    r.write_text("registr změněn\n", encoding="utf-8")
    assert rdv.main(["--check-json", str(p)]) == 2


def test_missing_hash_refuses(tmp_path):
    _, _, p = _setup(tmp_path, basis_sha256=None)
    assert rdv.main(["--check-json", str(p)]) == 2


def test_empty_section_b_refuses(tmp_path):
    empty = BASIS.split("| H1")[0] + "## C. Jinde\n"
    _, _, p = _setup(tmp_path, basis=empty)
    assert rdv.main(["--check-json", str(p)]) == 2


def test_problems_nonempty_refuses(tmp_path):
    _, _, p = _setup(tmp_path, problems=["x"])
    assert rdv.main(["--check-json", str(p)]) == 2


def test_final_requires_check_after_cut(tmp_path):
    _, _, p = _setup(tmp_path, checked_at="2027-01-01T23:00:00Z")
    assert rdv.main(["--check-json", str(p), "--now", "2027-01-02T08:00:00Z", "--final"]) == 2


REG = """| Datum | Hypotéza | Pozn |
|---|---|---|
| 2026-12-01 | XRP_VOLATILITY_HARVEST_V1 (N 466) | x |
| 2026-12-05 | ALPHA_ONE_1D | NO-GO, N +2 (468) |
| 2026-12-06 | BETA_TWO_1D | NO-GO, N +3 (471) |
"""
BAS = """# X
## A. k
N (počet pokusů pro DSR) 466 → **471**
## B. Pokusy
| Hypotéza | Commit | Hrana | Verdikt |
|---|---|---|---|
{rows}
## C. Jinde
- nic
## D. konec
"""
R1 = "| ALPHA_ONE_1D | - | x | NO-GO G0 |"
R2 = "| BETA_TWO_1D | - | y | NO-GO G0 |"


def _check(tmp_path, rows):
    (tmp_path / "reg.md").write_text(REG, encoding="utf-8")
    (tmp_path / "bas.md").write_text(BAS.format(rows=rows), encoding="utf-8")
    out = subprocess.run([sys.executable, str(_c), "--registry", "reg.md", "--basis", "bas.md",
                          "--now", "2027-01-02T00:30:00Z"], cwd=tmp_path, capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout)


def test_check_complete_basis_match(tmp_path):
    rc, d = _check(tmp_path, R1 + "\n" + R2)
    assert rc == 0 and d["verdict"] == "MATCH" and d["checked_at"] == "2027-01-02T00:30:00Z"
    assert len(d["basis_sha256"]) == 64 and d["section_b_rows"] == 2


def test_check_missing_row_is_mismatch(tmp_path):
    rc, d = _check(tmp_path, R1)  # BETA chybí v B, headline N 471 ponechán
    assert rc == 1 and d["verdict"] == "MISMATCH"
    assert any("chybí v oddílu B" in p for p in d["problems"])


def test_check_duplicate_row_is_mismatch(tmp_path):
    rc, d = _check(tmp_path, R1 + "\n" + R2 + "\n" + R2)
    assert rc == 1 and any("duplicitní" in p for p in d["problems"])


def test_check_empty_b_is_mismatch(tmp_path):
    rc, d = _check(tmp_path, "")
    assert rc == 1 and any("prázdný" in p or "chybí v oddílu B" in p for p in d["problems"])
