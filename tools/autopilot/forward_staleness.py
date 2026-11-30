#!/usr/bin/env python3
"""Kontrola zastaralosti forward PAPER výsledků (N1, dialog 0474; běh #147).

Proč ne `schedule:` v forward-paper.yml: GitHub spouští plánované workflow jen z výchozí větve (main),
workflow je ale jen v `research/autopilot` a do main se bez schválení vlastníka nezapisuje.
Náhrada: autopilot každým během spustí tento skript; při STALE (updated_for starší než --max-age-days
od posledního uzavřeného UTC dne) spustí `workflow_dispatch` forward-paper.yml na research/autopilot
(jen veřejná data Binance Vision, žádné secrets) a v hlášení uvede `updated_for`.

Exit 0 = vše čerstvé, 1 = aspoň jeden STALE, 2 = chyba čtení.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys


def check(root: pathlib.Path, today: dt.date, max_age_days: int) -> tuple[list[str], bool]:
    lines, stale_any = [], False
    last_closed = today - dt.timedelta(days=1)
    files = sorted(root.glob("*/status.json"))
    if not files:
        raise FileNotFoundError(f"žádný status.json pod {root}")
    for f in files:
        d = json.loads(f.read_text())
        upd = dt.date.fromisoformat(d["updated_for"])
        lag = (last_closed - upd).days
        stale = lag > max_age_days
        stale_any |= stale
        lines.append(f"{f.parent.name}: updated_for={upd} lag_days={lag} {'STALE' if stale else 'OK'}")
    return lines, stale_any


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="research/forward")
    ap.add_argument("--today", default=None, help="YYYY-MM-DD (UTC), výchozí dnešek")
    ap.add_argument("--max-age-days", type=int, default=1, help="tolerance proti poslednímu uzavřenému dni (1 = 48 h)")
    a = ap.parse_args()
    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(dt.timezone.utc).date()
    try:
        lines, stale = check(pathlib.Path(a.root), today, a.max_age_days)
    except Exception as e:  # noqa: BLE001
        print(f"NEOVĚŘENO: {e}")
        return 2
    print("\n".join(lines))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
