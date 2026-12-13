"""XRP_VOLATILITY_HARVEST_V1 (#112) — vyhodnocení bran G1–G7 podle ZMRAZENÉHO PROTOCOL.md. Výhradně PAPER.

Použití: python -I research/volatility_harvest/evaluate.py run   (čte run/data/*.csv, píše run/results.json,
run/trades.csv, run/RESULTS.md). Žádná síť, žádné klíče. Všechna čísla níže jsou zmrazena před daty.
"""
import csv
import json
import math
import os
import sys
from datetime import date, timedelta
from statistics import NormalDist

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.volatility_harvest.engine import Portfolio, run_path  # noqa: E402

PAIRS = (("XRPUSDT", "BTCUSDT"), ("XRPUSDT", "SOLUSDT"), ("XRPUSDT", "HBARUSDT"), ("XRPUSDT", "USDT"))
RULES = ("daily", "band3", "band5", "band10")
N_CAND = len(PAIRS) * len(RULES)                           # 16
SEG = {"validation": ("2024-01-01", "2024-12-31"), "holdout": ("2025-01-01", "2026-11-30")}
YEARS = tuple(range(2021, 2027))                           # G6; 2026 do 2026-11-30
END = "2026-11-30"
ALPHA = 0.05 / N_CAND
BOOT_REPS, BOOT_BLOCK, SEED = 10_000, 20, 20261214
N_TRIALS_DSR = 450 + N_CAND                               # ledger R10b (N 450) + tato mřížka
ANN = math.sqrt(365)
KW = dict(step_a=0.0, step_b=0.0, min_notional=5.0)       # exchangeInfo snapshot nepoužit (PROTOCOL §2)


# ------------------------------------------------------------------ data
def load(data_dir):
    px = {}
    for s in {a for p in PAIRS for a in p if a != "USDT"}:
        with open(f"{data_dir}/{s}.csv") as f:
            px[s] = [(r["day"], float(r["open"]), float(r["close"])) for r in csv.DictReader(f)]
    return px


def g1_check(px):
    """Společný vzorek = od nejpozdějšího startu do END; 0 duplicit, 0 mezer, kladné ceny."""
    start = max(rows[0][0] for rows in px.values())
    issues = []
    for s, rows in px.items():
        days = [d for d, _, _ in rows if start <= d <= END]
        if len(days) != len(set(days)):
            issues.append(f"{s}: duplicity")
        d0, d1 = date.fromisoformat(start), date.fromisoformat(END)
        expect = (d1 - d0).days + 1
        if len(set(days)) != expect:
            issues.append(f"{s}: {len(set(days))} dní vs očekávaných {expect}")
        if any(not (o > 0 and c > 0) for d, o, c in rows if start <= d <= END):
            issues.append(f"{s}: nekladná cena")
    return start, issues


def bars_for(px, a, b, lo, hi):
    da = {d: (o, c) for d, o, c in px[a]}
    db = {d: (o, c) for d, o, c in px[b]} if b != "USDT" else None
    out, d = [], date.fromisoformat(lo)
    while d.isoformat() <= hi:
        k = d.isoformat()
        oa, ca = da[k]
        ob, cb = db[k] if db else (1.0, 1.0)
        out.append((k, oa, ca, ob, cb))
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ metriky
def log_returns(curve):
    v = np.array([x for _, x in curve], dtype=float)
    return np.diff(np.log(v))


def sharpe(r):
    sd = r.std(ddof=1)
    return float(r.mean() / sd * ANN) if sd > 0 else 0.0


def max_dd(curve):
    v = np.array([x for _, x in curve], dtype=float)
    peak = np.maximum.accumulate(v)
    return float((1 - v / peak).max())


def segment(bars, rule, b_is_cash, mult):
    """Čerstvý účet na segmentu: počáteční nákup za open 1. dne, likvidace za close posledního (stejně pro B&H)."""
    ps, cs = run_path(bars, rule, b_is_cash=b_is_cash, mult=mult, **KW)
    ph, ch = run_path(bars, "hold", b_is_cash=b_is_cash, mult=mult, **KW)
    _, _, ca, _, cb = bars[-1]
    ls, lh = ps.liquidation_value(ca, cb), ph.liquidation_value(ca, cb)
    rs, rh = log_returns(cs), log_returns(ch)
    return {
        "liq_s": ls, "liq_h": lh, "inc_log": math.log(ls / lh), "inc_usdt": ls - lh,
        "fees_s": ps.s.fees, "fees_h": ph.s.fees, "fees_rebal": ps.s.fees - ph.s.fees,
        "n_trades": len(ps.s.trades) - 2, "turnover": ps.s.turnover,
        "sharpe_s": sharpe(rs), "sharpe_h": sharpe(rh), "dd_s": max_dd(cs), "dd_h": max_dd(ch),
        "_diff": rs - rh, "_trades": ps.s.trades, "_ps": ps, "_bars": bars,
    }


def replay_trades(trades, b_is_cash, equity=10_000.0):
    """Nezávislý přepočet z ledgeru obchodů (bod 11): hotovost a množství jen ze záznamů notional/cost."""
    qa = qb = 0.0
    cash = equity
    for t in trades:
        sign = 1 if t["side"] == "BUY" else -1
        if t["leg"] == "A":
            qa += sign * t["qty"]
        else:
            qb += sign * t["qty"]
        cash += -(t["notional"] + t["cost"]) if sign == 1 else (t["notional"] - t["cost"])
    return qa, qb, cash


def stationary_bootstrap_idx(T, reps, block, seed):
    rng = np.random.default_rng(seed)
    p = 1.0 / block
    idx = np.empty((reps, T), dtype=np.int64)
    idx[:, 0] = rng.integers(0, T, reps)
    for t in range(1, T):
        new = rng.random(reps) < p
        idx[:, t] = np.where(new, rng.integers(0, T, reps), (idx[:, t - 1] + 1) % T)
    return idx


def dsr(r, sr_var, n_trials):
    """Deflated Sharpe (Bailey & López de Prado 2014), neannualizovaný SR denní řady r."""
    nd = NormalDist()
    T = len(r)
    sd = r.std(ddof=1)
    if sd == 0 or T < 3:
        return 0.0
    sr = r.mean() / sd
    z = (r - r.mean()) / sd
    skew, kurt = float((z ** 3).mean()), float((z ** 4).mean())
    g = 0.5772156649
    sr0 = math.sqrt(max(sr_var, 0.0)) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials) + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr * sr, 1e-12))
    return nd.cdf((sr - sr0) * math.sqrt(T - 1) / den)


# ------------------------------------------------------------------ hlavní běh
def evaluate(px):
    start, issues = g1_check(px)
    out = {"protocol": "research/volatility_harvest/PROTOCOL.md (FROZEN)", "common_start": start, "end": END,
           "g1_issues": issues, "g1": not issues, "alpha_bonferroni": ALPHA, "n_trials_dsr": N_TRIALS_DSR,
           "candidates": [], "trade_rows": [], "replay_max_abs_err": 0.0}
    if issues:
        out["verdict"] = "INCONCLUSIVE (G1 data)"
        return out
    T = None
    cands = []
    for a, b in PAIRS:
        cash = b == "USDT"
        segbars = {k: bars_for(px, a, b, lo, hi) for k, (lo, hi) in SEG.items()}
        yearbars = {y: bars_for(px, a, b, f"{y}-01-01", min(f"{y}-12-31", END)) for y in YEARS}
        for rule in RULES:
            c = {"pair": f"{a[:-4]}/{b[:-4] if b != 'USDT' else 'USDT'}", "rule": rule, "seg": {}}
            for m in (1, 2, 3):
                for k, bars in segbars.items():
                    r = segment(bars, rule, cash, m)
                    if m == 2:
                        qa, qb, cs = replay_trades(r["_trades"], cash)
                        ps = r["_ps"]
                        if cash:      # sleeve B = USDT: přesuny hotovosti nejsou obchody
                            err = max(abs(qa - ps.s.qty_a), abs(cs - (ps.s.cash + ps.s.qty_b)) / 1e4)
                        else:
                            err = max(abs(qa - ps.s.qty_a), abs(qb - ps.s.qty_b), abs(cs - ps.s.cash) / 1e4)
                        out["replay_max_abs_err"] = max(out["replay_max_abs_err"], err)
                        for t in r["_trades"]:
                            out["trade_rows"].append({"pair": c["pair"], "rule": rule, "segment": k, "mult": m, **t})
                        c.setdefault("_diff", {})[k] = r["_diff"]
                    c["seg"][f"{k}_x{m}"] = {kk: v for kk, v in r.items() if not kk.startswith("_")}
            c["years_x2"] = {y: segment(bars, rule, cash, 2)["inc_log"] for y, bars in yearbars.items()}
            cands.append(c)
    # G4 bootstrap (společné indexy pro všechny kandidáty)
    T = len(cands[0]["_diff"]["validation"]) + len(cands[0]["_diff"]["holdout"])
    idx = stationary_bootstrap_idx(T, BOOT_REPS, BOOT_BLOCK, SEED)
    val_srs = []
    for c in cands:
        d = np.concatenate([c["_diff"]["validation"], c["_diff"]["holdout"]])
        means = d[idx].mean(axis=1)
        c["boot_mean_daily"] = float(d.mean())
        c["boot_lower"] = float(np.quantile(means, ALPHA))
        val_srs.append(float(c["_diff"]["validation"].mean() / c["_diff"]["validation"].std(ddof=1))
                       if c["_diff"]["validation"].std(ddof=1) > 0 else 0.0)
    sr_var = float(np.var(val_srs, ddof=1))
    out["dsr_sr_var_cross16"] = sr_var
    for c in cands:
        S = c["seg"]
        v2, h2, v3, h3 = S["validation_x2"], S["holdout_x2"], S["validation_x3"], S["holdout_x3"]
        g = {}
        g["G2"] = v2["inc_log"] > 0 and h2["inc_log"] > 0 and v3["inc_log"] >= 0 and h3["inc_log"] >= 0
        inc = v2["inc_usdt"] + h2["inc_usdt"]
        fees = v2["fees_rebal"] + h2["fees_rebal"]
        g["G3"] = inc > 0 and inc >= 3 * fees
        g["G4"] = c["boot_lower"] > 0
        g["G5"] = all(s["dd_s"] <= s["dd_h"] + 0.02 and s["sharpe_s"] >= s["sharpe_h"] for s in (v2, h2))
        g["G6"] = sum(1 for x in c["years_x2"].values() if x > 0) >= 4
        c["dsr_validation"] = dsr(c["_diff"]["validation"], sr_var, N_TRIALS_DSR)
        g["G7_DSR"] = c["dsr_validation"] >= 0.95
        c["gates"] = g
        c["passed"] = all(g.values())
        c["inc_usdt_valhold_x2"], c["fees_rebal_valhold_x2"] = inc, fees
        del c["_diff"]
    out["candidates"] = cands
    passed = [c for c in cands if c["passed"]]
    out["passed"] = [f"{c['pair']} {c['rule']}" for c in passed]
    out["verdict"] = "GO (jen do forward PAPER, viz §5)" if passed else "NO-GO"
    return out


def write(out, d="run"):
    rows = out.pop("trade_rows")
    with open(f"{d}/trades.csv", "w", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    with open(f"{d}/results.json", "w") as f:
        json.dump(out, f, indent=1, default=float)
    L = [f"# XRP_VOLATILITY_HARVEST_V1 — výsledek (náklady ×2 pokud neuvedeno)", "",
         f"Verdikt: **{out['verdict']}**; G1 {'OK' if out['g1'] else out['g1_issues']}; společný start {out['common_start']}; "
         f"replay max chyba {out['replay_max_abs_err']:.2e}; α {ALPHA:.5f}; N(DSR) {N_TRIALS_DSR}", "",
         "| pár | pravidlo | Δlog val | Δlog hold | Δlog val ×3 | Δlog hold ×3 | Δ USDT v+h | náklad rebal | boot dolní | DSR | roky>0 | G2 G3 G4 G5 G6 G7 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in out["candidates"]:
        S = c["seg"]
        yrs = sum(1 for x in c["years_x2"].values() if x > 0)
        gs = " ".join("✔" if v else "✘" for v in c["gates"].values())
        L.append(f"| {c['pair']} | {c['rule']} | {S['validation_x2']['inc_log']:+.4f} | {S['holdout_x2']['inc_log']:+.4f} | "
                 f"{S['validation_x3']['inc_log']:+.4f} | {S['holdout_x3']['inc_log']:+.4f} | {c['inc_usdt_valhold_x2']:+.1f} | "
                 f"{c['fees_rebal_valhold_x2']:.1f} | {c['boot_lower']:+.2e} | {c['dsr_validation']:.3f} | {yrs}/6 | {gs} |")
    with open(f"{d}/RESULTS.md", "w") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("usage: evaluate.py run")
    write(evaluate(load("run/data")))
