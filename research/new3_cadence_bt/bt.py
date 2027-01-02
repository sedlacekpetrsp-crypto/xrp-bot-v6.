"""NEW3 A CADENCE_5M_1D — PAPER backtest dle research/new3_cadence_bt/PROTOCOL.md (FROZEN před stažením cen). Jen Actions.

Výhradně PAPER, žádné objednávky, žádné klíče. Jen veřejné Binance Vision, každý zip ověřen `.CHECKSUM` (audit.fetch_zip).
Použití:
  python -I research/new3_cadence_bt/bt.py run --outdir DIR      # stažení + simulace + brány
  python -I research/new3_cadence_bt/bt.py recount --outdir DIR  # nezávislý přepočet denní řady z trades.csv.gz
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
from statistics import NormalDist

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.new3.core import _score, cadence  # noqa: E402  (6375ba4, beze změny)
from research.new3_cadence_step0 import audit as A  # noqa: E402  (d95d116, beze změny)

D0, D1 = date(2020, 1, 1), date(2026, 11, 29)
SEGS = (("lad", date(2020, 1, 1), date(2022, 12, 31)), ("val", date(2023, 1, 1), date(2025, 7, 13)),
        ("hold", date(2025, 7, 14), date(2026, 11, 29)))
TOP, LEG, RELAX_MIN, TIE = 20, 5, 15, 1e-12
W = 0.1                                  # váha nohy
SIDE_COST = 0.00115                      # 9,5 bp fee + 2 bp skluz
DAY_COST = 2 * SIDE_COST                 # round-trip na hrubou expozici 1
FUND_FALLBACK = 0.0003                   # 0,01 % × 3 jako náklad
ENTRY_MS = 5 * 60_000                    # 00:05 UTC
DAY_MS = A.DAY_MS
NW_LAG, SR_VAR_ANN, N_TRIALS = 5, 0.5, 482
FR = "data/futures/um/monthly/fundingRate/"
POWER = {"lad": 150, "val": 300, "hold": 75}


def seg_of(d):
    for name, a, b in SEGS:
        if a <= d <= b:
            return name
    return None


# ---------------------------------------------------------------- příznaky člena
def member_scores(mins):
    """Spot okno 23:00–23:59 → cad, S4, S5, S6, nf; None = neplatný člen (audit.window_x beze změny)."""
    w = A.window_x(mins or {}, 0)
    if w is None:
        return None
    xs, q, tb = w
    return {"cad": cadence(xs), "s4": _score(xs, 4), "s5": _score(xs, 5), "s6": _score(xs, 6), "nf": (2 * tb - q) / q}


# ---------------------------------------------------------------- výběr noh (PROTOCOL §1)
def _side(rows, key, desc):
    o = sorted(rows, key=lambda r: ((-r[key] if desc else r[key]), r["sym"]))
    if len(o) < LEG:
        return None, "few"
    if len(o) > LEG and abs(o[LEG - 1][key] - o[LEG][key]) <= TIE:
        return None, "tie"
    return o[:LEG], None


def select(rows, rule="strict", key="cad", sign_filter=True):
    """rows: členové U(D) (dict sym, valid, cad, s5, …, entry). → (longs, shorts, důvod)."""
    if len(rows) < TOP:
        return None, None, "univ_lt20"
    valid = [r for r in rows if r["valid"]]
    if len(valid) < (TOP if rule == "strict" else RELAX_MIN):
        return None, None, "incomplete"
    cand = [r for r in valid if r.get("entry") is not None]
    if sign_filter:
        lc = [r for r in cand if r[key] > 0 and r["s5"] > 0]
        sc = [r for r in cand if r[key] < 0 and r["s5"] < 0]
    else:
        if len(cand) < 2 * LEG:
            return None, None, "few"
        lc = sc = cand
    lo, why = _side(lc, key, True)
    if lo is None:
        return None, None, why
    sh, why = _side(sc, key, False)
    if sh is None:
        return None, None, why
    if {r["sym"] for r in lo} & {r["sym"] for r in sh}:
        return None, None, "overlap"
    return lo, sh, None


# ---------------------------------------------------------------- perp ceny a funding (offline, testované)
def parse_5m(text):
    """UM 5m CSV → {den: {"x": open v 00:05 nebo None, "fa": (t, open) první ≥ 00:05, "f0": (t, open) první, "lc": (t, close)}}."""
    out = {}
    for line in text.splitlines():
        p = line.split(",")
        if len(p) < 5 or not p[0].strip().isdigit():
            continue
        ms = A.ts_ms(p[0])
        o, c = float(p[1]), float(p[4])
        d = A.day_of(ms)
        t = ms % DAY_MS
        e = out.setdefault(d, {"x": None, "fa": None, "f0": None, "lc": None})
        if math.isfinite(o) and o > 0:
            if t == ENTRY_MS:
                e["x"] = o
            if t >= ENTRY_MS and (e["fa"] is None or t < e["fa"][0]):
                e["fa"] = (t, o)
            if e["f0"] is None or t < e["f0"][0]:
                e["f0"] = (t, o)
        if math.isfinite(c) and c > 0 and (e["lc"] is None or t > e["lc"][0]):
            e["lc"] = (t, c)
    return out


def resolve_exit(px, d_exit, max_days=31):
    """(cena, příznak) výstupu v d_exit 00:05: exact → 'ok'; první open ≥ → 'forced'; jinak poslední close → 'unresolved'."""
    e = px.get(d_exit)
    if e and e["x"] is not None:
        return e["x"], "ok"
    if e and e["fa"] is not None:
        return e["fa"][1], "forced"
    for k in range(1, max_days + 1):
        n = px.get(d_exit + timedelta(days=k))
        if n and n["f0"] is not None:
            return n["f0"][1], "forced"
    for k in range(0, max_days + 1):
        b = px.get(d_exit - timedelta(days=k))
        if b and b["lc"] is not None:
            return b["lc"][1], "unresolved"
    return None, "unresolved"


def parse_funding(text):
    out = []
    for line in text.splitlines():
        p = line.split(",")
        if len(p) < 2 or not p[0].strip().isdigit():
            continue
        out.append((A.ts_ms(p[0]), float(p[-1])))
    return out


def funding_sum(events, months_have, t_in, t_out):
    """Σ sazeb v (t_in, t_out]; None = chybí měsíční soubor ⇒ fallback."""
    m_in = A.day_of(t_in).strftime("%Y-%m")
    m_out = A.day_of(t_out).strftime("%Y-%m")
    if m_in not in months_have or m_out not in months_have:
        return None
    return sum(r for t, r in events if t_in < t <= t_out)


# ---------------------------------------------------------------- denní PnL
def leg_pnl(r, side):
    """Příspěvek nohy: hrubě ±W·ret, funding (long platí, short přijímá), fallback = náklad bez ohledu na stranu."""
    g = W * r["ret"] * (1 if side == "L" else -1)
    if r["fund"] is None:
        f = -W * FUND_FALLBACK
    else:
        f = -W * r["fund"] * (1 if side == "L" else -1)
    return g, f


def day_pnl(longs, shorts):
    g = f = 0.0
    for r in longs:
        a, b = leg_pnl(r, "L")
        g, f = g + a, f + b
    for r in shorts:
        a, b = leg_pnl(r, "S")
        g, f = g + a, f + b
    return {"gross": g, "fund": f, **{f"net{k}": g - k * DAY_COST + f for k in (1, 2, 3)}}


# ---------------------------------------------------------------- statistiky (kopie xs_intraday_seasonality `1a0df04`)
def newey_west_t(x, lag=NW_LAG):
    n = len(x)
    if n < 3:
        return 0.0
    m = sum(x) / n
    e = [v - m for v in x]
    s = sum(v * v for v in e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * sum(e[i] * e[i - k] for i in range(k, n)) / n
    return m / math.sqrt(s / n) if s > 0 else 0.0


def dsr(r, n_trials=N_TRIALS, sr_var_ann=SR_VAR_ANN):
    nd = NormalDist()
    T = len(r)
    if T < 3:
        return 0.0
    m = sum(r) / T
    sd = math.sqrt(sum((v - m) ** 2 for v in r) / (T - 1))
    if sd == 0:
        return 0.0
    sr = m / sd
    z = [(v - m) / sd for v in r]
    skew, kurt = sum(v ** 3 for v in z) / T, sum(v ** 4 for v in z) / T
    g = 0.5772156649
    sr0 = math.sqrt(sr_var_ann / 365) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials) + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr * sr, 1e-12))
    return nd.cdf((sr - sr0) * math.sqrt(T - 1) / den)


def profit_factor(r):
    pos, neg = sum(v for v in r if v > 0), -sum(v for v in r if v < 0)
    return pos / neg if neg > 0 else float("inf")


def max_dd(rets):
    eq, peak, dd = 1.0, 1.0, 0.0
    for v in rets:
        eq *= 1 + v
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
    return dd


def ols(y, x):
    n = len(y)
    if n < 3:
        return 0.0, 0.0, 0.0
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sxx if sxx > 0 else 0.0
    a = my - b * mx
    return a, b, newey_west_t([c - b * v for c, v in zip(y, x)])


def seg_stats(days, key):
    """days: list dictů dne (gross, net1..3, fund) jen obchodované dny."""
    r = [d[key] for d in days]
    g = [d["gross"] for d in days]
    return {"n": len(days), "mean_gross": (sum(g) / len(g)) if g else None, "gross_nw_t": newey_west_t(g),
            "mean": (sum(r) / len(r)) if r else None, "cum_log": sum(math.log1p(v) for v in r), "pf": profit_factor(r),
            "max_dd": max_dd(r), "mean_fund": (sum(d["fund"] for d in days) / len(days)) if days else None}


# ---------------------------------------------------------------- brány (PROTOCOL §6)
def evaluate(daily, bench, data_ok):
    """daily: {rule: {D: day dict}}, bench: {D: hrubý EW výnos}; data_ok: dict G1 podmínek (bez síly)."""
    P = daily["strict"]
    by = {s: [P[d] for d in sorted(P) if seg_of(d) == s] for s, _, _ in SEGS}
    out = {"n_trials_dsr": N_TRIALS, "opened": ["lad"], "stats": {}, "gates": {}}
    lad = by["lad"]
    out["stats"]["lad"] = {f"x{k}": seg_stats(lad, f"net{k}") for k in (1, 2, 3)}
    st = out["stats"]["lad"]["x1"]
    cbar = DAY_COST + max(0.0, -(st["mean_fund"] or 0.0))
    g0 = bool(lad) and st["mean_gross"] >= 3 * cbar and st["gross_nw_t"] >= 2
    out["gates"]["G0"] = {"mean_gross": st["mean_gross"], "cbar": cbar, "nw_t": st["gross_nw_t"], "pass": g0}
    power = {s: len(by[s]) for s in by}
    if not g0:
        out["gates"]["G1"] = {**data_ok, "power_lad": power["lad"], "pass": all(data_ok.values()) and power["lad"] >= POWER["lad"]}
        out["verdict"] = "NO-GO" if out["gates"]["G1"]["pass"] else "INCONCLUSIVE"
        return out
    out["opened"] += ["val", "hold"]
    for s in ("val", "hold"):
        out["stats"][s] = {f"x{k}": seg_stats(by[s], f"net{k}") for k in (1, 2, 3)}
    G = out["gates"]
    G["G1"] = {**data_ok, "power": power, "pass": all(data_ok.values()) and all(power[s] >= POWER[s] for s in power)}
    v2, h2 = out["stats"]["val"]["x2"], out["stats"]["hold"]["x2"]
    G["G2"] = {"cum_log": v2["cum_log"], "pf": v2["pf"], "pass": v2["cum_log"] > 0 and v2["pf"] > 1.2}
    G["G3"] = {"cum_log": h2["cum_log"], "mean_gross": h2["mean_gross"],
               "pass": h2["cum_log"] > 0 and h2["mean_gross"] is not None and (h2["mean_gross"] > 0) == (st["mean_gross"] > 0)}
    val_net2 = [d["net2"] for d in by["val"]]
    G["G4"] = {"dsr": dsr([math.log1p(v) for v in val_net2])}
    G["G4"]["pass"] = G["G4"]["dsr"] >= 0.95
    yrs = {}
    for d in sorted(P):
        if 2021 <= d.year <= 2024:
            yrs[d.year] = yrs.get(d.year, 0.0) + math.log1p(P[d]["net2"])
    G["G5"] = {"years": yrs, "pass": sum(1 for y in (2021, 2022, 2023, 2024) if yrs.get(y, 0.0) > 0) >= 3}
    R = daily["relaxed"]
    rv = [R[d]["net2"] for d in sorted(R) if seg_of(d) == "val"]
    G["G6"] = {"relaxed_val_cum_log": sum(math.log1p(v) for v in rv), "n": len(rv)}
    G["G6"]["pass"] = G["G6"]["relaxed_val_cum_log"] > 0
    bdd = {s: max_dd([bench[d] for d in sorted(bench) if seg_of(d) == s]) for s in ("val", "hold")}
    G["G7"] = {"dd_val": v2["max_dd"], "dd_hold": h2["max_dd"], "bench_dd": bdd,
               "pass": v2["max_dd"] <= 0.6 * bdd["val"] and h2["max_dd"] <= 0.6 * bdd["hold"]}
    g8 = {}
    for s in ("val", "hold"):
        ds = [d for d in sorted(P) if seg_of(d) == s and d in bench]
        g8[s] = ols([P[d]["net2"] for d in ds], [bench[d] for d in ds])
    G["G8"] = {"alpha_val": g8["val"][0], "beta_val": g8["val"][1], "t_val": g8["val"][2], "alpha_hold": g8["hold"][0],
               "pass": g8["val"][0] > 0 and g8["val"][2] >= 1.65 and g8["hold"][0] > 0}
    if not G["G1"]["pass"]:
        out["verdict"] = "INCONCLUSIVE"
    else:
        out["verdict"] = "GO" if all(G[k]["pass"] for k in G) else "NO-GO"
    return out


# ---------------------------------------------------------------- simulace z panelu (sdílená run/test)
def simulate(univ_rows, opened=("lad", "val", "hold")):
    """univ_rows: {D: [row]} s klíči sym, valid, cad, s4, s5, s6, nf, entry, ret, fund, exit_flag.
    → daily {rule: {D: day}}, trades [..], bench {D: float}, reasons, descr."""
    daily = {"strict": {}, "relaxed": {}}
    trades, bench, reasons = [], {}, {"strict": {}, "relaxed": {}}
    descr = {"s4_only": {}, "s6_only": {}, "unfiltered_legs": 0, "s5_zero": 0, "s5_mismatch": 0, "nf_ls": []}
    for d in sorted(univ_rows):
        s = seg_of(d)
        if s not in opened:
            continue
        rows = univ_rows[d]
        q = [r for r in rows if r.get("entry") is not None and r.get("ret") is not None]
        if q:
            bench[d] = sum(r["ret"] for r in q) / len(q)
        for rule in ("strict", "relaxed"):
            lo, sh, why = select(rows, rule)
            if lo is None:
                reasons[rule][why] = reasons[rule].get(why, 0) + 1
                continue
            daily[rule][d] = day_pnl(lo, sh)
            for side, leg in (("L", lo), ("S", sh)):
                for r in leg:
                    trades.append({"D": d.isoformat(), "rule": rule, "side": side, "sym": r["sym"], "perp": r.get("perp"),
                                   "cad": r["cad"], "s5": r["s5"], "entry": r["entry"], "exit": r.get("exit"),
                                   "ret": r["ret"], "fund": r["fund"], "exit_flag": r.get("exit_flag", "ok")})
            if rule == "strict":
                descr["nf_ls"].append(sum(r["nf"] for r in lo) / LEG - sum(r["nf"] for r in sh) / LEG)
        lo, sh, why = select(rows, "strict", "cad", sign_filter=False)
        if lo is not None:
            for r in lo + sh:
                descr["unfiltered_legs"] += 1
                descr["s5_zero"] += r["s5"] == 0
                descr["s5_mismatch"] += (r["s5"] != 0) and ((r["s5"] > 0) != (r["cad"] > 0))
        for k in ("s4", "s6"):
            lo, sh, why = select(rows, "strict", k, sign_filter=False)
            if lo is not None:
                descr[f"{k}_only"].setdefault(s, []).append(day_pnl(lo, sh)["gross"])
    return daily, trades, bench, reasons, descr


# ---------------------------------------------------------------- nezávislý přepočet z trades (jiná cesta)
def recount_daily(trade_rows):
    by = {}
    for t in trade_rows:
        k = (t["rule"], t["D"])
        sgn = 1.0 if t["side"] == "L" else -1.0
        g = 0.1 * sgn * float(t["ret"])
        f = -0.1 * 0.0003 if t["fund"] in ("", None) else -0.1 * sgn * float(t["fund"])
        a = by.setdefault(k, [0.0, 0.0])
        a[0] += g
        a[1] += f
    return {k: {"gross": v[0], "net2": v[0] - 2 * 0.0023 + v[1]} for k, v in by.items()}


# ---------------------------------------------------------------- běh v Actions
def _fetch_5m(job):
    perp, months = job
    mk = A.month_keys(A.UM, perp, "5m")
    px, srcs = {}, []
    for m in sorted(months):
        if m in mk:
            text, src = A.fetch_zip(mk[m])
            px.update(parse_5m(text))
            srcs.append(src)
    return perp, px, srcs


def _fetch_funding(job):
    perp, months = job
    _, keys = A.s3_list(f"{FR}{perp}/", delimiter="")
    mk = {}
    for k in keys:
        m = re.search(r"-fundingRate-(\d{4}-\d{2})\.zip$", k)
        if m:
            mk[m.group(1)] = k
    ev, have, srcs = [], set(), []
    for m in sorted(months):
        if m in mk:
            text, src = A.fetch_zip(mk[m])
            ev += parse_funding(text)
            have.add(m)
            srcs.append(src)
    ev.sort()
    return perp, ev, have, srcs


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    t0 = datetime.now(timezone.utc).isoformat()
    sp, _ = A.s3_list(A.SPOT)
    up, _ = A.s3_list(A.UM)
    spot_all = sorted(p[len(A.SPOT):].strip("/") for p in sp)
    perps = {p[len(A.UM):].strip("/") for p in up}
    perp_of = {s: A.perp_for(s, perps) for s in spot_all if A.eligible_spot(s)}
    perp_of = {s: p for s, p in perp_of.items() if p}
    sources = {"started": t0, "spot_listing_sha256": hashlib.sha256("\n".join(spot_all).encode()).hexdigest(),
               "um_listing_sha256": hashlib.sha256("\n".join(sorted(perps)).encode()).hexdigest(), "files": []}
    perp_info = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for perp, info, srcs in ex.map(A._perp_span, sorted({p for ps in perp_of.values() for p in ps})):
            sources["files"] += srcs
            if info:
                perp_info[perp] = info
    spot1d = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for sym, dly, srcs in ex.map(A._spot_1d, sorted(perp_of)):
            sources["files"] += srcs
            if dly:
                spot1d[sym] = dly
    univ, need = {}, {}
    d = D0
    while d <= D1:
        univ[d] = A.universe(spot1d, perp_info, perp_of, d)
        for s in univ[d]:
            need.setdefault(s, set()).add(d)
        d += timedelta(days=1)
    jobs = []
    for s, ds in sorted(need.items()):
        mk = A.month_keys(A.SPOT, s, "1m")
        bym = {}
        for dd in ds:
            wd = dd - timedelta(days=1)
            bym.setdefault(wd.strftime("%Y-%m"), set()).add(wd)
        for m, wds in sorted(bym.items()):
            if m in mk:
                jobs.append((mk[m], wds))
    print(f"top-20 symbolů {len(need)}, spot 1m zipů {len(jobs)}", flush=True)
    windows = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for win, src in ex.map(A._spot_1m, jobs):
            sym = src["url"].split("/klines/")[1].split("/")[0]
            sources["files"].append(src)
            for wd, mins in win.items():
                windows[(sym, wd)] = mins
    pm = {}
    for s, ds in need.items():
        for p in perp_of[s]:
            for dd in ds:
                for x in (dd, dd + timedelta(days=1)):
                    pm.setdefault(p, set()).add(x.strftime("%Y-%m"))
    print(f"perpů {len(pm)}, perp-měsíců {sum(len(v) for v in pm.values())}", flush=True)
    px, fund = {}, {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for perp, p5, srcs in ex.map(_fetch_5m, sorted(pm.items())):
            px[perp] = p5
            sources["files"] += srcs
        for perp, ev, have, srcs in ex.map(_fetch_funding, sorted(pm.items())):
            fund[perp] = (ev, have)
            sources["files"] += srcs
    univ_rows = {}
    for d, syms in univ.items():
        rows = []
        for s in syms:
            f = member_scores(windows.get((s, d - timedelta(days=1))))
            r = {"sym": s, "valid": f is not None, "entry": None, "ret": None, "fund": None, "perp": None}
            r.update(f or {"cad": None, "s4": None, "s5": None, "s6": None, "nf": None})
            for p in perp_of[s]:
                e = px.get(p, {}).get(d)
                if e and e["x"] is not None:
                    xp, flag = resolve_exit(px[p], d + timedelta(days=1))
                    if xp is None:
                        continue
                    t_in = (d - date(1970, 1, 1)).days * DAY_MS + ENTRY_MS
                    ev, have = fund.get(p, ([], set()))
                    r.update({"perp": p, "entry": e["x"], "exit": xp, "exit_flag": flag, "ret": xp / e["x"] - 1,
                              "fund": funding_sum(ev, have, t_in, t_in + DAY_MS)})
                    break
            rows.append(r)
        univ_rows[d] = rows
    d_lad, _, b_lad, _, _ = simulate(univ_rows, ("lad",))          # nejdřív jen ladění (G0); val/hold neotevřeny
    pre = evaluate(d_lad, b_lad, {"pre": True})
    opened = ("lad", "val", "hold") if pre["gates"]["G0"]["pass"] else ("lad",)
    daily, trades, bench, reasons, descr = simulate(univ_rows, opened)
    n_legs = sum(1 for t in trades if t["rule"] == "strict")
    flags = sum(1 for t in trades if t["rule"] == "strict" and t["exit_flag"] != "ok")
    fb = sum(1 for t in trades if t["rule"] == "strict" and t["fund"] is None)
    with gzip.open(f"{outdir}/trades.csv.gz", "wt", newline="") as fh:
        cols = ["D", "rule", "side", "sym", "perp", "cad", "s5", "entry", "exit", "ret", "fund", "exit_flag"]
        w = csv.writer(fh)
        w.writerow(cols)
        for t in trades:
            w.writerow(["" if t[c] is None else (repr(t[c]) if isinstance(t[c], float) else t[c]) for c in cols])
    with open(f"{outdir}/daily.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["D", "rule", "seg", "gross", "fund", "net1", "net2", "net3", "bench"])
        for rule in daily:
            for d in sorted(daily[rule]):
                x = daily[rule][d]
                w.writerow([d.isoformat(), rule, seg_of(d)] + [repr(x[k]) for k in ("gross", "fund", "net1", "net2", "net3")]
                           + [repr(bench[d]) if d in bench else ""])
    rc = recount_daily(load_trades(f"{outdir}/trades.csv.gz"))
    err = max([abs(rc[(rule, d.isoformat())]["net2"] - daily[rule][d]["net2"]) for rule in daily for d in daily[rule]]
              or [0.0])
    data_ok = {"forced_unresolved_le_1pct": n_legs > 0 and flags / n_legs <= 0.01,
               "funding_fallback_le_10pct": n_legs > 0 and fb / n_legs <= 0.10, "recount_le_1e-9": err <= 1e-9}
    res = evaluate(daily, bench, data_ok)
    xrp = {}
    for d, rows in univ_rows.items():
        for r in rows:
            if r["sym"] == "XRPUSDT" and r["ret"] is not None and seg_of(d) in res["opened"]:
                xrp.setdefault(seg_of(d), []).append(r["ret"])
    res.update({
        "protocol": "research/new3_cadence_bt/PROTOCOL.md", "started": t0, "finished": datetime.now(timezone.utc).isoformat(),
        "run_id": os.environ.get("GITHUB_RUN_ID"), "files_total": len(sources["files"]), "legs_strict": n_legs,
        "exit_flags": flags, "funding_fallback": fb, "recount_max_err": err,
        "reasons_no_trade": reasons,
        "descr": {"s4_only_mean_gross": {k: sum(v) / len(v) for k, v in descr["s4_only"].items() if v and k in res["opened"]},
                  "s6_only_mean_gross": {k: sum(v) / len(v) for k, v in descr["s6_only"].items() if v and k in res["opened"]},
                  "unfiltered_legs": descr["unfiltered_legs"], "s5_zero_share":
                      descr["s5_zero"] / descr["unfiltered_legs"] if descr["unfiltered_legs"] else None,
                  "s5_mismatch_share": descr["s5_mismatch"] / descr["unfiltered_legs"] if descr["unfiltered_legs"] else None,
                  "nf_long_minus_short_mean": sum(descr["nf_ls"]) / len(descr["nf_ls"]) if descr["nf_ls"] else None,
                  "xrp_bh_log": {k: sum(math.log1p(v) for v in vs) for k, vs in xrp.items()},
                  "bench_mean_gross": {s: (lambda v: sum(v) / len(v) if v else None)(
                      [bench[d] for d in bench if seg_of(d) == s]) for s in res["opened"]}},
        "note": "PAPER backtest; descr = popisně (nevybírá se). N +4 (478 → 482)."})
    with gzip.open(f"{outdir}/sources.json.gz", "wt") as fh:
        json.dump(sources, fh)
    with open(f"{outdir}/results.json", "w") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False, default=str)
    print(json.dumps({k: res[k] for k in ("verdict", "gates", "opened")}, indent=1, default=str))


def load_trades(path):
    with gzip.open(path, "rt", newline="") as fh:
        return list(csv.DictReader(fh))


def do_recount(outdir):
    rc = recount_daily(load_trades(f"{outdir}/trades.csv.gz"))
    err = 0.0
    n = 0
    with open(f"{outdir}/daily.csv", newline="") as fh:
        for row in csv.DictReader(fh):
            v = rc.get((row["rule"], row["D"]))
            if v is None:
                err = float("inf")
                break
            err = max(err, abs(v["net2"] - float(row["net2"])), abs(v["gross"] - float(row["gross"])))
            n += 1
    ok = err <= 1e-9 and n == len(rc)
    with open(f"{outdir}/recount.json", "w") as fh:
        json.dump({"days": n, "max_err": err, "match": ok}, fh, indent=1)
    print("MATCH" if ok else "MISMATCH", n, err)
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) != 3 or a[0] not in ("run", "recount") or a[1] != "--outdir":
        sys.exit("usage: bt.py run|recount --outdir DIR")
    (run if a[0] == "run" else do_recount)(a[2])
