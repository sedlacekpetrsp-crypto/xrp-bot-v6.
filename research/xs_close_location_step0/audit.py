"""XS_CLOSE_LOCATION_1D — krok 0 (datový / power / překryvový audit). Výhradně PAPER, N +0, žádné výnosy ani PnL.

Implementuje ZMRAZENÝ research/xs_close_location_step0/PROTOCOL_STEP0.md. Síť, PIT univerzum, segment, tf5 a pořadí jsou
importované beze změny z research/new3_cadence_step0/audit.py (FROZEN d95d116).
Použití (jen GitHub Actions): python -I research/xs_close_location_step0/audit.py run|recount --outdir DIR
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

D0, D1 = A.D0, A.D1
M_FIRST, M_LAST = A.M_FIRST, A.M_LAST
TOP, LEG, MIN_VALID = 20, 5, 16
BASE = 30
TIE = 1e-12
RANGE_MIN = 1e-9                                       # relativní rozpětí (H−L)/C pod touto mezí ⇒ člen neplatný
LAGS = 10
GATE_DEV, GATE_HOLD, GATE_RHO = 300, 75, 0.5
CONTROLS = ("ret1d", "tf1", "tf5", "av", "size", "rng")
COLS = ["D", "seg", "rank", "sym", "valid", "clv", "ret1d", "tf1", "tf5", "av", "size", "rng"]
segment = A.segment


# ---------------------------------------------------------------- parsování (offline, testované)
def parse_1d(text):
    """Spot 1d CSV → {date: (quote_volume, taker_buy_quote, n_trades, close, high, low)}.

    První čtyři pole ve stejném pořadí jako XS_TRADE_SIZE (A.universe čte v[0], A.tf5 v[0], v[1])."""
    out = {}
    for line in text.splitlines():
        p = line.split(",")
        if len(p) < 11 or not p[0].strip().isdigit():
            continue
        out[A.day_of(A.ts_ms(p[0]))] = (float(p[7]), float(p[10]), float(p[8]), float(p[4]), float(p[2]), float(p[3]))
    return out


def member_features(daily, d):
    """Příznaky člena v den D z dní D−31 … D−1; None = neplatný (PROTOCOL §2)."""
    rows = []
    for k in range(1, BASE + 2):                       # k = 1 … 31
        v = daily.get(d - timedelta(days=k))
        if v is None or not (v[0] > 0):
            return None
        rows.append(v)
    qv1, tb1, _, c1, h1, l1 = rows[0]
    c2 = rows[1][3]
    if not (c1 > 0 and c2 > 0 and l1 > 0 and h1 >= c1 >= l1):
        return None
    if (h1 - l1) / c1 <= RANGE_MIN:
        return None
    sq = sum(r[0] for r in rows[1:])                  # D−31 … D−2
    sq30 = sum(r[0] for r in rows[:BASE])             # D−30 … D−1
    return {"clv": (2 * c1 - h1 - l1) / (h1 - l1),
            "ret1d": math.log(c1 / c2),
            "tf1": tb1 / qv1 - 0.5,
            "av": math.log(qv1 / (sq / BASE)),
            "size": math.log(sq30),
            "rng": math.log(h1 / l1)}


def day_status(n_univ, vals):
    """Stav dne podle §3; vals = clv platných členů."""
    if n_univ < TOP:
        return "univ_lt20"
    if len(vals) < MIN_VALID:
        return "incomplete"
    s = sorted(vals, reverse=True)
    if abs(s[LEG - 1] - s[LEG]) <= TIE or abs(s[-LEG] - s[-LEG - 1]) <= TIE:
        return "tie"
    return "valid"


def legs(rows):
    o = sorted(rows, key=lambda r: (-r["clv"], r["sym"]))
    return {r["sym"] for r in o[:LEG]}, {r["sym"] for r in o[-LEG:]}


# ---------------------------------------------------------------- analýza (numpy cesta)
def group(panel):
    by = {}
    for r in panel:
        by.setdefault(r["D"], []).append(r)
    status, vdays = {}, {}
    for d, rows in by.items():
        ok = [r for r in rows if r["valid"]]
        st = day_status(len(rows), [r["clv"] for r in ok])
        status[d] = st
        if st == "valid":
            vdays[d] = ok
    return status, vdays


def neff_numpy(vdays):
    import numpy as np
    ranks = {}
    for d, rows in vdays.items():
        r = A._avg_rank([x["clv"] for x in rows])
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


def analyze(panel):
    status, vdays = group(panel)
    res = {"segments": {}, "rho_mean": {}, "rho_days": {}}
    for seg in ("dev", "hold"):
        sd = {d: s for d, s in status.items() if segment(d) == seg}
        cnt = {}
        for s in sd.values():
            cnt[s] = cnt.get(s, 0) + 1
        vd = {d: rows for d, rows in vdays.items() if segment(d) == seg}
        ne = neff_numpy(vd)
        res["segments"][seg] = {"days": len(sd), "status": cnt, "valid": len(vd), "neff": ne["neff"],
                                "rho_lags": ne["rho_lags"],
                                "mean_members_valid": (sum(len(r) for r in vd.values()) / len(vd)) if vd else None}
    for key in CONTROLS:
        vals = []
        for rows in vdays.values():
            if any(r[key] is None for r in rows):
                continue
            v = A._spearman([r["clv"] for r in rows], [r[key] for r in rows])
            if v is not None:
                vals.append(v)
        res["rho_mean"][key] = sum(vals) / len(vals) if vals else None
        res["rho_days"][key] = len(vals)
    la, sa, jac, prev = [], [], [], None
    for d in sorted(vdays):
        lo, sh = legs(vdays[d])
        m = {r["sym"]: r["clv"] for r in vdays[d]}
        la.append(sum(m[s] for s in lo) / LEG)
        sa.append(sum(m[s] for s in sh) / LEG)
        cur = lo | sh
        if prev is not None and (d - prev[0]).days == 1:
            jac.append(len(cur & prev[1]) / len(cur | prev[1]))
        prev = (d, cur)
    res["legs"] = {"mean_clv_long": sum(la) / len(la) if la else None,
                   "mean_clv_short": sum(sa) / len(sa) if sa else None,
                   "jaccard_mean": sum(jac) / len(jac) if jac else None}
    res["gate"] = gate(res)
    return res


def gate(res):
    dev, hold, rm = res["segments"]["dev"]["neff"], res["segments"]["hold"]["neff"], res["rho_mean"]
    checks = {"neff_dev>=300": dev >= GATE_DEV, "neff_hold>=75": hold >= GATE_HOLD}
    for k in CONTROLS:
        checks[f"|rho_{k}|<0.5"] = rm[k] is not None and abs(rm[k]) < GATE_RHO
    return {"checks": checks, "verdict": "GO_FREEZE_PROTOCOL" if all(checks.values()) else "NO-GO"}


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
        c = sorted((r["clv"] for r in ok), reverse=True)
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
            rr = A._ranks_py([m[s]["clv"] for s in syms])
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
        res[seg] = {"valid": len(vd), "neff": min(len(vd), len(vd) / (1 + 2 * total)) if vd else 0.0, "rho_lags": lags}
    for key in CONTROLS:
        vals = []
        for m in valid.values():
            rows = list(m.values())
            if any(r[key] is None for r in rows):
                continue
            v = A._pearson_py(A._ranks_py([r["clv"] for r in rows]), A._ranks_py([r[key] for r in rows]))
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
def _spot_1d(sym):
    mk = A.month_keys(A.SPOT, sym, "1d")
    daily, srcs = {}, []
    for m in A._months(M_FIRST, M_LAST):
        if m in mk:
            text, src = A.fetch_zip(mk[m])
            daily.update(parse_1d(text))
            srcs.append(src)
    return sym, daily, srcs


def build_panel(spot1d, perp_info, perp_of):
    panel = []
    d = D0
    while d <= D1:
        for rank, s in enumerate(A.universe(spot1d, perp_info, perp_of, d), 1):
            f = member_features(spot1d[s], d)
            r = {"D": d, "rank": rank, "sym": s, "valid": f is not None}
            r.update(f or {k: None for k in COLS[5:]})
            r["tf5"] = A.tf5(spot1d[s], d) if f is not None else None
            panel.append(r)
        d += timedelta(days=1)
    return panel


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
               "perp_of": {k: list(v) for k, v in perp_of.items()}, "files": []}
    perp_info = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for perp, info, srcs in ex.map(A._perp_span, sorted({p for ps in perp_of.values() for p in ps})):
            sources["files"] += srcs
            if info:
                perp_info[perp] = info
    spot1d = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for sym, daily, srcs in ex.map(_spot_1d, sorted(perp_of)):
            sources["files"] += srcs
            if daily:
                spot1d[sym] = daily
    print(f"perp spany {len(perp_info)}, spot 1d {len(spot1d)}", flush=True)
    panel = build_panel(spot1d, perp_info, perp_of)
    write_panel(f"{outdir}/panel.csv.gz", panel)
    res = analyze(read_panel(f"{outdir}/panel.csv.gz"))
    res.update({"protocol": "research/xs_close_location_step0/PROTOCOL_STEP0.md", "started": t0,
                "finished": datetime.now(timezone.utc).isoformat(), "run_id": os.environ.get("GITHUB_RUN_ID"),
                "symbols_ever_top20": len({r["sym"] for r in panel}), "files_total": len(sources["files"]),
                "panel_sha256": hashlib.sha256(open(f"{outdir}/panel.csv.gz", "rb").read()).hexdigest(),
                "note": "Krok 0: žádné ceny po rozhodnutí, žádné výnosy/PnL. N +0."})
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
        cmp[f"{seg}_valid"] = (res["segments"][seg]["valid"], rc[seg]["valid"])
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
    (run if a[0] == "run" else do_recount)(a[2])
