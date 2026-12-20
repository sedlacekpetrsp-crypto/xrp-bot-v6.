#!/usr/bin/env python3
"""Nezávislý přepočet summary.json forward PAPER XS_INTRADAY_SEASONALITY_4H (PR #131) jen z trades.csv + blocks.csv.

Jen standardní knihovna, nesdílí kód s research/xs_intraday_seasonality/engine.py ani s run.py.
Kontroly (každá PASS/FAIL, tolerance kvůli zaokrouhlení CSV):
  C1  řetěz equity v blocks.csv: equity_end[k] == equity_start[k+1], equity_start[0] == kapitál
  C2  identita bloku: equity_end ≈ equity_start · (1 + gross_ret − cost_ret)        (gross/cost na 6 des. míst)
  C3  náklady bloku z ledgeru: Σ cost (TRADE/FORCED/FUNDING) v bloku ≈ cost_ret · equity_start
  C4  EQ řádky ledgeru == equity_end v blocks.csv (pořadí 1:1)
  C5  hotovostní replay celého ledgeru: na konci všechny pozice 0 a hotovost == konečná equity (bez cen MARK,
      protože poslední blok se likviduje TRADE řádky v 23:59)
  C6  summary.x1: net_return, gross_bp_per_block, cost_bp_per_block, max_dd (denní equity), legs, blocks, active_blocks
  C7  summary.x1.gross_nw_t: vlastní Newey-West (Bartlett, lag 6) z gross_ret
  C8  ×2/×3: hrubý výnos stejný jako ×1 (±0,05 bp), náklad ≈ m × náklad ×1 (±2 %), pořadí net ×1 > ×2 > ×3
Výstup: JSON s výsledky kontrol; návratový kód 0 = vše PASS, 1 = něco FAIL.
"""
import csv
import json
import math
import sys
from collections import defaultdict

CAPITAL = 10_000.0


def load(dirpath):
    with open(f"{dirpath}/summary.json") as f:
        summary = json.load(f)
    with open(f"{dirpath}/blocks.csv", newline="") as f:
        blocks = [dict(r) for r in csv.DictReader(f)]
    with open(f"{dirpath}/trades.csv", newline="") as f:
        trades = [dict(r) for r in csv.DictReader(f)]
    return summary, blocks, trades


def newey_west_t(x, lag=6):
    n = len(x)
    if n < 3:
        return 0.0
    m = sum(x) / n
    e = [v - m for v in x]
    s = sum(v * v for v in e) / n
    for k in range(1, lag + 1):
        if k >= n:
            break
        g = sum(e[i] * e[i - k] for i in range(k, n)) / n
        s += 2.0 * (1.0 - k / (lag + 1.0)) * g
    return m / math.sqrt(s / n) if s > 0 else 0.0


def max_dd(eq):
    peak, dd = -math.inf, 0.0
    for v in eq:
        peak = max(peak, v)
        dd = max(dd, 1.0 - v / peak)
    return dd


def check(summary, blocks, trades, capital=CAPITAL):
    res = {}
    es = [float(b["equity_start"]) for b in blocks]
    ee = [float(b["equity_end"]) for b in blocks]
    g = [float(b["gross_ret"]) for b in blocks]
    c = [float(b["cost_ret"]) for b in blocks]
    legs = [int(b["legs"]) for b in blocks]
    n = len(blocks)

    # C1
    chain = abs(es[0] - capital) < 1e-6 and all(abs(ee[k] - es[k + 1]) < 1e-3 for k in range(n - 1))
    res["C1_equity_chain"] = chain
    # C2 (gross/cost zaokrouhleny na 1e-6 ⇒ |Δ| ≤ ~2e-6 · equity)
    c2 = max(abs(es[k] * (1 + g[k] - c[k]) - ee[k]) / es[k] for k in range(n))
    res["C2_block_identity_max_rel"] = c2
    res["C2_block_identity"] = c2 <= 2e-6
    # C3 + C4: přiřazení ledgeru k blokům podle EQ řádků (EQ uzavírá blok)
    cost_by_blk = defaultdict(float)
    eq_rows = []
    k = 0
    for r in trades:
        if r["kind"] == "EQ":
            eq_rows.append(float(r["equity"]))
            k += 1
        elif r["kind"] in ("TRADE", "FORCED", "FUNDING"):
            cost_by_blk[k] += float(r["cost"])
    c3 = max(abs(cost_by_blk[i] - c[i] * es[i]) / es[i] for i in range(n)) if len(eq_rows) == n else math.inf
    res["C3_ledger_cost_max_rel"] = c3
    res["C3_ledger_cost"] = c3 <= 2e-6
    res["C4_eq_rows_match"] = len(eq_rows) == n and all(abs(eq_rows[i] - ee[i]) < 1e-3 for i in range(n))
    # C5 hotovostní replay
    cash, q, last_px = capital, defaultdict(float), {}
    for r in trades:
        if r["kind"] in ("TRADE", "FORCED"):
            dq, px = float(r["dq"]), float(r["price"])
            cash -= dq * px + float(r["cost"])
            q[r["symbol"]] += dq
            last_px[r["symbol"]] = px
        elif r["kind"] == "FUNDING":
            cash -= float(r["cost"])
    # dq v CSV na 10 platných číslic ⇒ zbytek pozice měřit v notional (USD), ne v kusech
    resid = {s: abs(v) * last_px[s] for s, v in q.items()}
    res["C5_max_residual_notional_usd"] = max(resid.values(), default=0.0)
    open_syms = sorted(s for s, v in resid.items() if v > 1e-4)
    flat = not open_syms
    res["C5_final_cash"] = cash
    res["C5_open_symbols"] = open_syms
    res["C5_cash_replay_rel"] = abs(cash - ee[-1]) / ee[-1]
    # dq v CSV na 10 platných číslic ⇒ tolerance 1e-6 relativně
    res["C5_cash_replay"] = flat and res["C5_cash_replay_rel"] <= 1e-6
    # C6
    x1 = summary["x1"]
    daily = [capital] + [ee[i] for i, b in enumerate(blocks) if b["block_start_utc"].endswith("20:00")]
    mine = {
        "net_return": ee[-1] / capital - 1.0,
        "gross_bp_per_block": sum(g) / n * 1e4,
        "cost_bp_per_block": sum(c) / n * 1e4,
        "max_dd": max_dd(daily),
        "legs": sum(legs),
        "blocks": n,
        "active_blocks": sum(1 for v in legs if v > 0),
    }
    tol = {"net_return": 1e-6, "gross_bp_per_block": 0.01, "cost_bp_per_block": 0.01, "max_dd": 1e-5}
    c6 = {}
    for key, v in mine.items():
        ref = summary["blocks"] if key == "blocks" else x1[key]
        c6[key] = {"recomputed": v, "summary": ref, "ok": abs(v - ref) <= tol.get(key, 0)}
    res["C6_x1_fields"] = c6
    res["C6_x1"] = all(d["ok"] for d in c6.values())
    # C7
    t = newey_west_t(g)
    res["C7_nw_t"] = {"recomputed": t, "summary": x1["gross_nw_t"]}
    res["C7_nw_t_ok"] = abs(t - x1["gross_nw_t"]) <= 0.01
    # C8
    ok8 = True
    for m in (2, 3):
        xm = summary[f"x{m}"]
        ok8 &= abs(xm["gross_bp_per_block"] - x1["gross_bp_per_block"]) <= 0.05
        ok8 &= abs(xm["cost_bp_per_block"] / (m * x1["cost_bp_per_block"]) - 1) <= 0.02
        ok8 &= xm["legs"] == x1["legs"]
    ok8 &= x1["net_return"] > summary["x2"]["net_return"] > summary["x3"]["net_return"]
    res["C8_cost_multipliers"] = bool(ok8)
    res["ALL_PASS"] = all(res[k] for k in ("C1_equity_chain", "C2_block_identity", "C3_ledger_cost",
                                            "C4_eq_rows_match", "C5_cash_replay", "C6_x1", "C7_nw_t_ok",
                                            "C8_cost_multipliers"))
    return res


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    d = argv[0] if argv else "research/forward/xs_seasonality_4h"
    res = check(*load(d))
    print(json.dumps(res, indent=1, ensure_ascii=False, default=float))
    return 0 if res["ALL_PASS"] else 1


if __name__ == "__main__":
    sys.exit(main())
