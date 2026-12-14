"""Sestavení e_deploys.json pro okno E (PIPELINE_E §2.2) z read-only výpisu Render list_events / list_deploys.

Není součástí zmrazené pipeline (PIPELINE_E.sha256 se nemění); jde jen o deterministický přepis vstupu §2.2,
připravený PŘED uzavřením intervalu [E0 − 1 h, E1 + 1 h] (autopilot běh #232, 2026-12-14 ~23:10Z).

Pravidla (předem, konzervativně):
- deploy_ts = unix s každé události deploy_started / deploy_ended / server_restarted v [E0 − 1 h, E1 + 1 h];
  zero_downtime_redeploy_started/_ended (údržba Render) se započítá jako restart (dialog 0547 bod 1, překryv instancí).
- commit_start / commit_end = commit deploye, který byl live v E0 resp. E1 (z list_deploys: startedAt ≤ t < deaktivace).
- instant_pair_code_changed = `git diff --quiet commit_start commit_end -- polymarket_paper/` ≠ 0
  + navíc any_intermediate_code_change: změna polymarket_paper/ mezi libovolnými dvěma po sobě nasazenými commity
  v okně (rollback by jinak změnu zakryl — DODATEK 2 ř. 53, konzervativní výklad).
- complete = čas výpisu ≥ E1 + 1 h; jinak je soubor PŘEDBĚŽNÝ a nesmí vstoupit do RUN_REQUEST_E.
- Integrita: instant_pair_code_changed or any_intermediate_code_change ⇒ verdikt INVALID_RUN (eval_d2 integrity_issues),
  RUN_REQUEST_E se neodesílá.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone

E0 = "2026-12-08T00:00:00Z"
E1 = "2026-12-15T00:00:00Z"
COUNTED = {"deploy_started", "deploy_ended", "server_restarted",
           "zero_downtime_redeploy_started", "zero_downtime_redeploy_ended"}


def ts(s: str) -> int:
    s = s.replace("Z", "+00:00")
    if "." in s:  # Render vrací až 6–9 desetinných míst
        head, rest = s.split(".", 1)
        frac, tz = rest[:-6], rest[-6:]
        s = f"{head}.{frac[:6]}{tz}"
    return int(datetime.fromisoformat(s).timestamp())


def live_commit(deploys: list[dict], t: int) -> str:
    """Commit deploye, který byl live v čase t (poslední úspěšně dokončený deploy s finishedAt ≤ t)."""
    done = [d for d in deploys if d.get("finishedAt") and d.get("status") in ("live", "deactivated")]
    done.sort(key=lambda d: ts(d["finishedAt"]))
    cur = None
    for d in done:
        if ts(d["finishedAt"]) <= t:
            cur = d["commit"]["id"]
    if cur is None:
        raise ValueError("žádný deploy live v čase %d" % t)
    return cur


def code_changed(a: str, b: str, repo: str = ".") -> bool:
    r = subprocess.run(["git", "-C", repo, "diff", "--quiet", a, b, "--", "polymarket_paper/"])
    if r.returncode not in (0, 1):
        raise RuntimeError("git diff selhal")
    return r.returncode == 1


def build(events: list[dict], deploys: list[dict], listed_at: str, repo: str = ".",
          differ=code_changed) -> dict:
    e0, e1 = ts(E0), ts(E1)
    lo, hi = e0 - 3600, e1 + 3600
    sel = sorted((ts(e["timestamp"]), e["type"], e["id"]) for e in events
                 if e["type"] in COUNTED and lo <= ts(e["timestamp"]) <= hi)
    c_start, c_end = live_commit(deploys, e0), live_commit(deploys, e1)
    chain = [c_start] + [d["commit"]["id"] for d in sorted(deploys, key=lambda d: ts(d["startedAt"]))
                         if d.get("finishedAt") and e0 < ts(d["finishedAt"]) <= e1]
    steps = [(a, b, differ(a, b, repo)) for a, b in zip(chain, chain[1:]) if a != b]
    changed = differ(c_start, c_end, repo) if c_start != c_end else False
    return {
        "deploy_ts": [t for t, _, _ in sel],
        "events": [{"ts": t, "type": ty, "id": i} for t, ty, i in sel],
        "commit_start": c_start,
        "commit_end": c_end,
        "instant_pair_code_changed": changed,
        "intermediate_steps": [{"from": a, "to": b, "polymarket_paper_changed": c} for a, b, c in steps],
        "any_intermediate_code_change": any(c for _, _, c in steps),
        "listed_at": listed_at,
        "complete": ts(listed_at) >= hi,
        "integrity_verdict": "INVALID_RUN" if (changed or any(c for _, _, c in steps)) else "OK",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("events")
    ap.add_argument("deploys")
    ap.add_argument("--listed-at", required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = build(json.load(open(a.events)), json.load(open(a.deploys)), a.listed_at, a.repo)
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps({k: out[k] for k in ("commit_start", "commit_end", "instant_pair_code_changed",
                                          "any_intermediate_code_change", "complete", "integrity_verdict")}))


if __name__ == "__main__":
    main()
