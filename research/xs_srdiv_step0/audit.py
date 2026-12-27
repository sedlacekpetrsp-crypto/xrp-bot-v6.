"""XS_SMART_RETAIL_DIVERGENCE_1D — krok 0 (datový / survivorship / power / překryvový audit). Výhradně PAPER, N +0.

Implementuje ZMRAZENÝ research/xs_srdiv_step0/PROTOCOL_STEP0.md. Žádné ceny od D 00:00 UTC dál, žádné výnosy ani PnL.
Síť (s3_list, fetch_zip + .CHECKSUM), PIT univerzum (`universe_pit`, DODATEK 1 XS_REALIZED_SKEW, FROZEN a5d030fa), segment,
tf5, parse_1d, daily_features, perp_ok, survivorship, turnover, day_status a pořadí jsou importované beze změny z
research/xs_rskew_step0/audit.py a research/new3_cadence_step0/audit.py (hash obou v FROZEN.sha256).
Použití (jen GitHub Actions): python -I research/xs_srdiv_step0/audit.py run|recount --outdir DIR
"""
import concurrent.futures as cf
import csv
import gzip
import hashlib
import json
import math
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.new3_cadence_step0 import audit as A  # noqa: E402  (d95d116, beze změny)
from research.xs_rskew_step0 import audit as R      # noqa: E402  (a5d030fa, beze změny)

D0, D1 = A.D0, A.D1                                   # formační dny 2020-01-01 … 2026-11-30 (metrics až od 2021-12-01)
TOP, LEG, MIN_VALID = R.TOP, R.LEG, R.MIN_VALID       # 20, 5, 16
SLOTS = 288                                           # 5min body metrics za den
MIN_SLOTS = 216                                       # ≥ 75 % platných bodů dne
WEEK = 7                                              # srovnávací okno D−8 … D−2
TIE = 1e-12
LAGS = 10
GATE_DEV, GATE_HOLD, GATE_RHO, GATE_SDEL = 300, 75, 0.5, 5
CONTROLS = ("ret1d", "ret7d", "av", "size", "tf5", "doi")
COLS = ["D", "seg", "rank", "sym", "perp", "valid", "sig", "lvl"] + list(CONTROLS) + ["n_slots"]
METRICS = "data/futures/um/daily/metrics/"
DAY_RE = re.compile(r"-metrics-(\d{4}-\d{2}-\d{2})\.zip$")
segment = A.segment


# ---------------------------------------------------------------- parsování (offline, testované)
def parse_metrics(text):
    """Denní metrics CSV → {den: {slot: (oi, top_pos_ratio, global_acct_ratio)}}; řádek s chybou/nekonečnem/≤ 0 se vynechá.
    Sloupce podle hlavičky (create_time, sum_open_interest, sum_toptrader_long_short_ratio, count_long_short_ratio)."""
    idx = {"t": 0, "oi": 2, "top": 5, "glob": 6}
    out = {}
    for line in text.splitlines():
        p = [x.strip() for x in line.split(",")]
        if not p or not p[0]:
            continue
        if "create_time" in p:
            h ={name: i for i, name in enumerate(p)}
            if {"create_time", "sum_open_interest", "sum_toptrader_long_short_ratio", "count_long_short_ratio"} <= set(h):
                idx = {"t": h["create_time"], "oi": h["sum_open_interest"], "top": h["sum_toptrader_long_short_ratio"],
                       "glob": h["count_long_short_ratio"]}
            continue
        try:
            t = datetime.fromisoformat(p[idx["t"]])
            oi, top, glob = float(p[idx["oi"]]), float(p[idx["top"]]), float(p[idx["glob"]])
        except (ValueError, IndexError):
            continue
        if t.second or t.minute % 5:
            continue
        if not all(math.isfinite(x) and x > 0 for x in (oi, top, glob)):
            continue
        out.setdefault(t.date(), {})[(t.hour * 60 + t.minute) // 5] = (oi, top, glob)
    return out


def day_value(slots):
    """(v, oi_end, n): v = průměr ln(top_pos_ratio) − ln(global_acct_ratio) přes platné body dne; oi_end = OI posledního
    platného bodu; None, pokud platných bodů < MIN_SLOTS (PROTOCOL §2)."""
    if not slots or len(slots) < MIN_SLOTS:
        return None
    ks = sorted(slots)
    v = sum(math.log(slots[k][1]) - math.log(slots[k][2]) for k in ks) / len(ks)
    return v, slots[ks[-1]][0], len(ks)


def signal(days, d):
    """sig = v(D−1) − průměr v(D−8 … D−2); lvl = v(D−1); doi = ln(OI_end(D−1)/OI_end(D−8)). Vše jeden perp.
    `days` = {den: day_value(...) nebo None}. None, pokud kterýkoli z 8 dní chybí."""
    vals = [days.get(d - timedelta(days=k)) for k in range(1, WEEK + 2)]   # D−1 … D−8
    if any(x is None for x in vals):
        return None
    base = sum(x[0] for x in vals[1:]) / WEEK
    return {"sig": vals[0][0] - base, "lvl": vals[0][0], "doi": math.log(vals[0][1] / vals[WEEK][1]), "n_slots": vals[0][2]}


def ret7d(spot, d):
    c1, c8 = spot.get(d - timedelta(days=1)), spot.get(d - timedelta(days=8))
    return math.log(c1[2] / c8[2]) if c1 and c8 and c1[2] > 0 and c8[2] > 0 else None


def pick_perp(perp1d, perps, d):
    """První perp v pořadí mapy `perp_for` (BASE, 1000BASE, …) s 1d svíčkou D−1 a quote volume > 0; jinak None."""
    y = d - timedelta(days=1)
    for p in perps:
        if (perp1d.get(p) or {}).get(y, (0.0,))[0] > 0:
            return p
    return None


def legs(rows):
    """Plán kroku 1 (jen popisně): long top-5 sig (top tradeři relativně víc long než účty), short bottom-5."""
    o = sorted(rows, key=lambda r: (-r["sig"], r["sym"]))
    return {r["sym"] for r in o[:LEG]}, {r["sym"] for r in o[-LEG:]}


# ---------------------------------------------------------------- analýza (numpy cesta)
def group(panel):
    by = {}
    for r in panel:
        by.setdefault(r["D"], []).append(r)
    status, vdays = {}, {}
    for d, rows in by.items():
        ok = [r for r in rows if r["valid"]]
        st = R.day_status(len(rows), [r["sig"] for r in ok])
        status[d] = st
        if st == "valid":
            vdays[d] = ok
    return status, vdays


def neff_numpy(vdays, key="sig"):
    import numpy as np
    ranks = {}
    for d, rows in vdays.items():
        r = A._avg_rank([x[key] for x in rows])
        n = len(rows)
        ranks[d] = {x["sym"]: (r[i] - (n + 1) / 2) / ((n - 1) / 2) for i, x in enumerate(rows)}
    rhos = []
    for k in range(1, LAGS + 1):
        a, b = [], []
        for d, m in ranks.items():
            m2 = ranks.get(d + timedelta(days=k))
            if m2 is None:
                continue
            for s, v in m.items():
                if s in m2:
                    a.append(v)
                    b.append(m2[s])
        rhos.append(float(np.corrcoef(a, b)[0, 1]) if len(a) > 2 else 0.0)
    acc = 0.0
    for v in rhos:
        if v <= 0:
            break
        acc += v
    n = len(vdays)
    return {"rho_lags": rhos, "neff": min(n, n / (1 + 2 * acc)) if n else 0.0}


def analyze(panel, surv):
    status, vdays = group(panel)
    res = {"segments": {}, "rho_mean": {}, "rho_mean_dev": {}, "rho_abs_mean_dev": {}, "rho_share_ge05_dev": {},
           "rho_days": {}}
    for seg in ("dev", "hold"):
        sd = {d: s for d, s in status.items() if segment(d) == seg}
        cnt = {}
        for s in sd.values():
            cnt[s] = cnt.get(s, 0) + 1
        vd = {d: rows for d, rows in vdays.items() if segment(d) == seg}
        ne = neff_numpy(vd)
        res["segments"][seg] = {"days": len(sd), "status": cnt, "eligible_days": len(vd), "neff": ne["neff"],
                                "rho_lags": ne["rho_lags"], "neff_lvl_descriptive": neff_numpy(vd, "lvl")["neff"],
                                "first_eligible": str(min(vd)) if vd else None,
                                "mean_members_eligible": (sum(len(r) for r in vd.values()) / len(vd)) if vd else None}
    for key in CONTROLS + ("lvl",):
        vals, dev = [], []
        for d, rows in vdays.items():
            if any(r[key] is None for r in rows):
                continue
            v = A._spearman([r["sig"] for r in rows], [r[key] for r in rows])
            if v is not None:
                vals.append(v)
                if segment(d) == "dev":
                    dev.append(v)
        res["rho_mean"][key] = sum(vals) / len(vals) if vals else None
        res["rho_mean_dev"][key] = sum(dev) / len(dev) if dev else None
        res["rho_abs_mean_dev"][key] = sum(abs(v) for v in dev) / len(dev) if dev else None
        res["rho_share_ge05_dev"][key] = sum(abs(v) >= GATE_RHO for v in dev) / len(dev) if dev else None
        res["rho_days"][key] = len(vals)
    dead = set(surv["dead"])
    md = [r for r in panel if r["sym"] in dead]
    surv = dict(surv)
    surv["member_days_dead"] = len(md)
    surv["member_days_dead_valid"] = sum(r["valid"] for r in md)
    surv["member_days_total"] = len(panel)
    res["survivorship"] = surv
    tov, pl, la, sa = {"dev": [], "hold": []}, None, [], []
    for d in sorted(vdays):
        lo, sh = legs(vdays[d])
        if pl is not None and (d - pl[0]).days == 1:
            tov[segment(d)].append(R.turnover(pl[1], (lo, sh)))
        pl = (d, (lo, sh))
        m = {r["sym"]: r["sig"] for r in vdays[d]}
        la.append(sum(m[s] for s in lo) / LEG)
        sa.append(sum(m[s] for s in sh) / LEG)
    res["legs"] = {"mean_sig_long": sum(la) / len(la) if la else None,
                   "mean_sig_short": sum(sa) / len(sa) if sa else None,
                   "turnover_mean_dev": sum(tov["dev"]) / len(tov["dev"]) if tov["dev"] else None,
                   "turnover_mean_hold": sum(tov["hold"]) / len(tov["hold"]) if tov["hold"] else None}
    res["gate"] = gate(res)
    return res


def gate(res):
    """Pořadí bran: D2 survivorship → P1 power → P5 překryv (první selhání = verdikt)."""
    dev, hold, rm = res["segments"]["dev"]["neff"], res["segments"]["hold"]["neff"], res["rho_mean"]
    checks = {"s_del>=5": res["survivorship"]["s_del"] >= GATE_SDEL,
              "neff_dev>=300": dev >= GATE_DEV, "neff_hold>=75": hold >= GATE_HOLD}
    for k in CONTROLS:
        checks[f"|rho_{k}|<0.5"] = rm[k] is not None and abs(rm[k]) < GATE_RHO
    if not checks["s_del>=5"]:
        verdict = "BLOCKER_SURVIVORSHIP"
    elif not (checks["neff_dev>=300"] and checks["neff_hold>=75"]):
        verdict = "POWER_NO-GO"
    elif not all(checks[f"|rho_{k}|<0.5"] for k in CONTROLS):
        verdict = "OVERLAP_NO-GO"
    else:
        verdict = "GO_FREEZE_PROTOCOL"
    return {"checks": checks, "verdict": verdict}


# ---------------------------------------------------------------- nezávislý přepočet (čistý Python, bez numpy)
def recount(panel):
    by = {}
    for r in panel:
        by.setdefault(r["D"], []).append(r)
    valid = {}
    for d, rows in by.items():
        if len(rows) < TOP:
            continue
        ok = [r for r in rows if r["valid"]]
        if len(ok) < MIN_VALID:
            continue
        c = sorted((r["sig"] for r in ok), reverse=True)
        if c[4] - c[5] <= TIE or c[-6] - c[-5] <= TIE:
            continue
        valid[d] = {r["sym"]: r for r in ok}
    res = {}
    for seg in ("dev", "hold"):
        vd = {d: m for d, m in valid.items() if segment(d) == seg}
        rk = {}
        for d, m in vd.items():
            syms = sorted(m)
            n = len(syms)
            rr = A._ranks_py([m[s]["sig"] for s in syms])
            rk[d] = {s: (rr[i] - (n + 1) / 2) / ((n - 1) / 2) for i, s in enumerate(syms)}
        lags = []
        for k in range(1, LAGS + 1):
            a, b = [], []
            for d in sorted(rk):
                o = rk.get(d + timedelta(days=k))
                if o:
                    for s in sorted(rk[d]):
                        if s in o:
                            a.append(rk[d][s])
                            b.append(o[s])
            lags.append((A._pearson_py(a, b) or 0.0) if len(a) > 2 else 0.0)
        total = 0.0
        for v in lags:
            if v <= 0:
                break
            total += v
        res[seg] = {"eligible_days": len(vd), "neff": min(len(vd), len(vd) / (1 + 2 * total)) if vd else 0.0,
                    "rho_lags": lags}
    for key in CONTROLS:
        vals = []
        for m in valid.values():
            rows = list(m.values())
            if any(r[key] is None for r in rows):
                continue
            v = A._pearson_py(A._ranks_py([r["sig"] for r in rows]), A._ranks_py([r[key] for r in rows]))
            if v is not None:
                vals.append(v)
        res[f"rho_{key}"] = sum(vals) / len(vals) if vals else None
    return res


# ---------------------------------------------------------------- I/O panelu
NUM = COLS[6:]


def write_panel(path, panel):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in panel:
            w.writerow([r["D"].isoformat(), segment(r["D"]), r["rank"], r["sym"], r.get("perp") or "", int(r["valid"])]
                       + ["" if r.get(k) is None else repr(r[k]) for k in NUM])


def read_panel(path):
    out = []
    with gzip.open(path, "rt", newline="") as f:
        for row in csv.DictReader(f):
            r = {"D": date.fromisoformat(row["D"]), "rank": int(row["rank"]), "sym": row["sym"],
                 "perp": row["perp"] or None, "valid": row["valid"] == "1"}
            for k in NUM:
                r[k] = float(row[k]) if row[k] != "" else None
            out.append(r)
    return out


def build_member(d, rank, s, spot, perp1d, perps, mdays):
    """Platný člen (PROTOCOL §2): perp s 1d svíčkou D−1, metrics D−8 … D−1 (každý den ≥ 216 bodů), ret1d spočitatelný."""
    perp = pick_perp(perp1d, perps, d)
    sg = signal(mdays.get(perp, {}), d) if perp else None
    f = R.daily_features(spot, d)
    ok = sg is not None and f["ret1d"] is not None
    r = {"D": d, "rank": rank, "sym": s, "perp": perp, "valid": ok}
    r.update(sg if ok else {"sig": None, "lvl": None, "doi": None, "n_slots": None})
    r.update({"ret1d": f["ret1d"], "av": f["av"], "size": f["size"], "ret7d": ret7d(spot, d), "tf5": A.tf5(spot, d)}
             if ok else {k: None for k in ("ret1d", "av", "size", "ret7d", "tf5")})
    return r


# ---------------------------------------------------------------- běh v Actions
def _fetch_metrics(job):
    key = job
    text, src = A.fetch_zip(key)
    out = {}
    for dd, slots in parse_metrics(text).items():
        out[dd] = day_value(slots)
    return key, out, src


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    t0 = datetime.now(timezone.utc).isoformat()
    sp, _ = A.s3_list(A.SPOT)
    up, _ = A.s3_list(A.UM)
    spot_all = sorted(p[len(A.SPOT):].strip("/") for p in sp)
    perps = {p[len(A.UM):].strip("/") for p in up}
    perp_of = {s: A.perp_for(s, perps) for s in spot_all if A.eligible_spot(s)}
    perp_of = {s: p for s, p in perp_of.items() if p}
    print(f"spot {len(spot_all)}, perps {len(perps)}, kandidáti {len(perp_of)}", flush=True)
    sources = {"started": t0, "spot_listing_sha256": hashlib.sha256("\n".join(spot_all).encode()).hexdigest(),
               "um_listing_sha256": hashlib.sha256("\n".join(sorted(perps)).encode()).hexdigest(),
               "spot_listing_count": len(spot_all), "um_listing_count": len(perps),
               "perp_of": {k: list(v) for k, v in perp_of.items()}, "files": [], "metrics_listings": {}}
    perp1d, spot1d = {}, {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for perp, daily, srcs in ex.map(R._fetch_1d, [(A.UM, p) for p in sorted({p for ps in perp_of.values() for p in ps})]):
            sources["files"] += srcs
            perp1d[perp] = daily
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for sym, daily, srcs in ex.map(R._fetch_1d, [(A.SPOT, s) for s in sorted(perp_of)]):
            sources["files"] += srcs
            if daily:
                spot1d[sym] = daily
    univ, need = {}, {}
    d = D0
    while d <= D1:
        univ[d] = R.universe_pit(spot1d, perp1d, perp_of, d)
        for s in univ[d]:
            p = pick_perp(perp1d, perp_of[s], d)
            if p:
                for k in range(1, WEEK + 2):
                    need.setdefault(p, set()).add(d - timedelta(days=k))
        d += timedelta(days=1)
    ever = {s for ss in univ.values() for s in ss}

    def _list(p):
        _, keys = A.s3_list(f"{METRICS}{p}/", delimiter="")
        return p, keys

    jobs = []
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for p, keys in ex.map(_list, sorted(need)):
            sources["metrics_listings"][p] = {"count": len(keys),
                                              "sha256": hashlib.sha256("\n".join(sorted(keys)).encode()).hexdigest()}
            for k in keys:
                m = DAY_RE.search(k)
                if m and date.fromisoformat(m.group(1)) in need[p]:
                    jobs.append(k)
    print(f"symbolů v top-20 kdykoli {len(ever)}, perpů s potřebou metrics {len(need)}, metrics zipů {len(jobs)}", flush=True)
    mdays = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for i, (key, out, src) in enumerate(ex.map(_fetch_metrics, sorted(jobs))):
            p = key[len(METRICS):].split("/")[0]
            sources["files"].append(src)
            day = date.fromisoformat(DAY_RE.search(key).group(1))
            mdays.setdefault(p, {})[day] = out.get(day)        # jen body s datem souboru (ne přesah do dalšího dne)
            if i % 2000 == 0:
                print(f"metrics {i}/{len(jobs)}", flush=True)
    panel = []
    for d, syms in univ.items():
        for rank, s in enumerate(syms, 1):
            panel.append(build_member(d, rank, s, spot1d[s], perp1d, perp_of[s], mdays))
    write_panel(f"{outdir}/panel.csv.gz", panel)
    surv = R.survivorship({s: max(v) for s, v in spot1d.items() if v}, ever)
    res = analyze(read_panel(f"{outdir}/panel.csv.gz"), surv)
    res.update({"protocol": "research/xs_srdiv_step0/PROTOCOL_STEP0.md", "universe": "R.universe_pit (a5d030fa)",
                "started": t0, "finished": datetime.now(timezone.utc).isoformat(), "run_id": os.environ.get("GITHUB_RUN_ID"),
                "symbols_ever_top20": len(ever), "zips_metrics": len(jobs), "files_total": len(sources["files"]),
                "panel_sha256": hashlib.sha256(open(f"{outdir}/panel.csv.gz", "rb").read()).hexdigest(),
                "note": "Krok 0: žádné ceny po rozhodnutí (D 00:00 UTC), žádné výnosy/PnL. N +0."})
    with gzip.open(f"{outdir}/sources.json.gz", "wt") as f:
        json.dump(sources, f)
    with open(f"{outdir}/step0.json", "w") as f:
        json.dump(res, f, indent=1, ensure_ascii=False, default=str)
    print(json.dumps({k: res[k] for k in ("segments", "rho_mean", "legs", "gate")}, indent=1, default=str))


def do_recount(outdir):
    res = json.load(open(f"{outdir}/step0.json"))
    rc = recount(read_panel(f"{outdir}/panel.csv.gz"))
    cmp = {}
    for seg in ("dev", "hold"):
        cmp[f"{seg}_eligible"] = (res["segments"][seg]["eligible_days"], rc[seg]["eligible_days"])
        cmp[f"{seg}_neff"] = (res["segments"][seg]["neff"], rc[seg]["neff"])
    for k in CONTROLS:
        cmp[f"rho_{k}"] = (res["rho_mean"][k], rc[f"rho_{k}"])
    ok = all((a is None and b is None) or (a is not None and b is not None and abs(a - b) <= 1e-9)
             for a, b in cmp.values())
    out = {"compare": cmp, "match": ok, "recount": rc}
    with open(f"{outdir}/recount.json", "w") as f:
        json.dump(out, f, indent=1, default=str)
    print(json.dumps(out["compare"], default=str), "MATCH" if ok else "MISMATCH")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) != 3 or a[0] not in ("run", "recount") or a[1] != "--outdir":
        sys.exit("usage: audit.py run|recount --outdir DIR")
    if a[0] == "recount":
        do_recount(a[2])
    else:
        run(a[2])
