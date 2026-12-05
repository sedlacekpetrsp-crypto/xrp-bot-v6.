"""PM-UPDOWN-PAIR — verdikt DODATEK 1 (review ChatGPT PR #86, komentář 7370983080).

Zmrazeno 2026-12-03 ~07:45Z před koncem okna (12:06Z); výsledky nečteny. Nahrazuje verdict.py (v1 ponechán jako záznam).
Vstup: výstupy eval_d1.sql (D1-A, D1-R, D1-C) jako JSON seznamy řádků z query_render_postgres.
Použití: python3 verdict_d1.py A.json R.json C.json

Změny proti v1 (body review 1–5):
 1. žádné tiché None→0: chybějící/nečíselné/NaN/Inf pole ⇒ INVALID_RUN; chybí-li jen A nebo jen R ⇒ INVALID_RUN.
 2. status IS DISTINCT FROM 'resolved' (SQL); C hledá settlement jen uvnitř okna (SQL).
 3. shoda A×R: n, PnL i cost; per-slug rekonciliace (cost, PnL, UP = DOWN = kusy settlementu), 0 nesouladů.
 4. verze/délka okna je explicitní brána; C > 0 blokuje kladný verdikt (⇒ NEPRŮKAZNÉ).
 5. stres poplatku z čisté ceny (SQL: max p(1−p) přes r ∈ {0; 0,07}); stres jen omezení, ne součást verdiktu.
"""
from __future__ import annotations

import json
import math
import sys

MIN_MARKETS = 300
MIN_DAYS = 7.0
TOL = 1e-6
WINDOW_START = 1795694760   # 2026-11-26 12:06:00Z
WINDOW_END = 1796299560     # 2026-12-03 12:06:00Z
# začátek nepřerušené verze logiky (registr ř. 199–201): instant_pair od spuštění, confirmed od deploye 11-28 08:18Z
VERSION_START = {"instant_pair": 1795694760, "instant_pair_confirmed": 1795853882}  # deploy b35c991 finished 11-28 08:18:01.67Z
PRIMARY = "instant_pair"
STRATEGIES = ("instant_pair", "instant_pair_confirmed")


class Bad(ValueError):
    pass


def num(row: dict, key: str) -> float:
    if key not in row or row[key] is None:
        raise Bad(f"chybí {key}")
    try:
        v = float(row[key])
    except (TypeError, ValueError):
        raise Bad(f"nečíselné {key}={row[key]!r}")
    if not math.isfinite(v):
        raise Bad(f"nekonečné/NaN {key}")
    return v


def _one(s: str, ra: dict | None, rr: dict | None, unsettled: int) -> dict:
    if ra is None and rr is None:
        return {"verdict": "NEPRŮKAZNÉ", "reason": "žádná data v okně"}
    if ra is None or rr is None:
        return {"verdict": "INVALID_RUN", "issues": ["chybí jedna z cest A/R"]}
    try:
        n = int(num(ra, "n"))
        pnl, cost = num(ra, "pnl"), num(ra, "cost")
        h1, h2 = num(ra, "pnl_h1"), num(ra, "pnl_h2")
        n_h1, n_h2 = int(num(ra, "n_h1")), int(num(ra, "n_h2"))
        checks_a = {k: num(ra, k) for k in ("n_status_bad", "n_null", "realized_abs", "dup_rows")}
        n_r = int(num(rr, "n"))
        pnl_b, cost_b = num(rr, "pnl_b"), num(rr, "cost_b")
        checks_r = {k: num(rr, k) for k in ("n_no_fills", "n_with_sell", "n_cost_mismatch",
                                             "n_pnl_mismatch", "n_share_mismatch")}
        stress = {k: num(rr, k) for k in ("pnl_fee_x2", "pnl_fee_x3", "pnl_slip_1tick")}
    except Bad as e:
        return {"verdict": "INVALID_RUN", "issues": [str(e)]}
    issues = []
    if n_r != n:
        issues.append(f"n A={n} != n R={n_r}")
    if n_h1 + n_h2 != n:
        issues.append("n_h1 + n_h2 != n")
    if abs(pnl - pnl_b) > TOL * max(n, 1):
        issues.append(f"pnl A={pnl} != R={pnl_b}")
    if abs(cost - cost_b) > TOL * max(n, 1):
        issues.append(f"cost A={cost} != R={cost_b}")
    if abs(pnl - (h1 + h2)) > TOL * max(n, 1):
        issues.append("pnl != pnl_h1 + pnl_h2")
    issues += [f"{k}={v:g}" for k, v in {**checks_a, **checks_r}.items() if v != 0]
    if issues:
        return {"verdict": "INVALID_RUN", "issues": issues}
    res = {"n": n, "n_h1": n_h1, "n_h2": n_h2, "pnl": pnl, "pnl_h1": h1, "pnl_h2": h2, "cost": cost,
           "ret_pct": 100 * pnl / cost if cost else None, **stress, "unsettled_slugs": unsettled}
    days = (WINDOW_END - max(WINDOW_START, VERSION_START[s])) / 86400
    res["version_days"] = round(days, 3)
    res["stress_flags"] = [k for k, v in stress.items() if v <= 0]
    if days < MIN_DAYS:
        res["verdict"], res["reason"] = "NEPRŮKAZNÉ", f"verze běží {days:.2f} d < {MIN_DAYS} d (jen informativní)"
    elif n < MIN_MARKETS:
        res["verdict"], res["reason"] = "NEPRŮKAZNÉ", f"n={n} < {MIN_MARKETS}"
    elif not (pnl > 0 and h1 > 0 and h2 > 0):
        res["verdict"] = "NEPROŠLO"
    elif unsettled > 0:
        res["verdict"], res["reason"] = "NEPRŮKAZNÉ", f"{unsettled} trhů s fills bez settlementu (výběrové riziko)"
    else:
        res["verdict"] = "PROŠLO_HORNÍ_MEZ"   # i hlavní strategie = jen horní mez (README), ne důkaz edge
    return res


def verdict(a_rows: list, r_rows: list, c_rows: list) -> dict:
    try:
        a = {r["strategy"]: r for r in a_rows}
        rr = {r["strategy"]: r for r in r_rows}
        c = {r["strategy"]: int(num(r, "slugs_with_fills_no_settlement")) for r in c_rows}
    except (Bad, KeyError, TypeError) as e:
        return {s: {"verdict": "INVALID_RUN", "issues": [f"vstup: {e}"]} for s in STRATEGIES}
    return {s: _one(s, a.get(s), rr.get(s), c.get(s, 0)) for s in STRATEGIES}


if __name__ == "__main__":
    rows = [json.load(open(p, encoding="utf-8")) for p in sys.argv[1:4]]
    print(json.dumps(verdict(*rows), ensure_ascii=False, indent=2))
