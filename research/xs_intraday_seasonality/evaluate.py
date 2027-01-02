"""XS_INTRADAY_SEASONALITY_4H — vyhodnocení bran G0–G7 podle ZMRAZENÉHO PROTOCOL.md (b12bf8e). Výhradně PAPER.

Použití: python -I research/xs_intraday_seasonality/evaluate.py run
Čte run/data/*.csv + run/data_source.json, píše run/results.json, run/trades.csv, run/RESULTS_auto.md. Bez sítě.
Segmenty se otevírají POSTUPNĚ: G1 → ladění (G0) → teprve pak validace → holdout (`opened_segments`).
Volby, které protokol nechává otevřené (zapsáno před daty, konzervativně):
- G7 porovnává max DD strategie při nákladech ×2 s benchmarkem ×1 (přísnější než ×1 vs ×1).
- DSR: V[SR] = 0,5 je rozptyl ANUALIZOVANÉHO Sharpe (R10: práh SR ≈ 3,07 při T 731), převod na denní /365.
- G5 roky 2021–2022 z ladicího běhu ×2, 2023–2024 z validačního běhu ×2 (čerstvý účet v každém segmentu).
"""
import csv
import glob
import json
import math
import os
import sys
from datetime import date, datetime, timezone
from statistics import NormalDist

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.xs_intraday_seasonality import engine as E  # noqa: E402

T0 = date(2020, 1, 1)
END = date(2026, 11, 30)
SEG = {"tuning": (date(2020, 7, 1), date(2022, 12, 31)),
       "validation": (date(2023, 1, 1), date(2024, 12, 31)),
       "holdout": (date(2025, 1, 1), END)}
L_MAIN, L_NEIGH = 20, (10, 40)
N_TRIALS = 469
SR_VAR_ANN = 0.5
G0_MULT, G0_T = 3.0, 2.0
MISSING_MAX = 0.01
G2_PF = 1.2
DD_RATIO = 0.6


def didx(d):
    return (d - T0).days


# ------------------------------------------------------------------ data
def load_panel(data_dir):
    files = sorted(glob.glob(f"{data_dir}/*.csv"))
    syms = [os.path.basename(f)[:-4] for f in files]
    n_days = (END - T0).days + 1
    H = n_days * 24
    t0_ms = int(datetime(T0.year, T0.month, T0.day, tzinfo=timezone.utc).timestamp() * 1000)
    o = np.full((H, len(syms)), np.nan)
    c = np.full((H, len(syms)), np.nan)
    v = np.full((H, len(syms)), np.nan)
    off_grid = 0
    for j, f in enumerate(files):
        with open(f) as fh:
            for r in csv.DictReader(fh):
                t = int(r["open_time_ms"]) - t0_ms
                if t % 3_600_000:
                    off_grid += 1
                    continue
                h = t // 3_600_000
                if 0 <= h < H and not np.isfinite(o[h, j]):
                    o[h, j], c[h, j], v[h, j] = float(r["open"]), float(r["close"]), float(r["quote_volume"])
    return E.Panel(syms, t0_ms, o, c, v), off_grid


def g1_data(src, off_grid):
    issues = []
    bad = [f["url"] for f in src.get("files", []) if not f.get("checksum_ok")]
    if bad:
        issues.append(f"CHECKSUM nesedí: {len(bad)}")
    dups = {s: m["duplicates"] for s, m in src.get("symbols", {}).items() if m.get("duplicates")}
    if dups:
        issues.append(f"duplicitní open_time: {dups}")
    if off_grid:
        issues.append(f"svíčky mimo hodinovou mřížku: {off_grid}")
    return issues


# ------------------------------------------------------------------ metriky
def daily_returns(res):
    eq = E.daily_equity(res)
    return eq, eq[1:] / eq[:-1] - 1


def profit_factor(r):
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    return float(pos / neg) if neg > 0 else float("inf")


def dsr(r, n_trials=N_TRIALS, sr_var_ann=SR_VAR_ANN):
    """Deflated Sharpe (Bailey & López de Prado 2014) denní řady r; V[SR] anualizovaný → denní."""
    nd = NormalDist()
    r = np.asarray(r, dtype=float)
    T = len(r)
    sd = r.std(ddof=1) if T > 2 else 0.0
    if sd == 0:
        return 0.0
    sr = r.mean() / sd
    z = (r - r.mean()) / sd
    skew, kurt = float((z ** 3).mean()), float((z ** 4).mean())
    g = 0.5772156649
    sr0 = math.sqrt(sr_var_ann / 365) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials) + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr * sr, 1e-12))
    return nd.cdf((sr - sr0) * math.sqrt(T - 1) / den)


def year_net(res, p):
    eq = E.daily_equity(res)
    first_day = res["blocks"][0][0] // 24
    out = {}
    for i in range(1, len(eq)):
        y = (T0.toordinal() + first_day + i - 1)
        yr = date.fromordinal(y).year
        out.setdefault(yr, [eq[i - 1], eq[i]])
        out[yr][1] = eq[i]
    return {y: math.log(b / a) for y, (a, b) in out.items()}


def summary(res, p):
    eq, r = daily_returns(res)
    g = np.array([b[3] for b in res["blocks"]])
    cst = np.array([b[4] for b in res["blocks"]])
    by_b = {}
    for b in res["blocks"]:
        by_b.setdefault((b[0] % 24) // 4, []).append(b[3])
    with_pos = sum(1 for b in res["blocks"] if b[6] > 0)
    turnover = sum(abs(float(t[4]) * float(t[5])) for t in res["trades"] if t[3] in ("TRADE", "FORCED"))
    return {
        "net_log": float(math.log(eq[-1] / eq[0])), "final_equity": float(eq[-1]),
        "gross_mean_block": float(g.mean()), "cost_mean_block": float(cst.mean()),
        "gross_nw_t": E.newey_west_t(g, 6), "pf_daily": profit_factor(r), "max_dd": E.max_dd(eq),
        "sharpe_ann": float(r.mean() / r.std(ddof=1) * math.sqrt(365)) if r.std(ddof=1) > 0 else 0.0,
        "n_blocks": len(g), "blocks_with_position": with_pos, "legs": res["legs"], "missing_legs": res["missing_legs"],
        "turnover_per_block": float(turnover / max(with_pos, 1) / res["capital"]),
        "gross_mean_by_block_b": {str(k): float(np.mean(v)) for k, v in sorted(by_b.items())},
        "year_net_log": {str(k): v for k, v in year_net(res, p).items()},
    }


def run_seg(p, tables, br, seg, L, mult, bench=False):
    d0, d1 = (didx(x) for x in SEG[seg])
    sch = E.benchmark_schedule(p, d0, d1, tables) if bench else E.strategy_schedule(p, L, d0, d1, tables, br)
    res = E.simulate(p, sch, mult=mult, qvol30=tables[1])
    err = E.replay(res["trades"], res["capital"])[0]
    return res, err


# ------------------------------------------------------------------ hlavní běh
def evaluate(p, src, off_grid, out_dir="run"):
    out = {"protocol": "research/xs_intraday_seasonality/PROTOCOL.md (FROZEN b12bf8e)", "n_symbols": p.S,
           "n_trials_dsr": N_TRIALS, "opened_segments": [], "runs": {}, "gates": {}, "replay_max_rel_err": 0.0}
    issues = g1_data(src, off_grid)
    tables = E.day_tables(p)
    br = E.block_returns(p)
    runs, legs, missing = {}, 0, 0

    def do(key, seg, L, mult, bench=False):
        nonlocal legs, missing
        res, err = run_seg(p, tables, br, seg, L, mult, bench)
        out["replay_max_rel_err"] = max(out["replay_max_rel_err"], err)
        runs[key] = res
        out["runs"][key] = summary(res, p)
        if not bench:
            legs += res["legs"]
            missing += res["missing_legs"]
        return out["runs"][key]

    def verdict(v):
        out["verdict"] = v
        out["g1_issues"] = issues
        out["missing_leg_share"] = missing / legs if legs else 0.0
        return out, runs

    if issues:
        return verdict("INCONCLUSIVE")
    # --- ladění (G0)
    out["opened_segments"].append("tuning")
    t1 = do("tuning_L20_x1", "tuning", L_MAIN, 1)
    do("tuning_L20_x2", "tuning", L_MAIN, 2)
    g0 = t1["gross_mean_block"] >= G0_MULT * t1["cost_mean_block"] and t1["gross_nw_t"] >= G0_T
    out["gates"]["G0"] = {"pass": bool(g0), "gross_mean_block": t1["gross_mean_block"],
                          "cost_mean_block_x1": t1["cost_mean_block"], "ratio": t1["gross_mean_block"] / t1["cost_mean_block"]
                          if t1["cost_mean_block"] > 0 else None, "nw_t": t1["gross_nw_t"]}
    miss_share = missing / legs if legs else 0.0
    if miss_share > MISSING_MAX:
        issues.append(f"missing legs {miss_share:.4f} > {MISSING_MAX}")
    if out["replay_max_rel_err"] > 1e-6:
        issues.append(f"nezávislý přepočet odchylka {out['replay_max_rel_err']:.2e}")
    if issues:
        return verdict("INCONCLUSIVE")
    if not g0:
        return verdict("NO-GO")
    # --- validace
    out["opened_segments"].append("validation")
    for m in (1, 2, 3):
        do(f"validation_L20_x{m}", "validation", L_MAIN, m)
    for L in L_NEIGH:
        do(f"validation_L{L}_x2", "validation", L, 2)
    do("validation_bench_x1", "validation", L_MAIN, 1, bench=True)
    # --- holdout
    out["opened_segments"].append("holdout")
    for m in (1, 2, 3):
        do(f"holdout_L20_x{m}", "holdout", L_MAIN, m)
    do("holdout_bench_x1", "holdout", L_MAIN, 1, bench=True)
    R = out["runs"]
    miss_share = missing / legs if legs else 0.0
    if miss_share > MISSING_MAX:
        issues.append(f"missing legs {miss_share:.4f} > {MISSING_MAX}")
    if out["replay_max_rel_err"] > 1e-6:
        issues.append(f"nezávislý přepočet odchylka {out['replay_max_rel_err']:.2e}")
    v2 = R["validation_L20_x2"]
    _, rv = daily_returns(runs["validation_L20_x2"])
    years = {**{y: R["tuning_L20_x2"]["year_net_log"].get(str(y)) for y in (2021, 2022)},
             **{y: R["validation_L20_x2"]["year_net_log"].get(str(y)) for y in (2023, 2024)}}
    G = out["gates"]
    G["G1"] = {"pass": not issues, "missing_leg_share": miss_share}
    G["G2"] = {"pass": v2["net_log"] > 0 and v2["pf_daily"] > G2_PF, "net_log_x2": v2["net_log"], "pf": v2["pf_daily"],
               "net_log_x3_info": R["validation_L20_x3"]["net_log"]}
    G["G3"] = {"pass": R["holdout_L20_x2"]["net_log"] > 0 and
               math.copysign(1, R["holdout_L20_x2"]["gross_mean_block"]) == math.copysign(1, R["tuning_L20_x1"]["gross_mean_block"]),
               "net_log_x2": R["holdout_L20_x2"]["net_log"], "gross_mean_block": R["holdout_L20_x2"]["gross_mean_block"]}
    G["G4"] = {"pass": False, "dsr": dsr(np.log1p(rv))}
    G["G4"]["pass"] = G["G4"]["dsr"] >= 0.95
    G["G5"] = {"pass": sum(1 for v in years.values() if v is not None and v > 0) >= 3, "years_net_log_x2": years}
    G["G6"] = {"pass": all(R[f"validation_L{L}_x2"]["net_log"] > 0 for L in L_NEIGH),
               "net_log_x2": {L: R[f"validation_L{L}_x2"]["net_log"] for L in L_NEIGH}}
    G["G7"] = {"pass": all(R[f"{s}_L20_x2"]["max_dd"] <= DD_RATIO * R[f"{s}_bench_x1"]["max_dd"] for s in ("validation", "holdout")),
               "dd": {s: [R[f"{s}_L20_x2"]["max_dd"], R[f"{s}_bench_x1"]["max_dd"]] for s in ("validation", "holdout")}}
    if issues:
        return verdict("INCONCLUSIVE")
    return verdict("GO" if all(G[k]["pass"] for k in ("G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7")) else "NO-GO")


def write(out, runs, out_dir="run"):
    keep = [k for k in runs if k.endswith("_L20_x1") and "bench" not in k]
    with open(f"{out_dir}/trades.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["run", "seq", "t_ms", "symbol", "kind", "dq", "price", "cost", "equity"])
        for k in keep:
            for r in runs[k]["trades"]:
                w.writerow([k, *r])
    with open(f"{out_dir}/results.json", "w") as f:
        json.dump(out, f, indent=1, default=float)
    lines = [f"# XS_INTRADAY_SEASONALITY_4H — automatický výstup ({datetime.now(timezone.utc).isoformat()})", "",
             f"**Verdikt: {out['verdict']}** · otevřené segmenty: {', '.join(out['opened_segments']) or '—'} · "
             f"symbolů {out['n_symbols']} · přepočet max rel. odchylka {out['replay_max_rel_err']:.2e}", ""]
    for g, v in out["gates"].items():
        lines.append(f"- {g}: {'PASS' if v['pass'] else 'FAIL'} — " + ", ".join(f"{k}={v[k]}" for k in v if k != "pass"))
    lines += ["", "| běh | čistý log | hrubý/blok | náklad/blok | NW t | PF | max DD | bloky s pozicí |", "|---|---|---|---|---|---|---|---|"]
    for k, s in out["runs"].items():
        lines.append(f"| {k} | {s['net_log']:+.4f} | {s['gross_mean_block']:+.6f} | {s['cost_mean_block']:.6f} | "
                     f"{s['gross_nw_t']:+.2f} | {s['pf_daily']:.3f} | {s['max_dd']:.3f} | {s['blocks_with_position']}/{s['n_blocks']} |")
    with open(f"{out_dir}/RESULTS_auto.md", "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main(out_dir="run"):
    with open(f"{out_dir}/data_source.json") as f:
        src = json.load(f)
    p, off_grid = load_panel(f"{out_dir}/data")
    out, runs = evaluate(p, src, off_grid, out_dir)
    write(out, runs, out_dir)


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("usage: evaluate.py run")
    main()
