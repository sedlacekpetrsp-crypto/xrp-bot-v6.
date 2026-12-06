"""PM-UPDOWN-PAIR — deterministický verdikt z výstupů eval.sql (dotazy A, B, C).

Zmrazeno 2026-12-03 (autopilot #161) před koncem okna 2026-12-03 12:06Z. Pravidla = PROTOCOL.md §4.
Použití: python3 verdict.py A.json B.json C.json  (JSON = seznam řádků přesně jak je vrátí query_render_postgres).
"""
from __future__ import annotations

import json
import sys

MIN_MARKETS = 300          # README polymarket_paper: ≥ 300 trhů na strategii
AGREE_TOL_PER_ROW = 1e-6   # shoda cesta A (settlement) vs B (fills)
PRIMARY = "instant_pair"   # nezměněná logika celé okno (registr ř. 200–201)
SECONDARY = "instant_pair_confirmed"


def _f(x) -> float:
    return float(x) if x is not None else 0.0


def verdict(a_rows: list[dict], b_rows: list[dict], c_rows: list[dict]) -> dict:
    a = {r["strategy"]: r for r in a_rows}
    b = {r["strategy"]: r for r in b_rows}
    c = {r["strategy"]: int(r["slugs_with_fills_no_settlement"]) for r in c_rows}
    out = {}
    for s in (PRIMARY, SECONDARY):
        ra, rb = a.get(s), b.get(s)
        if ra is None or rb is None:
            out[s] = {"verdict": "NEPRŮKAZNÉ", "reason": "žádná data v okně"}
            continue
        n = int(ra["n"])
        issues = []
        if int(rb["n"]) != n:
            issues.append(f"n A={n} != n B={rb['n']}")
        if abs(_f(ra["pnl"]) - _f(rb["pnl_b"])) > AGREE_TOL_PER_ROW * max(n, 1):
            issues.append(f"pnl A={ra['pnl']} != pnl B={rb['pnl_b']}")
        if int(ra.get("n_not_resolved") or 0):
            issues.append("nevyřešené settlementy")
        if int(ra.get("dup_rows") or 0):
            issues.append(f"duplicitní settlement řádky {ra['dup_rows']}")
        if abs(_f(ra.get("realized_sum"))) > 1e-9 or int(rb.get("n_with_sell") or 0):
            issues.append("instant strategie nemá mít prodeje/realized")
        if issues:
            out[s] = {"verdict": "INVALID_RUN", "issues": issues}
            continue
        pnl, h1, h2 = _f(ra["pnl"]), _f(ra["pnl_h1"]), _f(ra["pnl_h2"])
        cost = _f(ra["cost"])
        res = {
            "n": n, "n_h1": int(ra["n_h1"]), "n_h2": int(ra["n_h2"]),
            "pnl": pnl, "pnl_h1": h1, "pnl_h2": h2,
            "ret_pct": 100 * pnl / cost if cost else None,
            "pnl_fee_x2": _f(rb["pnl_fee_x2"]), "pnl_fee_x3": _f(rb["pnl_fee_x3"]),
            "pnl_slip_1tick": _f(rb["pnl_slip_1tick"]),
            "unsettled_slugs": c.get(s, 0),
        }
        if n < MIN_MARKETS:
            res["verdict"] = "NEPRŮKAZNÉ"
            res["reason"] = f"n={n} < {MIN_MARKETS}"
        elif pnl > 0 and h1 > 0 and h2 > 0:
            # README: kladný = nutná, ne postačující podmínka (plnění za ask bez latence/konkurence)
            res["verdict"] = "PROŠLO_HORNÍ_MEZ" if s == PRIMARY else "PROŠLO"
        else:
            res["verdict"] = "NEPROŠLO"
        res["stress_flags"] = [k for k in ("pnl_fee_x2", "pnl_fee_x3", "pnl_slip_1tick") if res[k] <= 0]
        out[s] = res
    return out


if __name__ == "__main__":
    rows = [json.load(open(p, encoding="utf-8")) for p in sys.argv[1:4]]
    print(json.dumps(verdict(*rows), ensure_ascii=False, indent=2))
