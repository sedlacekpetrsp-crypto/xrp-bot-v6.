#!/usr/bin/env python3
"""Sestaví text verdiktu stropu 2027-01-01 z FROZEN listu (CAP_REVIEW_SHEET.md).

Příprava kroku 1–2 §3 listu: první běh po termínu (2027-01-02) jen spustí
  python3 tools/autopilot/render_cap_verdict.py reports/cap-review-20261217/CAP_REVIEW_SHEET.md --as-of 2027-01-02
a výstup vloží do STATE/REPORTS; sekce NOTIFIKACE je text pro vlastníka.
Před termínem (--as-of <= 2027-01-01) je výstup označen NÁHLED a verdikt je jen průběžný.
Kritérium se nepřepočítává jinak než checkerem (verdict() z check_cap_review) — žádné nové pravidlo.
Nic nespouští, nic nemění. rc: 0 = OK, 2 = vadný list.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_cap_review import git_commit_exists, parse, validate, verdict  # noqa: E402

DEADLINE = "2027-01-01"


def render(rows, as_of: str) -> str:
    final = as_of > DEADLINE
    v = verdict(rows)
    tests = [r for r in rows if r["cls"] == "TEST"]
    by_cls = Counter(r["cls"] for r in rows)
    by_ver = Counter(r["verdict"] for r in tests)
    passed = [r for r in tests if r["verdict"] == "PASS_3X"]
    head = "VERDIKT" if final else "NÁHLED (průběžně, ne verdikt)"
    out = [f"# {head} stropu {DEADLINE} — stav k {as_of}", ""]
    out.append(f"**{'Verdikt' if final else 'Průběžně'}: {v}** — řádků {len(rows)} "
               f"({', '.join(f'{k} {by_cls[k]}' for k in sorted(by_cls))}); "
               f"TEST {len(tests)}: " + (", ".join(f"{k} {by_ver[k]}" for k in sorted(by_ver)) or "žádný"))
    out += ["", "## Výkonnostní testy (jen třída TEST se počítá)", "",
            "| ID | Datum | Položka | Verdikt | Commity |", "|---|---|---|---|---|"]
    out += [f"| {r['id']} | {r['date']} | {r['item']} | {r['verdict']} | {' '.join(r['commits'])} |" for r in tests]
    out += ["", "## Další krok (§3 listu, beze změny)", ""]
    if v == "CAP_PASS":
        ids = ", ".join(r["id"] for r in passed)
        out.append(f"- Prošlo: {ids}. Požádat vlastníka o 2 čísla pro LIVE (max. kapitál, ztráta pro vypnutí). "
                   "Nic nenasazovat bez SCHVÁLENO.")
        note = (f"Strop {DEADLINE}: CAP_PASS — {ids} prošel zmrazeným OOS testem s hranou ≥ 3× náklad. "
                "Potřebuji 2 čísla pro LIVE: maximální kapitál a ztrátu, při které se bot vypne. Nic není nasazeno.")
    else:
        out.append("- Navrhnout útlum dle §4 listu (1 běh/den, read-only provoz, bez nového lovu); "
                   "NIC neprovádět bez výslovného potvrzení vlastníka.")
        note = (f"Strop {DEADLINE}: CAP_FAIL — žádná strategie neprošla zmrazeným OOS testem s hranou ≥ 3× náklad "
                f"({len(tests)} výkonnostních testů, 0 PASS_3X). Navrhuji útlum na levný PAPER monitoring "
                "(1 běh/den, bez nového lovu); provedu jen po tvém výslovném ano. PAPER boti beze změny.")
    out += ["", "## NOTIFIKACE (text pro vlastníka)" + ("" if final else " — před termínem NEODESÍLAT"), "", note, ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("--as-of", required=True, help="YYYY-MM-DD (UTC)")
    ap.add_argument("--no-git", action="store_true")
    a = ap.parse_args(argv)
    try:
        rows = parse(Path(a.sheet).read_text(encoding="utf-8"))
    except ValueError as e:
        print(f"INVALID_SHEET: {e}")
        return 2
    errs = validate(rows, None if a.no_git else git_commit_exists)
    if errs:
        print("INVALID_SHEET:\n  " + "\n  ".join(errs))
        return 2
    print(render(rows, a.as_of))
    return 0


if __name__ == "__main__":
    sys.exit(main())
