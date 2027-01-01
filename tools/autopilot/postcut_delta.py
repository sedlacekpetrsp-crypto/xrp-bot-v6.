#!/usr/bin/env python3
"""Krok 3 kontrolního seznamu J (podklad verdiktu stropu) — delta proti předcutovému ledgeru.

Bez cen, bez verdiktu. Vstup: ledger `reports/deadline-precut-ledger-20261231.json` + aktuální stav
(commity oddílu B z check JSON nástroje `check_deadline_basis.py`, head PR oddílu B z GitHubu).
Výstup: seznam položek, u nichž je NUTNÉ ručně ověřit čas pushe (nejsou v ledgeru, nebo se změnil
head PR), a stav OK/NEEDS_PUSH_CHECK/NEEDS_REVIEW. Fail-closed: chybějící/malformovaný vstup =
NEEDS_REVIEW, nikdy OK.

Použití (po cutu):
  python3 tools/autopilot/postcut_delta.py --ledger reports/deadline-precut-ledger-20261231.json \
      --fetch-prs            # head PR přes `gh api`
  python3 ... --current-prs prs.json             # nebo offline (testy): [{"pr":92,"head_sha":"…"}]
Cut je pevný 2027-01-01T23:59Z (ledger se musí shodovat); PR = ledger ∪ aktuální oddíl B; plné 40znakové heady.
Exit: 0 = OK (žádná delta), 1 = NEEDS_PUSH_CHECK (ruční ověření času pushe), 2 = NEEDS_REVIEW.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone

REPO = "sedlacekpetrsp-crypto/xrp-bot-v6."
HASH_RE = re.compile(r"`([0-9a-f]{7,40})`")  # = check_deadline_basis.py
PR_RE = re.compile(r"PR\s*#(\d+)")
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
# Dot POSTCUT-DELTA-R1 MAJOR 2: cut je pevný, ne z ledgeru (ledger se musí shodovat).
CUTOFF_PIN = datetime(2027, 1, 1, 23, 59, tzinfo=timezone.utc)


def parse_ts(s):
    if not isinstance(s, str):
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _is_sha(x) -> bool:
    return isinstance(x, str) and bool(SHA_RE.match(x))


def _is_full(x) -> bool:
    return isinstance(x, str) and bool(FULL_SHA_RE.match(x))


def _match(known: set[str], h: str) -> bool:
    """Přesná shoda plného SHA, nebo prefix ≥ 7 znaků proti plným SHA ledgeru (jednoznačně)."""
    if h in known:
        return True
    hits = [k for k in known if len(h) >= 7 and k.startswith(h)]
    return len(hits) == 1


def _section_b(basis: str):
    if not isinstance(basis, str) or "## B." not in basis or "## C." not in basis:
        return None
    return basis.split("## B.")[1].split("## C.")[0]


def section_b_commits(basis: str):
    """Hashe citované v oddílu B podkladu (None, když oddíl chybí ⇒ NEEDS_REVIEW)."""
    sec = _section_b(basis)
    return None if sec is None else sorted(set(HASH_RE.findall(sec)))


def section_b_prs(basis: str):
    """Čísla PR citovaná v AKTUÁLNÍM oddílu B (Dot R1 MAJOR 1), None když oddíl chybí."""
    sec = _section_b(basis)
    return None if sec is None else sorted({int(n) for n in PR_RE.findall(sec)})


def required_prs(ledger, section_prs) -> list[int]:
    """Sjednocení PR z ledgeru a z aktuálního oddílu B (pro --fetch-prs)."""
    nums: set[int] = set()
    if isinstance(ledger, dict) and isinstance(ledger.get("section_b_prs"), list):
        nums |= {p["pr"] for p in ledger["section_b_prs"]
                 if isinstance(p, dict) and isinstance(p.get("pr"), int) and not isinstance(p.get("pr"), bool)}
    if isinstance(section_prs, list):
        nums |= {n for n in section_prs if isinstance(n, int)}
    return sorted(nums)


def compute(ledger, check_commits, section_prs, current_prs, now: datetime) -> dict:
    problems: list[str] = []
    push_check: list[dict] = []

    if not isinstance(ledger, dict):
        problems.append(f"ledger: není objekt ({type(ledger).__name__})")
        ledger = {}

    cutoff = parse_ts(ledger.get("cutoff"))
    if cutoff is None:
        problems.append("ledger: chybí/malformovaný cutoff")
    elif cutoff != CUTOFF_PIN:
        problems.append(f"ledger: cutoff {cutoff.isoformat()} != pevný {CUTOFF_PIN.isoformat()}")
    cut = CUTOFF_PIN  # vždy pevný cut, nikdy z ledgeru
    if now <= cut:
        problems.append(f"kontrola před cutem ({now.isoformat()} <= {cut.isoformat()})")

    lc = ledger.get("section_b_commits")
    lp = ledger.get("section_b_prs")
    if not isinstance(lc, list) or not lc or not isinstance(lp, list) or not lp:
        problems.append("ledger: prázdný/chybí section_b_commits nebo section_b_prs")
        lc = lc if isinstance(lc, list) else []
        lp = lp if isinstance(lp, list) else []

    known: set[str] = set()
    for c in lc:
        sha = c.get("sha") if isinstance(c, dict) else None
        seen = parse_ts(c.get("exists_on_github_at")) if isinstance(c, dict) else None
        if not _is_full(sha) or seen is None:
            problems.append(f"ledger: malformovaný commit {c!r}")
            continue
        if seen > cut:
            problems.append(f"ledger: commit {sha[:8]} doložen až po cutu")
            continue
        if sha in known:
            problems.append(f"ledger: duplicitní commit {sha[:8]}")
            continue
        known.add(sha)

    # commity oddílu B z aktuální kontroly
    if not isinstance(check_commits, list) or not check_commits:
        problems.append("check: prázdný/chybí seznam commitů oddílu B")
        check_commits = []
    seen_c: set[str] = set()
    for h in check_commits:
        if not _is_sha(h):
            problems.append(f"check: malformovaný commit {h!r}")
            continue
        if h in seen_c:
            continue
        seen_c.add(h)
        if not _match(known, h):
            push_check.append({"kind": "commit", "id": h, "reason": "není v předcutovém ledgeru"})

    # head PR z ledgeru: plný head, observed_at validní a ≤ cut (Dot R1 MAJOR 2), bez duplicit
    ledger_heads: dict[int, str] = {}
    for p in lp:
        pr = p.get("pr") if isinstance(p, dict) else None
        if not isinstance(pr, int) or isinstance(pr, bool) or not _is_full(p.get("head_sha")):
            problems.append(f"ledger: malformovaný PR {p!r}")
            continue
        obs = parse_ts(p.get("observed_at"))
        if obs is None:
            problems.append(f"ledger: PR #{pr} chybí/malformovaný observed_at")
            continue
        if obs > cut:
            problems.append(f"ledger: PR #{pr} pozorován až po cutu")
            continue
        if pr in ledger_heads:
            problems.append(f"ledger: duplicitní PR #{pr}")
            continue
        ledger_heads[pr] = p["head_sha"]

    # PR z aktuálního oddílu B (Dot R1 MAJOR 1)
    if not isinstance(section_prs, list):
        problems.append("oddíl B: seznam PR nezjištěn")
        section_prs = []
    required = set(ledger_heads) | {n for n in section_prs if isinstance(n, int)}

    # aktuální head PR: plný head, bez duplicit (Dot R1 MAJOR 3)
    if not isinstance(current_prs, list):
        problems.append("current PR: chybí")
        current_prs = []
    cur: dict[int, str | None] = {}
    dup: set[int] = set()
    for p in current_prs:
        pr = p.get("pr") if isinstance(p, dict) else None
        if not isinstance(pr, int) or isinstance(pr, bool):
            problems.append(f"current PR: malformovaný {p!r}")
            continue
        if pr in cur:
            dup.add(pr)
            continue
        h = p.get("head_sha")
        cur[pr] = h if _is_full(h) else None
    for n in sorted(dup):
        problems.append(f"current PR: duplicitní PR #{n}")
    for n in sorted(required):
        if n not in cur:
            problems.append(f"PR #{n}: aktuální head nezjištěn")
        elif cur[n] is None:
            problems.append(f"PR #{n}: malformovaný/zkrácený aktuální head")
        elif n not in ledger_heads:
            push_check.append({"kind": "pr_new", "id": f"#{n}", "to": cur[n],
                               "reason": "PR v aktuálním oddílu B, není v ledgeru"})
        elif cur[n] != ledger_heads[n]:
            push_check.append({"kind": "pr_head", "id": f"#{n}", "from": ledger_heads[n], "to": cur[n],
                               "reason": "head PR se změnil po ledgeru"})
    for n in sorted(set(cur) - required):
        push_check.append({"kind": "pr_new", "id": f"#{n}", "to": cur[n], "reason": "PR není v ledgeru ani v oddílu B"})

    status = "NEEDS_REVIEW" if problems else ("NEEDS_PUSH_CHECK" if push_check else "OK")
    return {
        "status": status,
        "checked_at": now.isoformat().replace("+00:00", "Z"),
        "cutoff": CUTOFF_PIN.isoformat().replace("+00:00", "Z"),
        "ledger_commits": len(known),
        "ledger_prs": len(ledger_heads),
        "section_b_prs": sorted(required),
        "push_check": push_check,
        "problems": problems,
        "note": "jen delta kroku 3 oddílu J; bez cen, OK není verdikt; čas pushe ověřit ručně (gh api …/activity)",
    }


def fetch_prs(numbers):
    out = []
    for n in numbers:
        try:
            r = subprocess.run(["gh", "api", f"repos/{REPO}/pulls/{n}", "--jq", ".head.sha"],
                               capture_output=True, text=True, timeout=60)
            out.append({"pr": n, "head_sha": r.stdout.strip() if r.returncode == 0 else None})
        except Exception:  # noqa: BLE001 — fail-closed
            out.append({"pr": n, "head_sha": None})
    return out


def _review(msg: str) -> int:
    print(json.dumps({"status": "NEEDS_REVIEW", "problems": [msg]}, ensure_ascii=False))
    return 2


def main(argv=None, fetcher=fetch_prs) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ledger", default="reports/deadline-precut-ledger-20261231.json")
    ap.add_argument("--basis", default="reports/deadline-verdict-basis-20261228.md",
                    help="podklad verdiktu; commity a PR se berou z AKTUÁLNÍHO oddílu B")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--current-prs", help="JSON [{pr, head_sha}] (offline/testy)")
    g.add_argument("--fetch-prs", action="store_true",
                   help="načíst head PR (ledger ∪ aktuální oddíl B) přes gh api")
    ap.add_argument("--now", default=None, help="ISO UTC (fake-clock jen pro testy)")
    a = ap.parse_args(argv)

    try:
        with open(a.ledger, encoding="utf-8") as f:
            ledger = json.load(f)
        with open(a.basis, encoding="utf-8") as f:
            basis = f.read()
    except (OSError, ValueError) as e:
        return _review(f"vstup: {e}")
    now = parse_ts(a.now) if a.now else datetime.now(timezone.utc)
    if now is None:
        return _review("--now malformovaný")
    commits = section_b_commits(basis)
    sprs = section_b_prs(basis)
    if a.fetch_prs:
        try:
            prs = fetcher(required_prs(ledger, sprs))
        except Exception as e:  # noqa: BLE001 — fail-closed
            return _review(f"fetch PR: {e}")
    else:
        try:
            with open(a.current_prs, encoding="utf-8") as f:
                prs = json.load(f)
        except (OSError, ValueError):
            prs = None
    try:
        res = compute(ledger, commits, sprs, prs, now)
    except Exception as e:  # noqa: BLE001 — fail-closed, nikdy traceback místo exit 2
        return _review(f"výjimka: {e!r}")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return {"OK": 0, "NEEDS_PUSH_CHECK": 1}.get(res["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
