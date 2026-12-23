#!/usr/bin/env python3
"""Kontrola vyhodnocovacího listu stropu 2027-01-01 (reports/cap-review-*/CAP_REVIEW_SHEET.md).

Ověří: první řádek začíná **FROZEN**, tabulka mezi CAP-TABLE značkami má povolené třídy/verdikty,
unikátní ID, každý commit existuje v gitu (lze vypnout --no-git), a řádek TEST/PASS_3X má >= 2 commity
(protokol před daty + výsledek). Vypíše CAP_PASS / CAP_FAIL. rc: 0 = list v pořádku, 2 = vada listu.
Nic nespouští, jen čte.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

CLASSES = {"TEST", "GATE", "CHECK", "INFRA"}
VERDICTS = {"PASS_3X", "FAIL", "NO-GO", "INCONCLUSIVE", "INVALID_RUN", "DONE"}
HASH_RE = re.compile(r"^[0-9a-f]{7,40}$")


def parse(text: str):
    lines = text.splitlines()
    if not lines or not lines[0].startswith("**FROZEN**"):
        raise ValueError("první řádek musí začínat **FROZEN**")
    try:
        start = lines.index("<!-- CAP-TABLE-START -->")
        end = lines.index("<!-- CAP-TABLE-END -->")
    except ValueError:
        raise ValueError("chybí značky CAP-TABLE-START/END")
    rows = []
    for ln in lines[start + 1:end]:
        if not ln.startswith("|") or ln.startswith("| ID") or ln.startswith("|---"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) != 6:
            raise ValueError(f"řádek nemá 6 sloupců: {ln}")
        rid, date, item, cls, verdict, commits = cells
        rows.append({"id": rid, "date": date, "item": item, "cls": cls,
                     "verdict": verdict, "commits": commits.split()})
    if not rows:
        raise ValueError("prázdná tabulka")
    return rows


def validate(rows, commit_exists=None):
    errs = []
    seen = set()
    for r in rows:
        if r["id"] in seen:
            errs.append(f"{r['id']}: duplicitní ID")
        seen.add(r["id"])
        if not re.fullmatch(r"2026-12-\d\d|2027-01-0[12]", r["date"]):
            errs.append(f"{r['id']}: datum mimo okno stropu")
        elif not ("2026-12-04" <= r["date"] <= "2027-01-01"):
            errs.append(f"{r['id']}: datum mimo okno stropu")
        if r["cls"] not in CLASSES:
            errs.append(f"{r['id']}: neznámá třída {r['cls']}")
        if r["verdict"] not in VERDICTS:
            errs.append(f"{r['id']}: neznámý verdikt {r['verdict']}")
        if r["verdict"] == "PASS_3X" and r["cls"] != "TEST":
            errs.append(f"{r['id']}: PASS_3X jen u třídy TEST")
        if r["verdict"] == "PASS_3X" and len(r["commits"]) < 2:
            errs.append(f"{r['id']}: PASS_3X vyžaduje commit protokolu i výsledku")
        if not r["commits"]:
            errs.append(f"{r['id']}: chybí commit")
        for h in r["commits"]:
            if not HASH_RE.match(h):
                errs.append(f"{r['id']}: neplatný hash {h}")
            elif commit_exists is not None and not commit_exists(h):
                errs.append(f"{r['id']}: commit {h} neexistuje")
    return errs


def verdict(rows) -> str:
    return "CAP_PASS" if any(r["cls"] == "TEST" and r["verdict"] == "PASS_3X" for r in rows) else "CAP_FAIL"


def git_commit_exists(h: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"{h}^{{commit}}"],
                          capture_output=True).returncode == 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("--no-git", action="store_true")
    a = ap.parse_args(argv)
    try:
        rows = parse(open(a.sheet, encoding="utf-8").read())
    except ValueError as e:
        print(f"INVALID_SHEET: {e}")
        return 2
    errs = validate(rows, None if a.no_git else git_commit_exists)
    if errs:
        print("INVALID_SHEET:\n  " + "\n  ".join(errs))
        return 2
    n_test = sum(r["cls"] == "TEST" for r in rows)
    print(f"rows={len(rows)} tests={n_test} {verdict(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
