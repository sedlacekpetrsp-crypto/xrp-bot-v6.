#!/usr/bin/env python3
"""Sestaví NÁVRH textu verdiktu stropu 2027-01-01 23:59 UTC z podkladu (autopilot běh #322).

Účel: první běh po termínu nemá verdikt psát ručně pod tlakem. Skript jen čte:
  * výstup `check_deadline_basis.py` (JSON; musí být MATCH, jinak exit 2 — verdikt se nesestaví);
  * tabulku oddílu B podkladu (počet výkonnostních vyhodnocení a kolik z nich PROŠLO kritériem A);
  * volitelně `summary.json` forward 4h prototypu (PR #131) — jen popisná řádka, nepočítá se do kritéria A.
Nic nestahuje, nic nezapisuje mimo stdout, nemění plánované úlohy ani Render.

Bez `--final` (nebo před termínem) je výstup označen jako NÁVRH. `--final` po termínu jen odstraní značku
NÁVRH; vyžaduje check JSON s `checked_at` po termínu a shodné sha256 podkladu i registru
(fail-closed dle Dot DOT-20261230-0430-DEADLINE-RENDER-R1). Rozhodnutí o útlumu (U0/U1/U2) dělá vždy vlastník.

Použití:
  python3 tools/autopilot/check_deadline_basis.py > /tmp/chk.json
  python3 tools/autopilot/render_deadline_verdict.py --check-json /tmp/chk.json \
      [--forward-summary summary.json] [--now 2027-01-02T08:00:00Z] [--final]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys

DEADLINE = dt.datetime(2027, 1, 1, 23, 59, tzinfo=dt.timezone.utc)
# Fail-closed (Dot DOT-20261230-0430-DEADLINE-RENDER-R1 MAJOR 1): jako PROŠLO se počítá JEN explicitní
# strukturovaný status s identitou zmrazeného výsledku, náklady ×1/×2/×3 a všemi branami. Holé GO, „GO archivace“,
# „GO data-only“, „PASS G0“, HOLD, UNKNOWN apod. kritérium A NESPLŇUJÍ.
FULL_PASS_RE = re.compile(r"^\s*FULL_OOS_PASS\s+frozen=([0-9a-f]{7,40})\s+costs=x1,x2,x3\s+gates=ALL\s*$")
HASH_RE = re.compile(r"`([0-9a-f]{7,40})`")


def parse_section_b(basis_text: str):
    """Vrátí řádky tabulky oddílu B jako (hypotéza, verdikt, buňka commitu)."""
    sec = basis_text.split("## B.")[1].split("## C.")[0]
    rows = []
    for line in sec.splitlines():
        if not line.startswith("|") or line.startswith("|---") or line.startswith("| Hypotéza"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        rows.append((cells[0], cells[-1], cells[1]))
    return rows


def passed(verdict_cell: str, commit_cell: str | None = None) -> bool:
    m = FULL_PASS_RE.match(verdict_cell)
    if not m:
        return False
    if commit_cell is None:
        return True
    # identita zmrazeného výsledku musí odpovídat commitu citovanému v řádku
    return any(h.startswith(m.group(1)) or m.group(1).startswith(h) for h in HASH_RE.findall(commit_cell))


def forward_line(summary: dict) -> str:
    x1, x2 = summary.get("x1", {}), summary.get("x2", {})
    miss = x1.get("missing_legs", 0)
    return (f"Forward 4h prototyp XS_SEASONALITY (PR #131, sběr dat, NEPOČÍTÁ se do kritéria A): "
            f"{summary.get('days')} dní / {summary.get('blocks')} bloků do {summary.get('last_day')}, "
            f"hrubě {x1.get('gross_bp_per_block', float('nan')):+.2f} bp/blok vs náklad "
            f"{x1.get('cost_bp_per_block', float('nan')):.1f} bp; čistý ×1 {100 * x1.get('net_return', float('nan')):+.2f} %, "
            f"×2 {100 * x2.get('net_return', float('nan')):+.2f} %"
            + (f"; chybějící nohy {miss} (čistý P/L nepřesný)" if miss else ""))


def render(check: dict, basis_text: str, now: dt.datetime, final: bool, summary: dict | None) -> str:
    rows = parse_section_b(basis_text)
    n_eval = len(rows)
    n_pass = sum(passed(v, c) for _, v, c in rows)
    n = check["n_final_recount"]
    is_final = final and now > DEADLINE and not n_pass
    head = "VERDIKT" if is_final else "NÁVRH VERDIKTU (před termínem / bez --final — není verdikt)"
    # Dot DOT-20261230-0500-DEADLINE-RENDER-R2 MAJOR 1: label FULL_OOS_PASS není důkaz. Skript PROŠLO nikdy
    # nevydá; kandidát na PASS = NEEDS_REVIEW (oddělená exact-SHA oponentura frozen protokolu, výsledků,
    # holdoutu a nákladů + ruční kontrola), finální verdikt jen ručně po ní.
    res = "NEEDS_REVIEW" if n_pass else "NEPROŠLO"
    out = [f"# {head}: časový strop 2027-01-01 23:59 UTC — {res}", "",
           f"Sestaveno {now:%Y-%m-%d %H:%M} UTC skriptem `tools/autopilot/render_deadline_verdict.py` z podkladu "
           f"`{check['basis']}` (kontrola `check_deadline_basis.py`: {check['verdict']}, commitů {check['commits_checked']}).", "",
           "## Kritérium A (zmrazeno vlastníkem 2026-12-04)",
           "Aspoň jedna strategie projde předem zmrazeným chronologickým OOS testem s čistou hranou ≥ 3× náklad (vč. ×2/×3).", "",
           # Dot DOT-20261230-0600-DEADLINE-RENDER-R3 MINOR: label není důkaz ⇒ „kandidáti k ověření“, ne „prošlo“.
           f"## Výsledek: {n_pass}/{n_eval} výkonnostních vyhodnocení od 2026-12-04 jsou kandidáti k ověření "
           f"(label FULL_OOS_PASS, není PROŠLO); N pro DSR = {n}", ""]
    out += [f"- {h}: {v}" for h, v, _ in rows]
    out += ["", "## Mimo kritérium A (rozlišení metrik, oddíl F podkladu)"]
    out.append("- " + (forward_line(summary) if summary else "Forward 4h prototyp: summary.json nepředán."))
    out.append("- Forward SPOT-LED V2/V3/V4 na Renderu: forward, ne historický OOS; V4 verdikt F28 nejdřív ≈ 2027-02-07 06:00Z.")
    out.append("- Funkční PAPER prototyp ≠ prokázaná ziskovost.")
    out.append("- Oddělené milníky: strop 2027-01-01 23:59Z (UTC) ≠ páteční funkční PAPER milník vlastníka (SEČ); "
               "MAGMA pozorovací pilot ≠ obchodní bot. Žádný automatický útlum.")
    out += ["", "## Návrh pro vlastníka (rozhoduje vlastník; autopilot nic nemění)"]
    if n_pass:
        out.append(f"{n_pass} řádek/řádky s labelem FULL_OOS_PASS ⇒ NEEDS_REVIEW: povinná oddělená exact-SHA oponentura "
                   "frozen protokolu, výsledků, holdoutu a nákladů ×1/×2/×3; do jejího doložení ani PROŠLO, ani NEPROŠLO, "
                   "žádný útlum. Skript finální verdikt nevydá.")
        q = (f"Strop 2027-01-01: NEEDS_REVIEW ({n_pass}/{n_eval} kandidát na PASS, N {n}) — verdikt až po nezávislé "
             f"exact-SHA oponentuře; žádný útlum ani deploy.")
    else:
        out.append("Varianty útlumu viz oddíl H podkladu (U0 beze změny / U1 levný monitoring / U2 minimum).")
        q = (f"Strop 2027-01-01: NEPROŠLO (0/{n_eval} výkonnostních vyhodnocení od 12-04, N {n}). Navrhuji útlum U1 "
             f"(≈ 30 → 5 běhů/den, bez denního lovu, forward PAPER beze změny). Vyber: U0 pokračovat / U1 levný monitoring / U2 minimum.")
    if is_final:
        out += ["", "Text notifikace:", "", "> " + q, ""]
    else:
        out += ["", "Text notifikace (NÁVRH — NEODESÍLAT; finální text jen z běhu --final po termínu):", "",
                "> [NÁVRH — NEODESÍLAT] " + q, ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-json", required=True)
    ap.add_argument("--basis", default=None, help="výchozí: cesta z check JSON")
    ap.add_argument("--registry", default=None, help="výchozí: cesta z check JSON")
    ap.add_argument("--forward-summary", default=None)
    ap.add_argument("--now", default=None, help="ISO UTC; výchozí aktuální čas")
    ap.add_argument("--final", action="store_true")
    a = ap.parse_args(argv)
    check = json.load(open(a.check_json, encoding="utf-8"))
    if check.get("verdict") != "MATCH" or check.get("problems"):
        print("check_deadline_basis není MATCH — verdikt nesestavuji", file=sys.stderr)
        return 2
    basis_bytes = open(a.basis or check["basis"], "rb").read()
    if check.get("basis_sha256") != hashlib.sha256(basis_bytes).hexdigest():
        print("podklad se liší od podkladu zkontrolovaného (sha256) nebo chybí hash — zastaralý MATCH, "
              "verdikt nesestavuji", file=sys.stderr)
        return 2
    reg = a.registry or check.get("registry")
    if not reg or check.get("registry_sha256") != hashlib.sha256(open(reg, "rb").read()).hexdigest():
        print("registr se liší od zkontrolovaného (sha256) — verdikt nesestavuji", file=sys.stderr)
        return 2
    basis_text = basis_bytes.decode("utf-8")
    if not parse_section_b(basis_text):
        print("oddíl B je prázdný — verdikt nesestavuji", file=sys.stderr)
        return 2
    now = (dt.datetime.fromisoformat(a.now.replace("Z", "+00:00")) if a.now
           else dt.datetime.now(dt.timezone.utc))
    if a.final:
        chk_at = check.get("checked_at")
        if not chk_at or dt.datetime.fromisoformat(chk_at.replace("Z", "+00:00")) <= DEADLINE:
            print("--final vyžaduje kontrolu podkladu provedenou po termínu (checked_at > cut)", file=sys.stderr)
            return 2
        if check.get("cutoff") != "2027-01-01T23:59:00Z":
            print("--final vyžaduje check s cutoff 2027-01-01T23:59:00Z", file=sys.stderr)
            return 2
    summary = json.load(open(a.forward_summary, encoding="utf-8")) if a.forward_summary else None
    print(render(check, basis_text, now, a.final, summary))
    if a.final and any(passed(v, c) for _, v, c in parse_section_b(basis_text)):
        print("NEEDS_REVIEW — kandidát na PASS, finální verdikt jen po ruční nezávislé oponentuře", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
