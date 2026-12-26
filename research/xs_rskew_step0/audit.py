"""XS_REALIZED_SKEW_1D — krok 0 (datový / survivorship / power / překryvový audit). Výhradně PAPER, N +0, žádné výnosy ani PnL.

Implementuje ZMRAZENÝ research/xs_rskew_step0/PROTOCOL_STEP0.md. Síť (s3_list, fetch_zip + .CHECKSUM), PIT univerzum,
segment, tf5 a pořadí jsou importované beze změny z research/new3_cadence_step0/audit.py (FROZEN d95d116,
SHA-256 1e223069…16021c0).
Použití (jen GitHub Actions): python -I research/xs_rskew_step0/audit.py run|recount --outdir DIR
"""
import concurrent.futures as cf
import csv
import gzip
import hashlib
import json
import math
import os
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.new3_cadence_step0 import audit as A  # noqa: E402  (d95d116, beze změny)

D0, D1 = A.D0, A.D1                                   # formační dny 2020-01-01 … 2026-11-30
M_FIRST, M_LAST = A.M_FIRST, A.M_LAST                 # spot 1d 2019-11 … 2026-11
TOP, LEG, MIN_VALID = 20, 5, 16
BARS = 288                                            # 5m svíčky dne D−1
BASE = 30
TIE = 1e-12
LAGS = 10
GATE_DEV, GATE_HOLD, GATE_RHO, GATE_SDEL = 300, 75, 0.5, 5
DELIST_CUTOFF = date(2026, 10, 31)                    # poslední spot 1d den ≤ tato mez ⇒ „ukončený“ symbol
CONTROLS = ("ret1d", "rvol", "av", "size", "tf5")
COLS = ["D", "seg", "rank", "sym", "valid", "rsk", "ret1d", "rvol", "av", "size", "tf5", "rkurt"]
FIVE_MIN = 300_000
segment = A.segment


# ---------------------------------------------------------------- parsování (offline, testované)
def parse_1d(text):
    """Spot/UM 1d CSV → {date: (quote_volume, taker_buy_quote, close)} (pořadí kvůli A.universe / A.tf5)."""
    out = {}
    for line in text.splitlines():
        p = line.split(",")
        if len(p) < 11 or not p[0].strip().isdigit():
            continue
        out[A.day_of(A.ts_ms(p[0]))] = (float(p[7]), float(p[10]), float(p[4]))
    return out


def parse_5m(text, days):
    """Spot 5m CSV → {den: {index svíčky 0..287: (open, close)}} jen pro dny v `days`."""
    out = {}
    for line in text.splitlines():
        i = line.find(",")
        head = line[:i]
        if i <= 0 or not head.isdigit():
            continue
        ms = A.ts_ms(head)
        d = A.day_of(ms)
        if d not in days:
            continue
        p = line.split(",")
        out.setdefault(d, {})[(ms % A.DAY_MS) // FIVE_MIN] = (float(p[1]), float(p[4]))
    return out


def realized_moments(bars):
    """(rsk, rvol, rkurt) z 288 log výnosů ln(C/O) 5m svíček; None = neplatné (PROTOCOL §2)."""
    if bars is None or len(bars) != BARS or any(k not in bars for k in range(BARS)):
        return None
    r = []
    for k in range(BARS):
        o, c = bars[k]
        if not (math.isfinite(o) and math.isfinite(c)) or o <= 0 or c <= 0:
            return None
        r.append(math.log(c / o))
    s2 = sum(x * x for x in r)
    if not s2 > 0:
        return None
    s3 = sum(x ** 3 for x in r)
    s4 = sum(x ** 4 for x in r)
    return math.sqrt(BARS) * s3 / s2 ** 1.5, math.sqrt(s2), BARS * s4 / s2 ** 2


def daily_features(spot, d):
    """Kontroly z 1d: ret1d, av, size; None u složky, která nejde spočítat (člen ale může být platný)."""
    c1, c2 = spot.get(d - timedelta(days=1)), spot.get(d - timedelta(days=2))
    ret1d = math.log(c1[2] / c2[2]) if c1 and c2 and c1[2] > 0 and c2[2] > 0 else None
    rows = [spot.get(d - timedelta(days=k)) for k in range(1, BASE + 2)]       # D−1 … D−31
    av = size = None
    if all(v is not None and v[0] > 0 for v in rows):
        av = math.log(rows[0][0] / (sum(v[0] for v in rows[1:]) / BASE))
        size = math.log(sum(v[0] for v in rows[:BASE]))
    return {"ret1d": ret1d, "av": av, "size": size}


def perp_ok(perp1d, perps, d):
    """Denní obchodovatelnost: některý odpovídající perp má 1d svíčku D−1 s quote volume > 0."""
    y = d - timedelta(days=1)
    return any((perp1d.get(p) or {}).get(y, (0.0,))[0] > 0 for p in perps)


def universe_pit(spot1d, perp1d, perp_of, d):
    """DODATEK 1 (Dot PR #176 MAJOR): top-20 spot podle Σ quote volume D−30 … D−1 (30 přítomných dní) jen z kandidátů,
    jejichž některý perp má 1d svíčku D−1 s quote volume > 0 — filtr PŘED pořadím, bez budoucích měsíců/spanu archivu."""
    cand = []
    for sym, daily in spot1d.items():
        if not perp_ok(perp1d, perp_of.get(sym, ()), d):
            continue
        tot = 0.0
        for k in range(1, A.TURN_DAYS + 1):
            v = daily.get(d - timedelta(days=k))
            if v is None:
                break
            tot += v[0]
        else:
            cand.append((-tot, sym))
    cand.sort()
    return [s for _, s in cand[:TOP]]


def turnover(prev, cur):
    """Σ|w_D − w_{D−1}| při vahách +1/(2·LEG) long, −1/(2·LEG) short (gross 1); změna strany se počítá 2×."""
    w0 = {s: 1 / (2 * LEG) for s in prev[0]} | {s: -1 / (2 * LEG) for s in prev[1]}
    w1 = {s: 1 / (2 * LEG) for s in cur[0]} | {s: -1 / (2 * LEG) for s in cur[1]}
    return sum(abs(w1.get(s, 0.0) - w0.get(s, 0.0)) for s in set(w0) | set(w1))


def day_status(n_univ, vals):
    if n_univ < TOP:
        return "univ_lt20"
    if len(vals) < MIN_VALID:
        return "incomplete"
    s = sorted(vals, reverse=True)
    if abs(s[LEG - 1] - s[LEG]) <= TIE or abs(s[-LEG] - s[-LEG - 1]) <= TIE:
        return "tie"
    return "valid"


def legs(rows):
    """Plán kroku 1 (jen popisně): short top-5 rsk, long bottom-5 rsk."""
    o = sorted(rows, key=lambda r: (-r["rsk"], r["sym"]))
    return {r["sym"] for r in o[-LEG:]}, {r["sym"] for r in o[:LEG]}


def survivorship(spot_last, ever):
    """D2: symboly v PIT univerzu aspoň 1 den, jejichž spot 1d data končí ≤ DELIST_CUTOFF (Vision je ponechává)."""
    dead = sorted(s for s in ever if spot_last.get(s) is not None and spot_last[s] <= DELIST_CUTOFF)
    return {"s_del": len(dead), "dead": dead, "ever": len(ever)}


# ---------------------------------------------------------------- analýza (numpy cesta)
def group(panel):
    by = {}
    for r in panel:
        by.setdefault(r["D"], []).append(r)
    status, vdays = {}, {}
    for d, rows in by.items():
        ok = [r for r in rows if r["valid"]]
        st = day_status(len(rows), [r["rsk"] for r in ok])
        status[d] = st
        if st == "valid":
            vdays[d] = ok
    return status, vdays


def neff_numpy(vdays):
    import numpy as np
    ranks = {}
    for d, rows in vdays.items():
        r = A._avg_rank([x["rsk"] for x in rows])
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
    res = {"segments": {}, "rho_mean": {}, "rho_mean_dev": {}, "rho_abs_mean_dev": {}, "rho_share_ge05_dev": {}, "rho_days": {}}
    for seg in ("dev", "hold"):
        sd = {d: s for d, s in status.items() if segment(d) == seg}
        cnt = {}
        for s in sd.values():
            cnt[s] = cnt.get(s, 0) + 1
        vd = {d: rows for d, rows in vdays.items() if segment(d) == seg}
        ne = neff_numpy(vd)
        res["segments"][seg] = {"days": len(sd), "status": cnt, "eligible_days": len(vd), "neff": ne["neff"],
                                "rho_lags": ne["rho_lags"],
                                "mean_members_eligible": (sum(len(r) for r in vd.values()) / len(vd)) if vd else None}
    for key in CONTROLS + ("rkurt",):
        vals, dev = [], []
        for d, rows in vdays.items():
            if any(r[key] is None for r in rows):
                continue
            v = A._spearman([r["rsk"] for r in rows], [r[key] for r in rows])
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
    la, sa, jac, prev, tov, pl = [], [], [], None, [], None
    for d in sorted(vdays):
        lo, sh = legs(vdays[d])
        if pl is not None and (d - pl[0]).days == 1:
            tov.append(turnover(pl[1], (lo, sh)))
        pl = (d, (lo, sh))
        m = {r["sym"]: r["rsk"] for r in vdays[d]}
        la.append(sum(m[s] for s in lo) / LEG)
        sa.append(sum(m[s] for s in sh) / LEG)
        cur = lo | sh
        if prev is not None and (d - prev[0]).days == 1:
            jac.append(len(cur & prev[1]) / len(cur | prev[1]))
        prev = (d, cur)
    res["legs"] = {"mean_rsk_long": sum(la) / len(la) if la else None,
                   "mean_rsk_short": sum(sa) / len(sa) if sa else None,
                   "jaccard_mean": sum(jac) / len(jac) if jac else None,
                   "turnover_mean": sum(tov) / len(tov) if tov else None}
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
        c = sorted((r["rsk"] for r in ok), reverse=True)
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
            rr = A._ranks_py([m[s]["rsk"] for s in syms])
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
            v = A._pearson_py(A._ranks_py([r["rsk"] for r in rows]), A._ranks_py([r[key] for r in rows]))
            if v is not None:
                vals.append(v)
        res[f"rho_{key}"] = sum(vals) / len(vals) if vals else None
    return res


# ---------------------------------------------------------------- I/O panelu
def write_panel(path, panel):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in panel:
            w.writerow([r["D"].isoformat(), segment(r["D"]), r["rank"], r["sym"], int(r["valid"])]
                       + ["" if r.get(k) is None else repr(r[k]) for k in COLS[5:]])


def read_panel(path):
    out = []
    with gzip.open(path, "rt", newline="") as f:
        for row in csv.DictReader(f):
            r = {"D": date.fromisoformat(row["D"]), "rank": int(row["rank"]), "sym": row["sym"],
                 "valid": row["valid"] == "1"}
            for k in COLS[5:]:
                r[k] = float(row[k]) if row[k] != "" else None
            out.append(r)
    return out


# ---------------------------------------------------------------- běh v Actions
def _fetch_1d(job):
    root, sym = job
    mk = A.month_keys(root, sym, "1d")
    daily, srcs = {}, []
    for m in A._months(M_FIRST, M_LAST):
        if m in mk:
            text, src = A.fetch_zip(mk[m])
            daily.update(parse_1d(text))
            srcs.append(src)
    return sym, daily, srcs


def _fetch_5m(job):
    key, days = job
    text, src = A.fetch_zip(key)
    return parse_5m(text, days), src


def build_member(d, rank, s, spot, perp1d, perps, bars):
    m = realized_moments(bars)
    f = daily_features(spot, d)
    ok = m is not None and f["ret1d"] is not None and perp_ok(perp1d, perps, d)
    r = {"D": d, "rank": rank, "sym": s, "valid": ok}
    r.update({"rsk": m[0], "rvol": m[1], "rkurt": m[2]} if ok else {"rsk": None, "rvol": None, "rkurt": None})
    r.update(f if ok else {k: None for k in ("ret1d", "av", "size")})
    r["tf5"] = A.tf5(spot, d) if ok else None
    return r


def run(outdir, pit=False):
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
               "perp_of": {k: list(v) for k, v in perp_of.items()}, "files": []}
    perp_info, perp1d = {}, {}
    if pit:
        with cf.ThreadPoolExecutor(A.WORKERS) as ex:
            for perp, daily, srcs in ex.map(_fetch_1d, [(A.UM, p) for p in sorted({p for ps in perp_of.values() for p in ps})]):
                sources["files"] += srcs
                perp1d[perp] = daily
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for perp, info, srcs in ([] if pit else ex.map(A._perp_span, sorted({p for ps in perp_of.values() for p in ps}))):
            sources["files"] += srcs
            if info:
                perp_info[perp] = info
    spot1d = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for sym, daily, srcs in ex.map(_fetch_1d, [(A.SPOT, s) for s in sorted(perp_of)]):
            sources["files"] += srcs
            if daily:
                spot1d[sym] = daily
    print(f"perp spany {len(perp_info)}, spot 1d {len(spot1d)}", flush=True)
    univ, need = {}, {}
    d = D0
    while d <= D1:
        univ[d] = (universe_pit(spot1d, perp1d, perp_of, d) if pit
                   else A.universe({s: v for s, v in spot1d.items()}, perp_info, perp_of, d))
        for s in univ[d]:
            need.setdefault(s, set()).add(d - timedelta(days=1))
        d += timedelta(days=1)
    ever = set(need)
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for perp, daily, srcs in ([] if pit else ex.map(_fetch_1d, [(A.UM, p) for p in sorted({p for s in ever for p in perp_of[s]})])):
            sources["files"] += srcs
            perp1d[perp] = daily
    jobs = []
    for s, ds in sorted(need.items()):
        mk = A.month_keys(A.SPOT, s, "5m")
        bym = {}
        for wd in ds:
            bym.setdefault(wd.strftime("%Y-%m"), set()).add(wd)
        for m, wds in sorted(bym.items()):
            if m in mk:
                jobs.append((mk[m], wds))
    print(f"symbolů v top-20 kdykoli {len(ever)}, perp 1d {len(perp1d)}, 5m zipů {len(jobs)}", flush=True)
    bars = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for i, (win, src) in enumerate(ex.map(_fetch_5m, jobs)):
            sym = src["url"].split("/klines/")[1].split("/")[0]
            sources["files"].append(src)
            for wd, b in win.items():
                bars[(sym, wd)] = b
            if i % 200 == 0:
                print(f"5m {i}/{len(jobs)}", flush=True)
    panel = []
    for d, syms in univ.items():
        for rank, s in enumerate(syms, 1):
            panel.append(build_member(d, rank, s, spot1d[s], perp1d, perp_of[s], bars.get((s, d - timedelta(days=1)))))
    write_panel(f"{outdir}/panel.csv.gz", panel)
    surv = survivorship({s: max(v) for s, v in spot1d.items() if v}, ever)
    res = analyze(read_panel(f"{outdir}/panel.csv.gz"), surv)
    res.update({"protocol": "research/xs_rskew_step0/PROTOCOL_STEP0.md" + (" + DODATEK 1 (PIT univerzum)" if pit else ""),
                "universe": "universe_pit (perp D−1 před pořadím)" if pit else "A.universe (FROZEN d95d116)", "started": t0,
                "finished": datetime.now(timezone.utc).isoformat(), "run_id": os.environ.get("GITHUB_RUN_ID"),
                "symbols_ever_top20": len(ever), "zips_5m": len(jobs), "files_total": len(sources["files"]),
                "panel_sha256": hashlib.sha256(open(f"{outdir}/panel.csv.gz", "rb").read()).hexdigest(),
                "note": "Krok 0: žádné ceny po rozhodnutí (D 00:00 UTC), žádné výnosy/PnL. N +0."})
    with gzip.open(f"{outdir}/sources.json.gz", "wt") as f:
        json.dump(sources, f)
    with open(f"{outdir}/step0.json", "w") as f:
        json.dump(res, f, indent=1, ensure_ascii=False, default=str)
    print(json.dumps({k: res[k] for k in ("segments", "rho_mean", "gate")}, indent=1, default=str))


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
    if len(a) != 3 or a[0] not in ("run", "run-pit", "recount") or a[1] != "--outdir":
        sys.exit("usage: audit.py run|run-pit|recount --outdir DIR")
    if a[0] == "recount":
        do_recount(a[2])
    else:
        run(a[2], pit=a[0] == "run-pit")
