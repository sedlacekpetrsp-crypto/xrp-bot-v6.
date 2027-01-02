"""XS_REALIZED_SKEW_1D — PAPER backtest dle research/xs_rskew_bt/PROTOCOL.md (FROZEN před stažením cen perpů a fundingu).

Výhradně PAPER, žádné objednávky, žádné klíče. Signál = zmrazený panel kroku 0 DODATEK 1
(research/xs_rskew_step0/run_d1/panel.csv.gz, PIT univerzum `universe_pit`, run 51928810222, `b95234bb`) — spot 5m D−1 se
znovu nestahuje. Ceny perpů 5m + funding jen z veřejné Binance Vision, každý zip ověřen `.CHECKSUM` (audit.fetch_zip).
Simulace, perp parsování, výstupní pravidlo a statistiky převzaty z research/new3_cadence_bt/bt.py (`4088212` větev
research/new3-cadence-bt-20261221) — jediné změny: výběr noh podle rsk, náklad z nettovaného obratu (Dot R2), reziduální a
baseline ret1d portfolio (ChatGPT PR #176 kvalifikace 1), brána G0R.
Použití (jen GitHub Actions):
  python -I research/xs_rskew_bt/bt.py run --outdir DIR
  python -I research/xs_rskew_bt/bt.py recount --outdir DIR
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
from research.new3_cadence_step0 import audit as A  # noqa: E402  (d95d116, beze změny: síť, CHECKSUM, ts_ms)
from research.xs_rskew_step0 import audit as S  # noqa: E402  (FROZEN_D1 a5d030fa: read_panel, group)

HERE = os.path.dirname(os.path.abspath(__file__))
PANEL = os.path.join(os.path.dirname(HERE), "xs_rskew_step0", "run_d1", "panel.csv.gz")
SOURCES0 = os.path.join(os.path.dirname(HERE), "xs_rskew_step0", "run_d1", "sources.json.gz")

D0, D1 = date(2020, 1, 1), date(2026, 11, 29)
SEGS = (("lad", date(2020, 1, 1), date(2022, 12, 31)), ("val", date(2023, 1, 1), date(2025, 7, 13)),
        ("hold", date(2025, 7, 14), date(2026, 11, 29)))
LEG, TIE = 5, 1e-12
W = 1 / (2 * LEG)                        # 0,1 na nohu, hrubá expozice 1
SIDE_COST = 0.00115                      # 9,5 bp fee + 2 bp skluz na stranu a jednotku obratu
FUND_FALLBACK = 0.0003                   # 0,01 % × 3 jako náklad
G0R_MIN_INC = 0.0005                     # min. přírůstek primárního čistého ×1 nad baseline ret1d (5 bp/den)
ENTRY_MS = 5 * 60_000                    # 00:05 UTC
DAY_MS = A.DAY_MS
NW_LAG, SR_VAR_ANN, N_TRIALS = 5, 0.5, 493
FR = "data/futures/um/monthly/fundingRate/"
POWER = {"lad": 150, "val": 300, "hold": 75}
VARIANTS = ("primary", "resid", "base_ret1d")


def seg_of(d):
    for name, a, b in SEGS:
        if a <= d <= b:
            return name
    return None


# ---------------------------------------------------------------- pořadí a reziduál (offline, testované)
def _ranks(vals):
    """Průměrná pořadí 1..n (remízy průměrem), čistý Python."""
    o = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and vals[o[j + 1]] == vals[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def resid_scores(rows):
    """Denní průřezová OLS normovaného pořadí rsk na normované pořadí ret1d (s interceptem) → reziduál pro každý řádek."""
    n = len(rows)
    a = _ranks([r["rsk"] for r in rows])
    b = _ranks([r["ret1d"] for r in rows])
    a = [(v - (n + 1) / 2) for v in a]
    b = [(v - (n + 1) / 2) for v in b]
    sbb = sum(v * v for v in b)
    beta = sum(x * y for x, y in zip(a, b)) / sbb if sbb > 0 else 0.0
    return [x - beta * y for x, y in zip(a, b)]


def select(rows, key):
    """rows: způsobilí členové dne s kotací vstupu. Short = 5 nejvyšších `key`, long = 5 nejnižších. → (longs, shorts, důvod)."""
    if len(rows) < 2 * LEG:
        return None, None, "few"
    o = sorted(rows, key=lambda r: (-r[key], r["sym"]))
    if abs(o[LEG - 1][key] - o[LEG][key]) <= TIE or abs(o[-LEG][key] - o[-LEG - 1][key]) <= TIE:
        return None, None, "tie"
    return o[-LEG:], o[:LEG], None


# ---------------------------------------------------------------- perp ceny a funding (kopie new3_cadence_bt, testované)
def parse_5m(text):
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
    m_in = A.day_of(t_in).strftime("%Y-%m")
    m_out = A.day_of(t_out).strftime("%Y-%m")
    if m_in not in months_have or m_out not in months_have:
        return None
    return sum(r for t, r in events if t_in < t <= t_out)


# ---------------------------------------------------------------- nettovaný náklad (Dot R2) a denní PnL
def target(longs, shorts):
    return {r["sym"]: W for r in longs} | {r["sym"]: -W for r in shorts}


def drifted(legs_rows, w):
    """Váhy na konci držení (před rebalancem v D+1 00:05): w·(1 + ret)."""
    return {r["sym"]: w[r["sym"]] * (1 + r["ret"]) for r in legs_rows}


def turnover(new, old):
    return sum(abs(new.get(s, 0.0) - old.get(s, 0.0)) for s in set(new) | set(old))


def simulate_variant(days):
    """days: {D: (longs, shorts)} jen obchodované dny jedné varianty (v otevřených segmentech).
    Náklad dne D = SIDE_COST·(obrat otevření vůči driftovaným vahám D−1, je-li D−1 obchodován, jinak plné otevření
    + obrat uzavření, není-li D+1 obchodován). Vše v jednotkách počátečního kapitálu dne. → {D: day dict}."""
    out = {}
    prev_d, prev_drift = None, {}
    ds = sorted(days)
    for i, d in enumerate(ds):
        lo, sh = days[d]
        w = target(lo, sh)
        old = prev_drift if prev_d is not None and (d - prev_d).days == 1 else {}
        t_open = turnover(w, old)
        g = f = 0.0
        for side, leg in (("L", lo), ("S", sh)):
            sg = 1 if side == "L" else -1
            for r in leg:
                g += sg * W * r["ret"]
                f += -W * FUND_FALLBACK if r["fund"] is None else -sg * W * r["fund"]
        dr = drifted(lo + sh, w)
        nxt = ds[i + 1] if i + 1 < len(ds) else None
        t_close = sum(abs(v) for v in dr.values()) if nxt is None or (nxt - d).days != 1 else 0.0
        turn = t_open + t_close
        out[d] = {"gross": g, "fund": f, "turn": turn, "t_open": t_open, "t_close": t_close,
                  **{f"net{k}": g - k * SIDE_COST * turn + f for k in (1, 2, 3)},
                  "net2_full_rt": g - 2 * 2 * SIDE_COST + f}
        prev_d, prev_drift = d, dr
    return out


# ---------------------------------------------------------------- statistiky (kopie new3_cadence_bt)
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
    r = [d[key] for d in days]
    g = [d["gross"] for d in days]
    return {"n": len(days), "mean_gross": (sum(g) / len(g)) if g else None, "gross_nw_t": newey_west_t(g),
            "mean": (sum(r) / len(r)) if r else None, "cum_log": sum(math.log1p(v) for v in r), "pf": profit_factor(r),
            "max_dd": max_dd(r), "mean_fund": (sum(d["fund"] for d in days) / len(days)) if days else None,
            "mean_turn": (sum(d["turn"] for d in days) / len(days)) if days else None}


# ---------------------------------------------------------------- brány (PROTOCOL §6)
def evaluate(daily, bench, data_ok):
    """daily: {variant: {D: day}}, bench: {D: hrubý EW výnos}; data_ok: G1 datové podmínky (bez síly)."""
    P = daily["primary"]
    by = {s: [P[d] for d in sorted(P) if seg_of(d) == s] for s, _, _ in SEGS}
    out = {"n_trials_dsr": N_TRIALS, "opened": ["lad"], "stats": {}, "gates": {}}
    lad = by["lad"]
    out["stats"]["lad"] = {f"x{k}": seg_stats(lad, f"net{k}") for k in (1, 2, 3)}
    st = out["stats"]["lad"]["x1"]
    cbar = SIDE_COST * (st["mean_turn"] or 0.0) + max(0.0, -(st["mean_fund"] or 0.0))
    g0 = bool(lad) and st["mean_gross"] >= 3 * cbar and st["gross_nw_t"] >= 2
    G = out["gates"]
    G["G0"] = {"mean_gross": st["mean_gross"], "cbar": cbar, "nw_t": st["gross_nw_t"], "pass": g0}
    rl = [daily["resid"][d] for d in sorted(daily["resid"]) if seg_of(d) == "lad"]
    bl = [daily["base_ret1d"][d] for d in sorted(daily["base_ret1d"]) if seg_of(d) == "lad"]
    rs = seg_stats(rl, "net1")
    bs = seg_stats(bl, "net1")
    out["stats"]["lad_resid"], out["stats"]["lad_base_ret1d"] = rs, bs
    inc = (st["mean"] - bs["mean"]) if (st["mean"] is not None and bs["mean"] is not None) else None
    g0r = (rs["mean_gross"] is not None and rs["mean_gross"] > 0 and rs["gross_nw_t"] >= 2
           and inc is not None and inc >= G0R_MIN_INC)
    G["G0R"] = {"resid_mean_gross": rs["mean_gross"], "resid_nw_t": rs["gross_nw_t"], "primary_minus_base_net1": inc,
                "min_inc": G0R_MIN_INC, "pass": g0r}
    power = {s: len(by[s]) for s in by}
    if not (g0 and g0r):
        G["G1"] = {**data_ok, "power_lad": power["lad"], "pass": all(data_ok.values()) and power["lad"] >= POWER["lad"]}
        out["verdict"] = "NO-GO" if G["G1"]["pass"] else "INCONCLUSIVE"
        return out
    out["opened"] += ["val", "hold"]
    for s in ("val", "hold"):
        out["stats"][s] = {f"x{k}": seg_stats(by[s], f"net{k}") for k in (1, 2, 3)}
    G["G1"] = {**data_ok, "power": power, "pass": all(data_ok.values()) and all(power[s] >= POWER[s] for s in power)}
    v2, h2 = out["stats"]["val"]["x2"], out["stats"]["hold"]["x2"]
    G["G2"] = {"cum_log": v2["cum_log"], "pf": v2["pf"], "pass": v2["cum_log"] > 0 and v2["pf"] > 1.2}
    G["G3"] = {"cum_log": h2["cum_log"], "mean_gross": h2["mean_gross"],
               "pass": h2["cum_log"] > 0 and h2["mean_gross"] is not None and (h2["mean_gross"] > 0) == (st["mean_gross"] > 0)}
    G["G4"] = {"dsr": dsr([math.log1p(d["net2"]) for d in by["val"]])}
    G["G4"]["pass"] = G["G4"]["dsr"] >= 0.95
    yrs = {}
    for d in sorted(P):
        if 2021 <= d.year <= 2024:
            yrs[d.year] = yrs.get(d.year, 0.0) + math.log1p(P[d]["net2"])
    G["G5"] = {"years": yrs, "pass": sum(1 for y in (2021, 2022, 2023, 2024) if yrs.get(y, 0.0) > 0) >= 3}
    rv = [daily["resid"][d]["net2"] for d in sorted(daily["resid"]) if seg_of(d) == "val"]
    G["G6"] = {"resid_val_cum_log": sum(math.log1p(v) for v in rv), "n": len(rv)}
    G["G6"]["pass"] = G["G6"]["resid_val_cum_log"] > 0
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


# ---------------------------------------------------------------- simulace z denních řádků (sdílená run/test)
def simulate(univ_rows, opened=("lad", "val", "hold")):
    """univ_rows: {D: [row]} jen způsobilé dny kroku 0; row: sym, rsk, ret1d, entry, ret, fund, perp, exit, exit_flag.
    → daily {variant: {D: day}}, trades, bench, reasons."""
    picks = {v: {} for v in VARIANTS}
    reasons = {v: {} for v in VARIANTS}
    bench = {}
    for d in sorted(univ_rows):
        if seg_of(d) not in opened:
            continue
        rows = univ_rows[d]
        q = [r for r in rows if r.get("entry") is not None and r.get("ret") is not None]
        if q:
            bench[d] = sum(r["ret"] for r in q) / len(q)
        q = [dict(r) for r in q]
        if len(q) >= 2 * LEG:
            for r, e in zip(q, resid_scores(q)):
                r["resid"] = e
        for v, key in (("primary", "rsk"), ("resid", "resid"), ("base_ret1d", "ret1d")):
            if len(q) < 2 * LEG:
                reasons[v]["few"] = reasons[v].get("few", 0) + 1
                continue
            lo, sh, why = select(q, key)
            if lo is None:
                reasons[v][why] = reasons[v].get(why, 0) + 1
                continue
            picks[v][d] = (lo, sh)
    daily = {v: simulate_variant(picks[v]) for v in VARIANTS}
    trades = []
    for v in VARIANTS:
        for d in sorted(picks[v]):
            for side, leg in (("L", picks[v][d][0]), ("S", picks[v][d][1])):
                for r in leg:
                    trades.append({"D": d.isoformat(), "variant": v, "side": side, "sym": r["sym"], "perp": r.get("perp"),
                                   "rsk": r["rsk"], "ret1d": r["ret1d"], "entry": r["entry"], "exit": r.get("exit"),
                                   "ret": r["ret"], "fund": r["fund"], "exit_flag": r.get("exit_flag", "ok")})
    return daily, trades, bench, reasons


# ---------------------------------------------------------------- nezávislý přepočet z trades (jiná cesta)
def recount_daily(trade_rows):
    """Z trades.csv: hrubý výnos, funding a nettovaný obrat znovu (jiná cesta než simulate_variant)."""
    legs = {}
    for t in trade_rows:
        legs.setdefault(t["variant"], {}).setdefault(t["D"], []).append(t)
    out = {}
    for v, byd in legs.items():
        days = sorted(byd)
        dts = [date.fromisoformat(x) for x in days]
        end = {}
        for x, dt in zip(days, dts):
            g = f = 0.0
            w0 = {}
            for t in byd[x]:
                sg = 1.0 if t["side"] == "L" else -1.0
                g += 0.1 * sg * float(t["ret"])
                f += -0.1 * 0.0003 if t["fund"] in ("", None) else -0.1 * sg * float(t["fund"])
                w0[t["sym"]] = 0.1 * sg
            end[x] = {s: w0[s] * (1 + float(t["ret"])) for t in byd[x] for s in [t["sym"]]}
            out[(v, x)] = {"gross": g, "fund": f, "w": w0}
        for i, (x, dt) in enumerate(zip(days, dts)):
            prev = end[days[i - 1]] if i > 0 and (dt - dts[i - 1]).days == 1 else {}
            keys = set(prev) | set(out[(v, x)]["w"])
            t_open = sum(abs(out[(v, x)]["w"].get(s, 0.0) - prev.get(s, 0.0)) for s in keys)
            last = i + 1 == len(days) or (dts[i + 1] - dt).days != 1
            t_close = sum(abs(z) for z in end[x].values()) if last else 0.0
            o = out[(v, x)]
            o["turn"] = t_open + t_close
            o["net2"] = o["gross"] - 2 * 0.00115 * o["turn"] + o["fund"]
    return out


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


def load_signal():
    """Způsobilé dny kroku 0 (S.group) v D0…D1 → {D: [člen]}; perp mapa z kroku 0 (sources.json.gz)."""
    panel = S.read_panel(PANEL)
    _, vdays = S.group(panel)
    perp_of = json.load(gzip.open(SOURCES0, "rt"))["perp_of"]
    sig = {d: rows for d, rows in vdays.items() if D0 <= d <= D1}
    return sig, perp_of


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    t0 = datetime.now(timezone.utc).isoformat()
    sig, perp_of = load_signal()
    sources = {"started": t0, "panel_sha256": hashlib.sha256(open(PANEL, "rb").read()).hexdigest(), "files": []}
    pm = {}
    for d, rows in sig.items():
        for r in rows:
            for p in perp_of[r["sym"]]:
                for x in (d, d + timedelta(days=1)):
                    pm.setdefault(p, set()).add(x.strftime("%Y-%m"))
    print(f"způsobilých dní {len(sig)}, perpů {len(pm)}, perp-měsíců {sum(len(v) for v in pm.values())}", flush=True)
    px, fund = {}, {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for perp, p5, srcs in ex.map(_fetch_5m, sorted(pm.items())):
            px[perp] = p5
            sources["files"] += srcs
        for perp, ev, have, srcs in ex.map(_fetch_funding, sorted(pm.items())):
            fund[perp] = (ev, have)
            sources["files"] += srcs
    univ_rows, no_quote = {}, 0
    for d, sigrows in sig.items():
        rows = []
        for s in sigrows:
            r = {"sym": s["sym"], "rsk": s["rsk"], "ret1d": s["ret1d"], "entry": None, "ret": None, "fund": None, "perp": None}
            for p in perp_of[s["sym"]]:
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
            no_quote += r["entry"] is None
            rows.append(r)
        univ_rows[d] = rows
    d_lad, _, b_lad, _ = simulate(univ_rows, ("lad",))           # nejdřív jen ladění (G0, G0R); val/hold neotevřeny
    pre = evaluate(d_lad, b_lad, {"pre": True})
    ok_pre = pre["gates"]["G0"]["pass"] and pre["gates"]["G0R"]["pass"]
    opened = ("lad", "val", "hold") if ok_pre else ("lad",)
    daily, trades, bench, reasons = simulate(univ_rows, opened)
    prim = [t for t in trades if t["variant"] == "primary"]
    n_legs = len(prim)
    flags = sum(1 for t in prim if t["exit_flag"] != "ok")
    fb = sum(1 for t in prim if t["fund"] is None)
    cols = ["D", "variant", "side", "sym", "perp", "rsk", "ret1d", "entry", "exit", "ret", "fund", "exit_flag"]
    with gzip.open(f"{outdir}/trades.csv.gz", "wt", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for t in trades:
            w.writerow(["" if t[c] is None else (repr(t[c]) if isinstance(t[c], float) else t[c]) for c in cols])
    with open(f"{outdir}/daily.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["D", "variant", "seg", "gross", "fund", "turn", "net1", "net2", "net3", "net2_full_rt", "bench"])
        for v in daily:
            for d in sorted(daily[v]):
                x = daily[v][d]
                w.writerow([d.isoformat(), v, seg_of(d)]
                           + [repr(x[k]) for k in ("gross", "fund", "turn", "net1", "net2", "net3", "net2_full_rt")]
                           + [repr(bench[d]) if d in bench else ""])
    rc = recount_daily(load_trades(f"{outdir}/trades.csv.gz"))
    err = max([abs(rc[(v, d.isoformat())]["net2"] - daily[v][d]["net2"]) for v in daily for d in daily[v]] or [0.0])
    data_ok = {"forced_unresolved_le_1pct": n_legs > 0 and flags / n_legs <= 0.01,
               "funding_fallback_le_10pct": n_legs > 0 and fb / n_legs <= 0.10, "recount_le_1e-9": err <= 1e-9}
    res = evaluate(daily, bench, data_ok)
    descr = {}
    for v in VARIANTS:
        for s in res["opened"]:
            dd = [daily[v][d] for d in sorted(daily[v]) if seg_of(d) == s]
            descr[f"{v}_{s}"] = {**seg_stats(dd, "net2"),
                                 "mean_net2_full_rt": (sum(x["net2_full_rt"] for x in dd) / len(dd)) if dd else None}
    btc = {}
    for d, rows in univ_rows.items():
        for r in rows:
            if r["sym"] == "BTCUSDT" and r["ret"] is not None and seg_of(d) in res["opened"]:
                btc.setdefault(seg_of(d), []).append(r["ret"])
    res.update({
        "protocol": "research/xs_rskew_bt/PROTOCOL.md", "started": t0, "finished": datetime.now(timezone.utc).isoformat(),
        "run_id": os.environ.get("GITHUB_RUN_ID"), "files_total": len(sources["files"]), "legs_primary": n_legs,
        "exit_flags": flags, "funding_fallback": fb, "no_quote_member_days": no_quote, "recount_max_err": err,
        "reasons_no_trade": reasons, "descr": descr,
        "bench_mean_gross": {s: (lambda v: sum(v) / len(v) if v else None)([bench[d] for d in bench if seg_of(d) == s])
                             for s in res["opened"]},
        "btc_perp_log": {k: sum(math.log1p(v) for v in vs) for k, vs in btc.items()},
        "note": "PAPER backtest; descr = popisně (nevybírá se). N +3 (490 → 493)."})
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
    err, n = 0.0, 0
    with open(f"{outdir}/daily.csv", newline="") as fh:
        for row in csv.DictReader(fh):
            v = rc.get((row["variant"], row["D"]))
            if v is None:
                err = float("inf")
                break
            err = max(err, abs(v["net2"] - float(row["net2"])), abs(v["gross"] - float(row["gross"])),
                      abs(v["turn"] - float(row["turn"])))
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
