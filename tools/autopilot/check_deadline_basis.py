#!/usr/bin/env python3
"""Nezávislá kontrola podkladu verdiktu stropu 2027-01-01 (autopilot běh #313).

Ověřuje strojově, ne z paměti autora podkladu:
  1. každý commit citovaný v podkladu existuje v repozitáři (git cat-file);
  2. řetěz počtu pokusů N v STRATEGY_REGISTRY.md od kotvy (N 466 u #112) sčítá přírůstky
     „N +k“ chronologicky a výsledek se shoduje s deklarovanými stavy „→ M“ / „⇒ M“ / „(M)“;
  3. každý řádek registru od 2026-12-04 do cut s přírůstkem N > 0 má v oddílu B řádek se SHODNÝM
     reconciliation ID (ne podřetězec) a naopak (výjimky B_EXCEPTIONS); řádky registru po cut se nepočítají
     do N ani do pokrytí; commit citovaného výsledku musí mít čas ≤ cut (Dot R2 MAJOR 2).

Jen čte soubory a git; nic nestahuje, nic nezapisuje. Výstup JSON na stdout, exit 1 při rozporu.
Použití: python3 tools/autopilot/check_deadline_basis.py [--registry ...] [--basis ...]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys

DATE_RE = re.compile(r"^\| (\d{4}-\d{2}-\d{2}) \|")
INC_RE = re.compile(r"N \+(\d+)")
DECL_RE = re.compile(r"N \+\d+\s*(?:⇒|→)\s*(\d{3})|N \+\d+ \((?:\d{3} → )?(\d{3})\)")
ANCHOR_RE = re.compile(r"\(N (\d{3})\)")
HASH_RE = re.compile(r"`([0-9a-f]{7,40})`")
START = "2026-12-04"
CUTOFF = "2027-01-01T23:59:00Z"
# Přesné párování registr ↔ oddíl B (Dot DOT-20261230-0500-DEADLINE-RENDER-R2 MAJOR 2): ID = první token tvaru
# AAA_BBB…; jména bez takového tokenu mají explicitní alias. Žádné podřetězcové pokrytí.
ID_RE = re.compile(r"[A-Z0-9]+(?:_[A-Z0-9]+)+")
ALIASES = {"ELITE V56": "ELITE_V56_FREQUENCY_LAB", "G1 ": "G1_TOP_RISK_RADAR_V1"}
# Dokumentované výjimky: řádek B bez výkonnostního řádku registru s N > 0 (G1 = jediný schválený test, N +0).
B_EXCEPTIONS = {"G1_TOP_RISK_RADAR_V1"}


def rec_id(name: str) -> str | None:
    s = re.sub(r"[*`]", "", name).strip()
    m = ID_RE.search(s)
    if m:
        return m.group(0)
    for pre, rid in ALIASES.items():
        if s.startswith(pre):
            return rid
    return None


def commit_time(h: str):
    r = subprocess.run(["git", "show", "-s", "--format=%cI", h], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return dt.datetime.fromisoformat(r.stdout.strip().splitlines()[-1])


def git_type(h: str) -> str:
    r = subprocess.run(["git", "cat-file", "-t", h], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else "MISSING"


def strip_pending(text: str) -> str:
    # „N +0 (pokus N +1 až výkonem)“ = budoucí přírůstek, ne skutečný
    return re.sub(r"\(pokus N \+\d+ až výkonem\)", "", text)


def registry_rows(path: str):
    rows = []
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            m = DATE_RE.match(line)
            if not m:
                continue
            txt = strip_pending(line)
            incs = [int(x) for x in INC_RE.findall(txt)]
            decl = [int(a or b) for a, b in DECL_RE.findall(txt)]
            anchor = [int(x) for x in ANCHOR_RE.findall(txt)]
            name = line.split("|")[2].strip()
            rows.append({"line": i, "date": m.group(1), "name": name[:90],
                         "inc": max(incs) if incs else 0, "declared": decl, "anchor": anchor})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default="automation/STRATEGY_REGISTRY.md")
    ap.add_argument("--basis", default="reports/deadline-verdict-basis-20261228.md")
    ap.add_argument("--anchor-line-pattern", default="XRP_VOLATILITY_HARVEST_V1")
    ap.add_argument("--cutoff", default=CUTOFF, help="ISO UTC horní hranice času výsledku (strop)")
    ap.add_argument("--now", default=None, help="ISO UTC čas kontroly (fake-clock pro testy); výchozí aktuální")
    a = ap.parse_args(argv)

    basis_bytes = open(a.basis, "rb").read()
    basis = basis_bytes.decode("utf-8")
    problems = []
    cutoff = dt.datetime.fromisoformat(a.cutoff.replace("Z", "+00:00"))
    cut_date = cutoff.strftime("%Y-%m-%d")

    # 1. commity
    hashes = sorted(set(HASH_RE.findall(basis)))
    hash_status = {h: git_type(h) for h in hashes}
    for h, t in hash_status.items():
        if t != "commit":
            problems.append(f"commit {h}: {t}")

    # 2. řetěz N (chronologicky dle data, při shodě dle řádku)
    rows = registry_rows(a.registry)
    anchor_row = next(r for r in rows if a.anchor_line_pattern in r["name"] and r["anchor"])
    n = anchor_row["anchor"][0]
    chain = [{"line": anchor_row["line"], "date": anchor_row["date"], "inc": anchor_row["inc"], "N": n,
              "name": anchor_row["name"]}]
    after_cut = [r for r in rows if r["date"] > cut_date and r["inc"] > 0]
    later = sorted((r for r in rows if (r["date"], r["line"]) > (anchor_row["date"], anchor_row["line"])
                    and r["date"] <= cut_date),
                   key=lambda r: (r["date"], r["line"]))
    for r in later:
        n += r["inc"]
        if r["inc"]:
            chain.append({"line": r["line"], "date": r["date"], "inc": r["inc"], "N": n, "name": r["name"]})
        # deklarace jen u řádků, které deklarují stav po vlastním přírůstku
        for d in r["declared"]:
            if d != n and not (r["inc"] == 0 and d < n):
                problems.append(f"ř. {r['line']} deklaruje N {d}, přepočet {n}")
    final_n = n
    m = re.search(r"N \(počet pokusů pro DSR\) \d+ → \*\*(\d+)\*\*", basis)
    basis_n = int(m.group(1)) if m else None
    if basis_n != final_n:
        problems.append(f"podklad uvádí N {basis_n}, přepočet registru {final_n}")

    # 3. pokrytí oddílu B
    sec_b = basis.split("## B.")[1].split("## C.")[0]
    sec_c = basis.split("## C.")[1].split("## D.")[0]
    perf_rows = [r for r in rows if START <= r["date"] <= cut_date and r["inc"] > 0]
    b_rows = [ln for ln in sec_b.splitlines() if ln.startswith("|") and not ln.startswith("|---")
              and not ln.startswith("| Hypotéza")]
    if not b_rows:
        problems.append("oddíl B je prázdný")
    names = [ln.strip().strip("|").split("|")[0].strip() for ln in b_rows]
    for nm in sorted({x for x in names if names.count(x) > 1}):
        problems.append(f"oddíl B: duplicitní řádek {nm[:60]}")
    b_ids = {}
    for ln, nm in zip(b_rows, names):
        rid = rec_id(nm)
        if rid is None:
            problems.append(f"oddíl B: řádek bez reconciliation ID: {nm[:60]}")
            continue
        if rid in b_ids and b_ids[rid] != nm:
            problems.append(f"oddíl B: ID {rid} u více řádků")
        b_ids[rid] = nm
        # MAJOR 2: výsledek musí být dostupný do cut — čas commitu každého citovaného výsledku ≤ cutoff
        for h in HASH_RE.findall(ln):
            ct = commit_time(h)
            if ct is not None and ct > cutoff:
                problems.append(f"oddíl B {rid}: commit {h} {ct.isoformat()} je po cut {a.cutoff}")
    perf_ids = {}
    uncovered = []
    for r in perf_rows:
        rid = rec_id(r["name"])
        if rid is None:
            problems.append(f"ř. {r['line']} registru (N +{r['inc']}) bez reconciliation ID: {r['name'][:60]}")
            continue
        perf_ids.setdefault(rid, []).append(r["line"])
        if rid not in b_ids:
            uncovered.append({"line": r["line"], "date": r["date"], "inc": r["inc"], "name": r["name"], "id": rid,
                              "in_section_C": rid in sec_c})
    # fail-closed (Dot R1 MAJOR 2 + R2 MAJOR 2): nepokrytý výkonnostní řádek = rozpor
    for u in uncovered:
        problems.append(f"ř. {u['line']} registru (N +{u['inc']}) chybí v oddílu B: {u['id']}")
    after_ids = {rec_id(r["name"]) for r in after_cut}
    for rid in b_ids:
        if rid in after_ids and rid not in perf_ids:
            problems.append(f"oddíl B {rid}: výsledek je v registru až po cut {cut_date}")
        elif rid not in perf_ids and rid not in B_EXCEPTIONS:
            problems.append(f"oddíl B {rid}: neznámý kandidát (bez řádku registru s N > 0 do cut)")
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() or None
    now = (dt.datetime.fromisoformat(a.now.replace("Z", "+00:00")) if a.now
           else dt.datetime.now(dt.timezone.utc))
    out = {
        "basis": a.basis, "registry": a.registry,
        "basis_sha256": hashlib.sha256(basis_bytes).hexdigest(),
        "registry_sha256": hashlib.sha256(open(a.registry, "rb").read()).hexdigest(),
        "cutoff": a.cutoff, "after_cutoff_rows": [{"line": r["line"], "date": r["date"], "name": r["name"][:90]}
                                                   for r in after_cut],
        "git_head": head, "checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "section_b_rows": len(b_rows),
        "commits_checked": len(hashes), "commits_missing": [h for h, t in hash_status.items() if t != "commit"],
        "n_anchor": chain[0], "n_increments_after_anchor": chain[1:], "n_final_recount": final_n,
        "n_in_basis": basis_n,
        "rows_with_n_increment_since_2026-12-04": len(perf_rows),
        "not_in_section_B": uncovered,
        "problems": problems,
        "verdict": "MATCH" if not problems else "MISMATCH",
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
