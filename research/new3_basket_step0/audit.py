"""NEW3 C BASKET — krok 0: datový / power audit (PROTOCOL_STEP0.md, FROZEN před daty). Jen GitHub Actions, výhradně PAPER.

Žádné ceny po vstupu, žádné výnosy, žádné PnL. Ceny jen PŘED rozhodnutím (beta z D−31…D−1, obrat posl. hodiny / dne D−1)
pro kontrolu překryvu dle ChatGPT R1 („zamítnout při překryvu s prostým obratem ceny, betou nebo tokem bez synchronizace“).
Jen veřejné Binance Vision (bez klíčů), každý zip ověřen `.CHECKSUM`. Síťové pomocníky a PIT univerzum převzaty beze změny
z `research/new3_cadence_step0/audit.py` (FROZEN `d95d116`).
Použití:
  python -I research/new3_basket_step0/audit.py run --outdir DIR
  python -I research/new3_basket_step0/audit.py recount --outdir DIR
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
from research.new3.core import basket  # noqa: E402  (6375ba4, beze změny)
from research.new3_cadence_step0 import audit as A  # noqa: E402  (d95d116, beze změny)

D0, D1, TOP, LEG, WIN = A.D0, A.D1, A.TOP, A.LEG, A.WIN
TIE, LAGS = A.TIE, A.LAGS
GATE_DEV, GATE_HOLD, GATE_RHO = 300, 75, 0.5
BETA_DAYS = 30
W_START_MS = 23 * 60 * 60_000                          # okno 23:00–23:59 UTC dne D−1 (60 uzavřených minut)
RHO_KEYS = ("nf", "sumx", "tf5", "beta_p", "bflow", "ret1h", "ret1d")
DESC_KEYS = ("bresid",)
WORKERS = 32


# ---------------------------------------------------------------- parsování (offline, testované)
def parse_1d(text):
    """Spot 1d CSV → {date: (quote_volume, taker_buy_quote, close)} (v[0], v[1] kompatibilní s A.universe / A.tf5)."""
    out = {}
    for line in text.splitlines():
        p = line.split(",")
        if len(p) < 11 or not p[0].strip().isdigit():
            continue
        out[A.day_of(A.ts_ms(p[0]))] = (float(p[7]), float(p[10]), float(p[4]))
    return out


def parse_1m_window(text, days):
    """Spot 1m CSV → {den okna: {minuta 0..59 od 23:00: (open, close, q, tb)}} jen pro dny v `days`."""
    out = {}
    for line in text.splitlines():
        i = line.find(",")
        head = line[:i]
        if i <= 0 or not head.isdigit():
            continue
        ms = A.ts_ms(head)
        t = ms % A.DAY_MS
        if t < W_START_MS:
            continue
        d = A.day_of(ms)
        if d not in days:
            continue
        p = line.split(",")
        out.setdefault(d, {})[(t - W_START_MS) // 60_000] = (float(p[1]), float(p[4]), float(p[7]), float(p[10]))
    return out


def window(mins):
    """Platné okno člena: (x[60], Σq, Σtb, open 23:00, close 23:59) nebo None (chybí minuta, q ≤ 0, tb mimo [0, q], cena ≤ 0)."""
    if not mins:
        return None
    xs, qs, tbs = [], 0.0, 0.0
    for m in range(WIN):
        v = mins.get(m)
        if v is None:
            return None
        o, c, q, tb = v
        if not all(math.isfinite(z) for z in v) or q <= 0 or tb < 0 or tb > q * (1 + 1e-9) or o <= 0 or c <= 0:
            return None
        xs.append((2 * tb - q) / q)
        qs += q
        tbs += tb
    return xs, qs, tbs, mins[0][0], mins[WIN - 1][1]


def flow_parts(xi, others):
    """Regrese x_i(t) = a + b·m(t) + e(t) přes 60 min, m(t) = průměr x ostatních 19.
    Vrací (bflow, bresid, nsell): bflow = −b·mean_{sell} m (tržní/beta složka basket), bresid = −mean_{sell} e (reziduál po betě);
    sell = minuty s ≥ 15 z 19 ostatních prodávajících (stejně jako core.basket). Bez prodejní minuty ⇒ (None, None, 0)."""
    m = [sum(y[t] for y in others) / len(others) for t in range(WIN)]
    sell = [t for t in range(WIN) if sum(y[t] < 0 for y in others) >= 15]
    if not sell:
        return None, None, 0
    mm, mx = sum(m) / WIN, sum(xi) / WIN
    smm = sum((v - mm) ** 2 for v in m)
    b = 0.0 if smm == 0 else sum((m[t] - mm) * (xi[t] - mx) for t in range(WIN)) / smm
    a = mx - b * mm
    bflow = -b * sum(m[t] for t in sell) / len(sell)
    bresid = -sum(xi[t] - a - b * m[t] for t in sell) / len(sell)
    return bflow, bresid, len(sell)


def price_beta(spot1d, members, d):
    """β_i = cov(r_i, r_m)/var(r_m) z denních log výnosů close D−30 … D−1 (closy D−31 … D−1), r_m = průměr ostatních 19.
    Jen ceny před rozhodnutím. Chybí-li kterýkoli close kteréhokoli člena ⇒ {} (den bez β)."""
    rets = {}
    for s in members:
        cl = []
        for k in range(BETA_DAYS + 1, 0, -1):
            v = spot1d.get(s, {}).get(d - timedelta(days=k))
            if v is None or not (v[2] > 0):
                return {}
            cl.append(v[2])
        rets[s] = [math.log(cl[i + 1] / cl[i]) for i in range(BETA_DAYS)]
    out = {}
    for s in members:
        rm = [sum(rets[o][t] for o in members if o != s) / (len(members) - 1) for t in range(BETA_DAYS)]
        ri = rets[s]
        mm, mi = sum(rm) / BETA_DAYS, sum(ri) / BETA_DAYS
        v = sum((x - mm) ** 2 for x in rm)
        out[s] = None if v == 0 else sum((rm[t] - mm) * (ri[t] - mi) for t in range(BETA_DAYS)) / v
    return out


def day_rows(d, members, spot1d, windows):
    """Řádky panelu pro den D (členové v pořadí obratu). Basket a rozklad jen když všech 20 oken platných."""
    wins = {s: window(windows.get((s, d - timedelta(days=1)))) for s in members}
    full = len(members) == TOP and all(w is not None for w in wins.values())
    betas = price_beta(spot1d, members, d) if full else {}
    rows = []
    for rank, s in enumerate(members, 1):
        w = wins[s]
        r = {"D": d, "rank": rank, "sym": s, "valid": w is not None, "tf5": A.tf5(spot1d.get(s, {}), d),
             "basket": None, "nsell": 0, "sumx": None, "nf": None, "beta_p": betas.get(s), "bflow": None,
             "bresid": None, "ret1h": None, "ret1d": None}
        if w is not None:
            xs, qs, tbs, o, c = w
            r.update(sumx=sum(xs), nf=(2 * tbs - qs) / qs, ret1h=math.log(c / o))
            p1, p2 = spot1d.get(s, {}).get(d - timedelta(days=1)), spot1d.get(s, {}).get(d - timedelta(days=2))
            if p1 and p2 and p1[2] > 0 and p2[2] > 0:
                r["ret1d"] = math.log(p1[2] / p2[2])
        if full:
            others = [wins[o][0] for o in members if o != s]
            r["basket"] = basket(w[0], others)
            r["bflow"], r["bresid"], r["nsell"] = flow_parts(w[0], others)
        rows.append(r)
    return rows


# ---------------------------------------------------------------- analýza (numpy cesta)
def day_status(rows):
    """'univ_lt20' | 'incomplete' | 'no_episode' | 'partial' | 'tie' | 'valid'."""
    if len(rows) < TOP:
        return "univ_lt20"
    if not all(r["valid"] for r in rows):
        return "incomplete"
    nb = sum(r["basket"] is None for r in rows)
    if nb == TOP:
        return "no_episode"
    if nb:
        return "partial"
    s = sorted((r["basket"] for r in rows), reverse=True)
    if abs(s[LEG - 1] - s[LEG]) <= TIE or abs(s[-LEG] - s[-LEG - 1]) <= TIE:
        return "tie"
    return "valid"


def legs(rows):
    o = sorted(rows, key=lambda r: (-r["basket"], r["sym"]))
    return {r["sym"] for r in o[:LEG]}, {r["sym"] for r in o[-LEG:]}


def neff_numpy(vdays):
    import numpy as np
    ranks = {}
    for d, rows in vdays.items():
        rr = A._avg_rank([x["basket"] for x in rows])
        n = len(rows)
        ranks[d] = {x["sym"]: (rr[i] - (n + 1) / 2) / ((n - 1) / 2) for i, x in enumerate(rows)}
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
    import numpy as np
    days = A.group_days(panel)
    stats = {seg: {"calendar": 0, "univ_lt20": 0, "incomplete": 0, "no_episode": 0, "partial": 0, "tie": 0, "valid": 0}
             for seg in ("dev", "hold")}
    valid, cover = {}, {"partial_none_members": [], "partial_none_rank": [], "nsell_valid": [], "nsell_complete": [],
                        "none_is_seller_share": []}
    d = D0
    while d <= D1:
        rows = days.get(d, [])
        st = day_status(rows)
        stats[A.segment(d)]["calendar"] += 1
        stats[A.segment(d)][st] += 1
        if st in ("valid", "tie", "partial", "no_episode"):
            cover["nsell_complete"].append(max(r["nsell"] for r in rows))
        if st == "partial":
            none = [r for r in rows if r["basket"] is None]
            cover["partial_none_members"].append(len(none))
            cover["partial_none_rank"] += [r["rank"] for r in none]
        if st == "valid":
            valid[d] = rows
            cover["nsell_valid"].append(float(np.mean([r["nsell"] for r in rows])))
        d += timedelta(days=1)
    rho = {k: [] for k in RHO_KEYS + DESC_KEYS}
    side = {"long": {k: [] for k in ("nsell", "beta_p", "nf")}, "short": {k: [] for k in ("nsell", "beta_p", "nf")}}
    for d, rows in valid.items():
        b = [r["basket"] for r in rows]
        for k in rho:
            if all(r[k] is not None for r in rows):
                v = A._spearman(b, [r[k] for r in rows])
                if v is not None:
                    rho[k].append(v)
        lg, sh = legs(rows)
        for name, ss in (("long", lg), ("short", sh)):
            for k in side[name]:
                vals = [r[k] for r in rows if r["sym"] in ss and r[k] is not None]
                if vals:
                    side[name][k].append(float(np.mean(vals)))
    out = {"segments": stats}
    for seg in ("dev", "hold"):
        out["segments"][seg].update(neff_numpy({d: r for d, r in valid.items() if A.segment(d) == seg}))
    out["rho_mean"] = {k: (float(np.mean(v)) if v else None) for k, v in rho.items()}
    out["rho_days"] = {k: len(v) for k, v in rho.items()}
    out["legs_side_mean"] = {n: {k: (float(np.mean(v)) if v else None) for k, v in m.items()} for n, m in side.items()}
    nc = np.asarray(cover["nsell_complete"] or [0])
    out["coverage"] = {
        "complete_days": len(cover["nsell_complete"]),
        "max_sell_minutes_q": {str(q): float(np.quantile(nc, q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)},
        "partial_days": len(cover["partial_none_members"]),
        "partial_none_members_mean": float(np.mean(cover["partial_none_members"])) if cover["partial_none_members"] else None,
        "partial_none_turnover_rank_mean": float(np.mean(cover["partial_none_rank"])) if cover["partial_none_rank"] else None,
        "valid_mean_sell_minutes": float(np.mean(cover["nsell_valid"])) if cover["nsell_valid"] else None,
    }
    out["jaccard_consecutive"] = jaccard(valid)
    allb = np.asarray([r["basket"] for rows in valid.values() for r in rows] or [0.0])
    out["score_dist"] = {"n": int(allb.size), "q": {str(q): float(np.quantile(allb, q)) for q in (0.01, 0.25, 0.5, 0.75, 0.99)}}
    out["gate"] = gate(out)
    return out


def jaccard(valid):
    o = {"long": [], "short": []}
    for d, rows in valid.items():
        nxt = valid.get(d + timedelta(days=1))
        if nxt is None:
            continue
        l0, s0 = legs(rows)
        l1, s1 = legs(nxt)
        o["long"].append(len(l0 & l1) / len(l0 | l1))
        o["short"].append(len(s0 & s1) / len(s0 | s1))
    return {k: (sum(v) / len(v) if v else None) for k, v in o.items()} | {"pairs": len(o["long"])}


def gate(res):
    dev, hold, rm = res["segments"]["dev"]["neff"], res["segments"]["hold"]["neff"], res["rho_mean"]
    checks = {"neff_dev>=300": dev >= GATE_DEV, "neff_hold>=75": hold >= GATE_HOLD}
    for k in RHO_KEYS:
        checks[f"|rho_{k}|<0.5"] = rm[k] is not None and abs(rm[k]) < GATE_RHO
    return {"checks": checks, "verdict": "GO_FREEZE_PROTOCOL" if all(checks.values()) else "NO-GO"}


# ---------------------------------------------------------------- nezávislý přepočet (čistý Python)
def recount(panel):
    by = {}
    for r in panel:
        by.setdefault(r["D"], {})[r["sym"]] = r
    valid = {}
    for d, m in by.items():
        if len(m) != TOP or not all(r["valid"] and r["basket"] is not None for r in m.values()):
            continue
        c = sorted((r["basket"] for r in m.values()), reverse=True)
        if c[4] - c[5] <= TIE or c[14] - c[15] <= TIE:
            continue
        valid[d] = m
    res = {}
    for seg in ("dev", "hold"):
        vd = {d: m for d, m in valid.items() if A.segment(d) == seg}
        rk = {}
        for d, m in vd.items():
            syms = sorted(m)
            rr = A._ranks_py([m[s]["basket"] for s in syms])
            rk[d] = {s: (rr[i] - 10.5) / 9.5 for i, s in enumerate(syms)}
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
        res[seg] = {"valid": len(vd), "neff": min(len(vd), len(vd) / (1 + 2 * total)) if vd else 0.0}
    for key in RHO_KEYS:
        vals = []
        for m in valid.values():
            rows = list(m.values())
            if any(r[key] is None for r in rows):
                continue
            v = A._pearson_py(A._ranks_py([r["basket"] for r in rows]), A._ranks_py([r[key] for r in rows]))
            if v is not None:
                vals.append(v)
        res[f"rho_{key}"] = sum(vals) / len(vals) if vals else None
    return res


# ---------------------------------------------------------------- I/O panelu
COLS = ["D", "seg", "rank", "sym", "valid", "nsell", "basket", "sumx", "nf", "tf5", "beta_p", "bflow", "bresid",
        "ret1h", "ret1d"]


def write_panel(path, panel):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in panel:
            w.writerow([r["D"].isoformat(), A.segment(r["D"]), r["rank"], r["sym"], int(r["valid"]), r["nsell"]]
                       + ["" if r[k] is None else repr(r[k]) for k in COLS[6:]])


def read_panel(path):
    out = []
    with gzip.open(path, "rt", newline="") as f:
        for row in csv.DictReader(f):
            r = {"D": date.fromisoformat(row["D"]), "rank": int(row["rank"]), "sym": row["sym"],
                 "valid": row["valid"] == "1", "nsell": int(row["nsell"])}
            for k in COLS[6:]:
                r[k] = float(row[k]) if row[k] != "" else None
            out.append(r)
    return out


# ---------------------------------------------------------------- běh v Actions
def _spot_1d(sym):
    mk = A.month_keys(A.SPOT, sym, "1d")
    daily, srcs = {}, []
    for m in A._months(A.M_FIRST, A.M_LAST):
        if m in mk:
            text, src = A.fetch_zip(mk[m])
            daily.update(parse_1d(text))
            srcs.append(src)
    return sym, daily, srcs


def _spot_1m(job):
    key, days = job
    text, src = A.fetch_zip(key)
    return parse_1m_window(text, days), src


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
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for perp, info, srcs in ex.map(A._perp_span, sorted({p for ps in perp_of.values() for p in ps})):
            sources["files"] += srcs
            if info:
                perp_info[perp] = info
    spot1d = {}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for sym, daily, srcs in ex.map(_spot_1d, sorted(perp_of)):
            sources["files"] += srcs
            if daily:
                spot1d[sym] = daily
    univ, need = {}, {}
    d = D0
    while d <= D1:
        univ[d] = A.universe(spot1d, perp_info, perp_of, d)
        for s in univ[d]:
            need.setdefault(s, set()).add(d - timedelta(days=1))
        d += timedelta(days=1)
    jobs = []
    for s, ds in sorted(need.items()):
        mk = A.month_keys(A.SPOT, s, "1m")
        bym = {}
        for wd in ds:
            bym.setdefault(wd.strftime("%Y-%m"), set()).add(wd)
        for m, wds in sorted(bym.items()):
            if m in mk:
                jobs.append((mk[m], wds))
    print(f"symbolů v top-20 kdykoli {len(need)}, 1m zipů {len(jobs)}", flush=True)
    windows = {}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for i, (win, src) in enumerate(ex.map(_spot_1m, jobs)):
            sym = src["url"].split("/klines/")[1].split("/")[0]
            sources["files"].append(src)
            for wd, mins in win.items():
                windows[(sym, wd)] = mins
            if i % 200 == 0:
                print(f"1m {i}/{len(jobs)}", flush=True)
    panel = []
    for d, syms in univ.items():
        panel += day_rows(d, syms, spot1d, windows)
    write_panel(f"{outdir}/panel.csv.gz", panel)
    res = analyze(read_panel(f"{outdir}/panel.csv.gz"))
    res.update({"protocol": "research/new3_basket_step0/PROTOCOL_STEP0.md", "started": t0,
                "finished": datetime.now(timezone.utc).isoformat(), "run_id": os.environ.get("GITHUB_RUN_ID"),
                "symbols_ever_top20": len(need), "zips_1m": len(jobs), "files_total": len(sources["files"]),
                "panel_sha256": hashlib.sha256(open(f"{outdir}/panel.csv.gz", "rb").read()).hexdigest(),
                "note": "Krok 0: žádné ceny po vstupu, žádné výnosy/PnL. N +0."})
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
    for k in RHO_KEYS:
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
