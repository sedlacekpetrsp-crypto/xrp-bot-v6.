"""XS_TAKER_FLOW_IMBALANCE_1D — vyhodnocení bran G0–G8 podle ZMRAZENÉHO PROTOCOL.md (6a3070f). Výhradně PAPER.

Použití: python -I research/xs_taker_flow/evaluate.py run
Čte run/data/*.csv + run/data_source.json (research/xs_taker_flow/fetch_taker.py = fetch 1a0df04 + sloupec taker_buy_quote_volume),
píše run/results.json, run/trades.csv, run/RESULTS_auto.md. Bez sítě. Segmenty se otevírají POSTUPNĚ (G1 → ladění/G0 → validace → holdout).
Struktura beze změny research/xs_abnormal_volume/evaluate.py (a25bbaf); načtení panelu, G1, DSR, PF a roky z
research/xs_intraday_seasonality/evaluate.py (1a0df04).
Volby zapsané před daty (konzervativně): G7 porovnává ×2 strategie s benchmarkem ×1; G8 regrese prostých denních výnosů
(r = E_t/E_{t-1} − 1) strategie ×2 na benchmark ×1 ze stejných dní segmentu.
"""
import csv
import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.xs_intraday_seasonality import engine as X  # noqa: E402
from research.xs_intraday_seasonality import evaluate as XE  # noqa: E402
from research.xs_taker_flow import engine as E  # noqa: E402

N_TRIALS = 478
G0_MULT, G0_T = 3.0, 2.0
MISSING_MAX = 0.01
G2_PF = 1.2
DD_RATIO = 0.6
G8_T = 1.65


def summary(res):
    eq, r = XE.daily_returns(res)
    g = np.array([b[3] for b in res["blocks"]])
    cst = np.array([b[4] for b in res["blocks"]])
    with_pos = sum(1 for b in res["blocks"] if b[6] > 0)
    turnover = sum(abs(float(t[4]) * float(t[5])) for t in res["trades"] if t[3] in ("TRADE", "FORCED"))
    return {
        "net_log": float(math.log(eq[-1] / eq[0])), "final_equity": float(eq[-1]),
        "gross_mean_day": float(g.mean()), "cost_mean_day": float(cst.mean()),
        "gross_nw_t": X.newey_west_t(g, E.NW_LAG), "pf_daily": XE.profit_factor(r), "max_dd": X.max_dd(eq),
        "sharpe_ann": float(r.mean() / r.std(ddof=1) * math.sqrt(365)) if r.std(ddof=1) > 0 else 0.0,
        "n_days": len(g), "days_with_position": with_pos, "legs": res["legs"], "missing_legs": res["missing_legs"],
        "turnover_per_day": float(turnover / max(with_pos, 1) / res["capital"]),
        "year_net_log": {str(k): v for k, v in XE.year_net(res, None).items()},
    }


def run_seg(p, tf, tables, seg, leg, mult, bench=False):
    d0, d1 = (XE.didx(x) for x in XE.SEG[seg])
    sch = X.benchmark_schedule(p, d0, d1, tables) if bench else E.strategy_schedule(p, tf, leg, d0, d1, tables)
    res = X.simulate(p, sch, mult=mult, qvol30=tables[1])
    err = X.replay(res["trades"], res["capital"])[0]
    return res, err


def evaluate(p, tb, src, off_grid):
    out = {"protocol": "research/xs_taker_flow/PROTOCOL.md (FROZEN 6a3070f)", "n_symbols": p.S,
           "n_trials_dsr": N_TRIALS, "opened_segments": [], "runs": {}, "gates": {}, "replay_max_rel_err": 0.0}
    issues = XE.g1_data(src, off_grid)
    tables = X.day_tables(p)
    tbr = E.taker_ratio(p, tb, tables[0])
    tf = E.taker_score(tbr)
    runs, legs, missing = {}, 0, 0
    L = E.LEG_MAIN

    def do(key, seg, leg, mult, bench=False):
        nonlocal legs, missing
        res, err = run_seg(p, tf, tables, seg, leg, mult, bench)
        out["replay_max_rel_err"] = max(out["replay_max_rel_err"], err)
        runs[key] = res
        out["runs"][key] = summary(res)
        if not bench:
            legs += res["legs"]
            missing += res["missing_legs"]
        return out["runs"][key]

    def check():
        share = missing / legs if legs else 0.0
        if share > MISSING_MAX:
            issues.append(f"missing legs {share:.4f} > {MISSING_MAX}")
        if out["replay_max_rel_err"] > 1e-6:
            issues.append(f"nezávislý přepočet odchylka {out['replay_max_rel_err']:.2e}")
        return share

    def verdict(v):
        out["verdict"] = v
        out["g1_issues"] = issues
        out["missing_leg_share"] = missing / legs if legs else 0.0
        return out, runs

    if issues:
        return verdict("INCONCLUSIVE")
    out["opened_segments"].append("tuning")
    t1 = do(f"tuning_LEG{L}_x1", "tuning", L, 1)
    do(f"tuning_LEG{L}_x2", "tuning", L, 2)
    g0 = t1["gross_mean_day"] >= G0_MULT * t1["cost_mean_day"] and t1["gross_nw_t"] >= G0_T
    out["gates"]["G0"] = {"pass": bool(g0), "gross_mean_day": t1["gross_mean_day"], "cost_mean_day_x1": t1["cost_mean_day"],
                          "ratio": t1["gross_mean_day"] / t1["cost_mean_day"] if t1["cost_mean_day"] > 0 else None,
                          "nw_t": t1["gross_nw_t"]}
    d0, d1 = (XE.didx(x) for x in XE.SEG["tuning"])
    inv = E.invalid_share(p, tbr, tables, d0, d1)
    out["taker_invalid_share_tuning"] = inv
    if inv > MISSING_MAX:
        issues.append(f"taker-neplatné dny {inv:.4f} > {MISSING_MAX}")
    out["info_tf_ret5_spearman_tuning"] = E.tf_ret5_spearman(p, tf, tables, d0, d1)
    tu = tbr[d0:d1 + 1]
    out["info_mean_tbr_tuning"] = float(np.nanmean(tu)) if np.isfinite(tu).any() else None
    check()
    if issues:
        return verdict("INCONCLUSIVE")
    if not g0:
        return verdict("NO-GO")
    out["opened_segments"].append("validation")
    for m in (1, 2, 3):
        do(f"validation_LEG{L}_x{m}", "validation", L, m)
    for lg in E.LEG_NEIGH:
        do(f"validation_LEG{lg}_x2", "validation", lg, 2)
    do("validation_bench_x1", "validation", L, 1, bench=True)
    out["opened_segments"].append("holdout")
    for m in (1, 2, 3):
        do(f"holdout_LEG{L}_x{m}", "holdout", L, m)
    do("holdout_bench_x1", "holdout", L, 1, bench=True)
    share = check()
    R = out["runs"]
    v2 = R[f"validation_LEG{L}_x2"]
    _, rv = XE.daily_returns(runs[f"validation_LEG{L}_x2"])
    years = {**{y: R[f"tuning_LEG{L}_x2"]["year_net_log"].get(str(y)) for y in (2021, 2022)},
             **{y: R[f"validation_LEG{L}_x2"]["year_net_log"].get(str(y)) for y in (2023, 2024)}}
    G = out["gates"]
    G["G1"] = {"pass": not issues, "missing_leg_share": share}
    G["G2"] = {"pass": v2["net_log"] > 0 and v2["pf_daily"] > G2_PF, "net_log_x2": v2["net_log"], "pf": v2["pf_daily"],
               "net_log_x3_info": R[f"validation_LEG{L}_x3"]["net_log"]}
    G["G3"] = {"pass": R[f"holdout_LEG{L}_x2"]["net_log"] > 0 and
               math.copysign(1, R[f"holdout_LEG{L}_x2"]["gross_mean_day"]) == math.copysign(1, t1["gross_mean_day"]),
               "net_log_x2": R[f"holdout_LEG{L}_x2"]["net_log"], "gross_mean_day": R[f"holdout_LEG{L}_x2"]["gross_mean_day"]}
    G["G4"] = {"dsr": XE.dsr(np.log1p(rv), n_trials=N_TRIALS)}
    G["G4"]["pass"] = G["G4"]["dsr"] >= 0.95
    G["G5"] = {"pass": sum(1 for v in years.values() if v is not None and v > 0) >= 3, "years_net_log_x2": years}
    G["G6"] = {"pass": all(R[f"validation_LEG{lg}_x2"]["net_log"] > 0 for lg in E.LEG_NEIGH),
               "net_log_x2": {lg: R[f"validation_LEG{lg}_x2"]["net_log"] for lg in E.LEG_NEIGH}}
    G["G7"] = {"pass": all(R[f"{s}_LEG{L}_x2"]["max_dd"] <= DD_RATIO * R[f"{s}_bench_x1"]["max_dd"] for s in ("validation", "holdout")),
               "dd": {s: [R[f"{s}_LEG{L}_x2"]["max_dd"], R[f"{s}_bench_x1"]["max_dd"]] for s in ("validation", "holdout")}}
    g8 = {}
    for s in ("validation", "holdout"):
        _, ys = XE.daily_returns(runs[f"{s}_LEG{L}_x2"])
        _, xb = XE.daily_returns(runs[f"{s}_bench_x1"])
        a, b, r2, t = E.alpha_regression(ys, xb, lag=E.NW_LAG)
        g8[s] = {"alpha_day": a, "beta": b, "r2": r2, "nw_t_alpha": t}
    G["G8"] = {"pass": g8["validation"]["alpha_day"] > 0 and g8["validation"]["nw_t_alpha"] >= G8_T
               and g8["holdout"]["alpha_day"] > 0, **g8}
    if issues:
        return verdict("INCONCLUSIVE")
    return verdict("GO" if all(G[k]["pass"] for k in ("G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8")) else "NO-GO")


def write(out, runs, out_dir="run"):
    keep = [k for k in runs if k.endswith(f"_LEG{E.LEG_MAIN}_x1")]
    with open(f"{out_dir}/trades.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["run", "seq", "t_ms", "symbol", "kind", "dq", "price", "cost", "equity"])
        for k in keep:
            for r in runs[k]["trades"]:
                w.writerow([k, *r])
    with open(f"{out_dir}/results.json", "w") as f:
        json.dump(out, f, indent=1, default=float)
    lines = [f"# XS_TAKER_FLOW_IMBALANCE_1D — automatický výstup ({datetime.now(timezone.utc).isoformat()})", "",
             f"**Verdikt: {out['verdict']}** · otevřené segmenty: {', '.join(out['opened_segments']) or '—'} · "
             f"symbolů {out['n_symbols']} · přepočet max rel. odchylka {out['replay_max_rel_err']:.2e}", ""]
    for g, v in out["gates"].items():
        lines.append(f"- {g}: {'PASS' if v['pass'] else 'FAIL'} — " + ", ".join(f"{k}={v[k]}" for k in v if k != "pass"))
    lines += ["", "| běh | čistý log | hrubý/den | náklad/den | NW t | PF | max DD | obrat/den | dny s pozicí | roky |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for k, s in out["runs"].items():
        yrs = " ".join(f"{y}:{v:+.3f}" for y, v in s["year_net_log"].items())
        lines.append(f"| {k} | {s['net_log']:+.4f} | {s['gross_mean_day']:+.6f} | {s['cost_mean_day']:.6f} | "
                     f"{s['gross_nw_t']:+.2f} | {s['pf_daily']:.3f} | {s['max_dd']:.3f} | {s['turnover_per_day']:.4f} | "
                     f"{s['days_with_position']}/{s['n_days']} | {yrs} |")
    with open(f"{out_dir}/RESULTS_auto.md", "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main(out_dir="run"):
    with open(f"{out_dir}/data_source.json") as f:
        src = json.load(f)
    p, off_grid = XE.load_panel(f"{out_dir}/data")
    tb = E.load_taker(f"{out_dir}/data", p)
    out, runs = evaluate(p, tb, src, off_grid)
    write(out, runs, out_dir)


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("usage: evaluate.py run")
    main()
