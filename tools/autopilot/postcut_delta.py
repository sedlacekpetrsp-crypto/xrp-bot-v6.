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
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")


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


def _match(known: set[str], h: str) -> bool:
    """Přesná shoda plného SHA, nebo prefix ≥ 7 znaků proti plným SHA ledgeru (jednoznačně)."""
    if h in known:
        return True
    hits = [k for k in known if len(h) >= 7 and k.startswith(h)]
    return len(hits) == 1


def section_b_commits(basis: str):
    """Hashe citované v oddílu B podkladu (None, když oddíl chybí ⇒ NEEDS_REVIEW)."""
    if "## B." not in basis or "## C." not in basis:
        return None
    sec_b = basis.split("## B.")[1].split("## C.")[0]
    return sorted(set(HASH_RE.findall(sec_b)))


def compute(ledger: dict, check_commits, current_prs, now: datetime) -> dict:
    problems: list[str] = []
    push_check: list[dict] = []

    cutoff = parse_ts(ledger.get("cutoff"))
    if cutoff is None:
        problems.append("ledger: chybí/malformovaný cutoff")
    elif now <= cutoff:
        problems.append(f"kontrola před cutem ({now.isoformat()} <= {cutoff.isoformat()})")

    lc = ledger.get("section_b_commits")
    lp = ledger.get("section_b_prs")
    if not isinstance(lc, list) or not lc or not isinstance(lp, list) or not lp:
        problems.append("ledger: prázdný/chybí section_b_commits nebo section_b_prs")
        lc, lp = lc or [], lp or []

    known: set[str] = set()
    for c in lc:
        sha = c.get("sha") if isinstance(c, dict) else None
        seen = parse_ts(c.get("exists_on_github_at")) if isinstance(c, dict) else None
        if not _is_sha(sha) or len(sha) != 40 or seen is None:
            problems.append(f"ledger: malformovaný commit {c!r}")
            continue
        if cutoff is not None and seen > cutoff:
            problems.append(f"ledger: commit {sha[:8]} doložen až po cutu")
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

    # head PR
    ledger_heads: dict[int, str] = {}
    for p in lp:
        if not isinstance(p, dict) or not isinstance(p.get("pr"), int) or not _is_sha(p.get("head_sha")):
            problems.append(f"ledger: malformovaný PR {p!r}")
            continue
        if p["pr"] in ledger_heads:
            problems.append(f"ledger: duplicitní PR #{p['pr']}")
            continue
        ledger_heads[p["pr"]] = p["head_sha"]

    if not isinstance(current_prs, list):
        problems.append("current PR: chybí")
        current_prs = []
    cur: dict[int, str | None] = {}
    for p in current_prs:
        if not isinstance(p, dict) or not isinstance(p.get("pr"), int):
            problems.append(f"current PR: malformovaný {p!r}")
            continue
        h = p.get("head_sha")
        cur[p["pr"]] = h if _is_sha(h) else None
    for n, h in sorted(ledger_heads.items()):
        if n not in cur:
            problems.append(f"PR #{n}: aktuální head nezjištěn")
        elif cur[n] is None:
            problems.append(f"PR #{n}: malformovaný aktuální head")
        elif cur[n] != h:
            push_check.append({"kind": "pr_head", "id": f"#{n}", "from": h, "to": cur[n],
                               "reason": "head PR se změnil po ledgeru"})
    for n in sorted(set(cur) - set(ledger_heads)):
        push_check.append({"kind": "pr_new", "id": f"#{n}", "to": cur[n], "reason": "PR není v ledgeru"})

    status = "NEEDS_REVIEW" if problems else ("NEEDS_PUSH_CHECK" if push_check else "OK")
    return {
        "status": status,
        "checked_at": now.isoformat().replace("+00:00", "Z"),
        "ledger_commits": len(known),
        "ledger_prs": len(ledger_heads),
        "push_check": push_check,
        "problems": problems,
        "note": "jen delta kroku 3 oddílu J; bez cen, není verdikt; čas pushe ověřit ručně (gh api …/activity)",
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ledger", default="reports/deadline-precut-ledger-20261231.json")
    ap.add_argument("--basis", default="reports/deadline-verdict-basis-20261228.md",
                    help="podklad verdiktu; commity se berou z oddílu B (stejný regex jako check_deadline_basis.py)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--current-prs", help="JSON [{pr, head_sha}] (offline/testy)")
    g.add_argument("--fetch-prs", action="store_true", help="načíst head PR z ledgeru přes gh api")
    ap.add_argument("--now", default=None, help="ISO UTC (fake-clock jen pro testy)")
    a = ap.parse_args(argv)

    try:
        ledger = json.load(open(a.ledger, encoding="utf-8"))
        basis = open(a.basis, encoding="utf-8").read()
    except (OSError, ValueError) as e:
        print(json.dumps({"status": "NEEDS_REVIEW", "problems": [f"vstup: {e}"]}, ensure_ascii=False))
        return 2
    commits = section_b_commits(basis)
    if a.fetch_prs:
        nums = [p.get("pr") for p in ledger.get("section_b_prs", []) if isinstance(p, dict)]
        prs = fetch_prs([n for n in nums if isinstance(n, int)])
    else:
        try:
            prs = json.load(open(a.current_prs, encoding="utf-8"))
        except (OSError, ValueError):
            prs = None
    now = parse_ts(a.now) if a.now else datetime.now(timezone.utc)
    if now is None:
        print(json.dumps({"status": "NEEDS_REVIEW", "problems": ["--now malformovaný"]}, ensure_ascii=False))
        return 2
    res = compute(ledger, commits, prs, now)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return {"OK": 0, "NEEDS_PUSH_CHECK": 1}.get(res["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
