"""XS_COINBASE_PREMIUM_1D — PAPER backtest dle research/xs_coinbase_premium_bt/PROTOCOL.md (FROZEN před cenami perpů).

Výhradně PAPER, žádné objednávky, žádné klíče. Univerzum = zmrazený coins.csv kroku 0 (run 52048638115, `96e42bb1`).
Signál: Coinbase Exchange 6h svíčky (stáří close ≤ 6 h) + Binance Vision spot 1d. Obchodovatelnost z denních UM 1d svíček,
vstup/výstup z UM 1m (přesně 00:05), funding z UM fundingRate; každý Binance zip ověřen `.CHECKSUM`.
Simulace, netting, statistiky a brány převzaty z research/xs_rskew_bt/bt.py (`25f1e018`, PR #185); změny: signál x, NO_FILL
bez náhrady, β reziduálu jen z předchozích dní, baseline r1, dvoufázové stahování (val/hold až po G0+G0R).
Použití (jen GitHub Actions):
  python -I research/xs_coinbase_premium_bt/bt.py run --outdir DIR
  python -I research/xs_coinbase_premium_bt/bt.py recount --outdir DIR
"""
import concurrent.futures as cf
import csv
import gzip
import hashlib
import io
import json
import math
import os
import re
import sys
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from statistics import NormalDist

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.xs_coinbase_premium_step0 import audit as S  # noqa: E402  (FROZEN c7e0f315: fetch, s3_list, median, ranks)

HERE = os.path.dirname(os.path.abspath(__file__))
COINS = os.path.join(os.path.dirname(HERE), "xs_coinbase_premium_step0", "run", "coins.csv")

D0, D1 = date(2020, 1, 1), date(2026, 11, 28)
CB_FROM = date(2019, 12, 25)
SEGS = (("lad", date(2020, 1, 1), date(2022, 12, 31)), ("val", date(2023, 1, 1), date(2024, 12, 31)),
        ("hold", date(2025, 1, 1), date(2026, 11, 28)))
LEG, TIE, MIN_TRADABLE, MISMATCH = 5, 1e-12, 15, 0.25
W = 1 / (2 * LEG)                        # 0,1 na nohu, hrubá expozice 1
SIDE_COST = 0.00115                      # 9,5 bp fee + 2 bp skluz na stranu a jednotku obratu
FUND_FALLBACK = 0.0003                   # 0,03 % jako náklad (fail-closed)
G0R_MIN_INC = 0.0005                     # 5 bp/den
BETA_WIN, BETA_MIN = 60, 20
CB_WIN_DAYS = 75                         # 300 × 6h svíček
CB_6H = "https://api.exchange.coinbase.com/products/{m}/candles?granularity=21600&start={a}&end={b}"
LAST6H = 18                              # 6h svíčka 18:00–24:00 = poslední před cutoff
DAY_MS = 86_400_000
ENTRY_MS = 5 * 60_000                    # 00:05 UTC
NW_LAG, SR_VAR_ANN, N_TRIALS = 5, 0.5, 496
UM = "data/futures/um/monthly/klines/"
FR = "data/futures/um/monthly/fundingRate/"
POWER = {"lad": 150, "val": 300, "hold": 75}
LIMITS = {"cb_err": 0.01, "no_fill": 0.02, "flags": 0.01, "fallback": 0.10}
VARIANTS = ("primary", "resid", "base_r1")
WORKERS = 24


def seg_of(d):
    for name, a, b in SEGS:
        if a <= d <= b:
            return name
    return None


def day_of(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date()


def ts_ms(raw):
    t = int(raw)
    return t // 1000 if t > 10 ** 14 else t


def mkey(d):
    return f"{d.year:04d}-{d.month:02d}"


# ---------------------------------------------------------------- parsování (offline, testované)
def parse_cb6h(candles):
    """Coinbase 6h [[t, low, high, open, close, vol], …] → {D: {"close18": close|None, "qv": Σ close·vol, "n": počet}}."""
    out = {}
    for c in candles:
        if not isinstance(c, (list, tuple)) or len(c) < 6:
            continue
        t = int(c[0])
        d = datetime.fromtimestamp(t, tz=timezone.utc).date()
        h = (t % 86400) // 3600
        close, vol = float(c[4]), float(c[5])
        e = out.setdefault(d, {"close18": None, "qv": 0.0, "n": 0})
        e["qv"] += close * vol
        e["n"] += 1
        if h == LAST6H and vol > 0 and close > 0:
            e["close18"] = close
    return out


def cb_schema_ok(page):
    return isinstance(page, list) and all(isinstance(c, (list, tuple)) and len(c) >= 6 for c in page)


def parse_1d(text):
    """Binance 1d CSV (spot nebo UM) → {D: (open, close, quote_vol)}; čas v ms nebo µs, hlavička se přeskočí."""
    out = {}
    for line in text.splitlines():
        f = line.split(",")
        if len(f) < 8 or not f[0].strip().isdigit():
            continue
        out[day_of(ts_ms(f[0]))] = (float(f[1]), float(f[4]), float(f[7]))
    return out


def parse_1m(text):
    """UM 1m CSV → {E: {"x": open v 00:05 | None, "fa": (t, open) první ≥ 00:05, "f0": první open dne, "lc": poslední close}}."""
    out = {}
    for line in text.splitlines():
        p = line.split(",")
        if len(p) < 5 or not p[0].strip().isdigit():
            continue
        ms = ts_ms(p[0])
        o, c = float(p[1]), float(p[4])
        d = day_of(ms)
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
        out.append((ts_ms(p[0]), float(p[-1])))
    return out


def funding_sum(events, months_have, t_in, t_out):
    if mkey(day_of(t_in)) not in months_have or mkey(day_of(t_out)) not in months_have:
        return None
    return sum(r for t, r in events if t_in < t <= t_out)


# ---------------------------------------------------------------- signál (offline, testované; jen data ≤ cutoff D+1 00:00)
def day_signal(d, cb, bn, perp1d, perps_of):
    """cb {B: {D: cb6h}}, bn {B: {D: (o, c, qv)}}, perp1d {P: {D: (o, c, qv)}}, perps_of {B: [P…]} →
    (tradable rows [{sym, x, r1, perp}], stats dict). Výnosy po D se nečtou."""
    p, st = {}, {"valid": 0, "stale": 0, "mismatch": 0, "no_perp": 0, "median_p": None}
    for b, h in cb.items():
        c = h.get(d)
        s = bn.get(b, {}).get(d)
        if not c or not s or c["n"] == 0:
            continue
        if c["close18"] is None:
            if c["qv"] > 0 and s[1] > 0 and s[2] > 0:
                st["stale"] += 1
            continue
        if c["qv"] > 0 and s[1] > 0 and s[2] > 0:
            p[b] = math.log(c["close18"]) - math.log(s[1])
    st["valid"] = len(p)
    if not p:
        return [], st
    m = S.median(list(p.values()))
    st["median_p"] = m
    rows = []
    for b in sorted(p):
        x = p[b] - m
        if abs(x) > MISMATCH:
            st["mismatch"] += 1
            continue
        perp = next((q for q in perps_of.get(b, []) if (perp1d.get(q, {}).get(d) or (0, 0, 0))[2] > 0), None)
        if perp is None:
            st["no_perp"] += 1
            continue
        prev = bn[b].get(d - timedelta(days=1))
        r1 = math.log(bn[b][d][1] / prev[1]) if prev and prev[1] > 0 else None
        rows.append({"sym": b, "x": x, "r1": r1, "perp": perp})
    return rows, st


def centered_ranks(v):
    r = S.ranks(v)
    n = len(v)
    return [a - (n + 1) / 2 for a in r]


def rank_slope(rows):
    """Sklon OLS centrovaného pořadí x na centrované pořadí r1 (jen řádky s r1)."""
    q = [r for r in rows if r["r1"] is not None]
    if len(q) < 3:
        return None
    a = centered_ranks([r["x"] for r in q])
    b = centered_ranks([r["r1"] for r in q])
    sbb = sum(v * v for v in b)
    return sum(x * y for x, y in zip(a, b)) / sbb if sbb > 0 else None


def resid_rows(rows, beta):
    q = [dict(r) for r in rows if r["r1"] is not None]
    a = centered_ranks([r["x"] for r in q])
    b = centered_ranks([r["r1"] for r in q])
    for r, x, y in zip(q, a, b):
        r["e"] = x - beta * y
    return q


def select(rows, key, long_high=True):
    """Long = 5 nejvyšších `key` (long_high) jinak 5 nejnižších; short opačně. → (longs, shorts, důvod)."""
    if len(rows) < 2 * LEG:
        return None, None, "few"
    o = sorted(rows, key=lambda r: (-r[key], r["sym"]))
    if abs(o[LEG - 1][key] - o[LEG][key]) <= TIE or abs(o[-LEG][key] - o[-LEG - 1][key]) <= TIE:
        return None, None, "tie"
    hi, lo = o[:LEG], o[-LEG:]
    return (hi, lo, None) if long_high else (lo, hi, None)


def build_picks(signal):
    """signal {D: tradable rows} (chronologicky) → picks {variant: {D: (longs, shorts)}}, reasons, betas.
    β_D jen z předchozích způsobilých dní (Dot)."""
    picks = {v: {} for v in VARIANTS}
    reasons = {v: {} for v in VARIANTS}
    slopes, betas = [], {}

    def why(v, k):
        reasons[v][k] = reasons[v].get(k, 0) + 1

    for d in sorted(signal):
        rows = signal[d]
        if len(rows) < MIN_TRADABLE:
            for v in VARIANTS:
                why(v, "few")
            continue
        lo, sh, w = select(rows, "x", True)
        if lo is None:
            why("primary", w)
        else:
            picks["primary"][d] = (lo, sh)
        q = [r for r in rows if r["r1"] is not None]
        if len(q) < 2 * LEG:
            why("base_r1", "few")
        else:
            lo, sh, w = select(q, "r1", False)
            if lo is None:
                why("base_r1", w)
            else:
                picks["base_r1"][d] = (lo, sh)
        prev = slopes[-BETA_WIN:]
        if len(prev) < BETA_MIN:
            why("resid", "warmup")
        elif len(q) < 2 * LEG:
            why("resid", "few")
        else:
            beta = sum(prev) / len(prev)
            betas[d] = beta
            lo, sh, w = select(resid_rows(rows, beta), "e", True)
            if lo is None:
                why("resid", w)
            else:
                picks["resid"][d] = (lo, sh)
        s = rank_slope(rows)
        if s is not None:
            slopes.append(s)
    return picks, reasons, betas


# ---------------------------------------------------------------- nettovaný náklad a denní PnL (NO_FILL = váha 0)
def target(longs, shorts):
    w = {}
    for sg, leg in ((1, longs), (-1, shorts)):
        for r in leg:
            if r.get("ret") is not None:
                w[r["sym"]] = sg * W
    return w


def turnover(new, old):
    return sum(abs(new.get(s, 0.0) - old.get(s, 0.0)) for s in set(new) | set(old))


def simulate_variant(days):
    """days: {D: (longs, shorts)} s doplněnými ret/fund (ret None = NO_FILL). → {D: day dict}."""
    out = {}
    prev_d, prev_drift = None, {}
    ds = sorted(days)
    for i, d in enumerate(ds):
        lo, sh = days[d]
        w = target(lo, sh)
        old = prev_drift if prev_d is not None and (d - prev_d).days == 1 else {}
        t_open = turnover(w, old)
        g = f = 0.0
        dr = {}
        for sg, leg in ((1, lo), (-1, sh)):
            for r in leg:
                if r.get("ret") is None:
                    continue
                g += sg * W * r["ret"]
                f += -W * FUND_FALLBACK if r["fund"] is None else -sg * W * r["fund"]
                dr[r["sym"]] = w[r["sym"]] * (1 + r["ret"])
        nxt = ds[i + 1] if i + 1 < len(ds) else None
        t_close = sum(abs(v) for v in dr.values()) if nxt is None or (nxt - d).days != 1 else 0.0
        turn = t_open + t_close
        out[d] = {"gross": g, "fund": f, "turn": turn, "t_open": t_open, "t_close": t_close,
                  **{f"net{k}": g - k * SIDE_COST * turn + f for k in (1, 2, 3)},
                  "net2_full_rt": g - 2 * 2 * SIDE_COST * sum(abs(v) for v in w.values()) + f}
        prev_d, prev_drift = d, dr
    return out


# ---------------------------------------------------------------- statistiky (kopie xs_rskew_bt)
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
def pre_gates(daily):
    """G0 + G0R jen z ladění. → (pass, gates dict, stats dict)."""
    P = daily["primary"]
    lad = [P[d] for d in sorted(P) if seg_of(d) == "lad"]
    st = seg_stats(lad, "net1")
    cbar = SIDE_COST * (st["mean_turn"] or 0.0) + max(0.0, -(st["mean_fund"] or 0.0))
    g0 = bool(lad) and st["mean_gross"] >= 3 * cbar and st["gross_nw_t"] >= 2
    rs = seg_stats([daily["resid"][d] for d in sorted(daily["resid"]) if seg_of(d) == "lad"], "net1")
    bs = seg_stats([daily["base_r1"][d] for d in sorted(daily["base_r1"]) if seg_of(d) == "lad"], "net1")
    inc = (st["mean"] - bs["mean"]) if (st["mean"] is not None and bs["mean"] is not None) else None
    g0r = (rs["mean_gross"] is not None and rs["mean_gross"] > 0 and rs["gross_nw_t"] >= 2
           and inc is not None and inc >= G0R_MIN_INC)
    G = {"G0": {"mean_gross": st["mean_gross"], "cbar": cbar, "nw_t": st["gross_nw_t"], "pass": g0},
         "G0R": {"resid_mean_gross": rs["mean_gross"], "resid_nw_t": rs["gross_nw_t"], "primary_minus_base_net1": inc,
                 "min_inc": G0R_MIN_INC, "pass": g0r}}
    return g0 and g0r, G, {"lad_x1": st, "lad_resid_x1": rs, "lad_base_r1_x1": bs}


def evaluate(daily, bench, data_ok):
    """daily {variant: {D: day}}, bench {D: EW výnos}, data_ok {podmínka: bool} (bez síly)."""
    P = daily["primary"]
    by = {s: [P[d] for d in sorted(P) if seg_of(d) == s] for s, _, _ in SEGS}
    ok_pre, G, pst = pre_gates(daily)
    out = {"n_trials_dsr": N_TRIALS, "opened": ["lad"], "gates": G, "stats": pst}
    out["stats"]["lad"] = {f"x{k}": seg_stats(by["lad"], f"net{k}") for k in (1, 2, 3)}
    power = {s: len(by[s]) for s in by}
    if not ok_pre:
        G["G1"] = {**data_ok, "power_lad": power["lad"], "pass": all(data_ok.values()) and power["lad"] >= POWER["lad"]}
        out["verdict"] = "NO-GO" if G["G1"]["pass"] else "INCONCLUSIVE"
        return out
    out["opened"] += ["val", "hold"]
    for s in ("val", "hold"):
        out["stats"][s] = {f"x{k}": seg_stats(by[s], f"net{k}") for k in (1, 2, 3)}
    G["G1"] = {**data_ok, "power": power, "pass": all(data_ok.values()) and all(power[s] >= POWER[s] for s in power)}
    v2, h2 = out["stats"]["val"]["x2"], out["stats"]["hold"]["x2"]
    lad_g = out["stats"]["lad"]["x1"]["mean_gross"]
    G["G2"] = {"cum_log": v2["cum_log"], "pf": v2["pf"], "pass": v2["cum_log"] > 0 and v2["pf"] > 1.2}
    G["G3"] = {"cum_log": h2["cum_log"], "mean_gross": h2["mean_gross"],
               "pass": h2["cum_log"] > 0 and h2["mean_gross"] is not None and (h2["mean_gross"] > 0) == (lad_g > 0)}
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


# ---------------------------------------------------------------- doplnění výnosů do noh (fail-closed)
def fill_leg(r, d, px, fund):
    """r: řádek nohy (sym, perp), d: formační den. Vstup přesně D+1 00:05 (jinak NO_FILL), výstup D+2 00:05."""
    r = dict(r)
    e1 = d + timedelta(days=1)
    p1 = px.get(r["perp"], {})
    e = p1.get(e1)
    if not e or e["x"] is None:
        r.update({"entry": None, "exit": None, "ret": None, "fund": None, "exit_flag": "no_fill"})
        return r
    xp, flag = resolve_exit(p1, e1 + timedelta(days=1))
    if xp is None:
        r.update({"entry": e["x"], "exit": None, "ret": None, "fund": None, "exit_flag": "no_exit"})
        return r
    t_in = (e1 - date(1970, 1, 1)).days * DAY_MS + ENTRY_MS
    ev, have = fund.get(r["perp"], ([], set()))
    r.update({"entry": e["x"], "exit": xp, "exit_flag": flag, "ret": xp / e["x"] - 1,
              "fund": funding_sum(ev, have, t_in, t_in + DAY_MS)})
    return r


def materialize(picks, px, fund, segs):
    return {v: {d: tuple([fill_leg(r, d, px, fund) for r in leg] for leg in picks[v][d])
                for d in picks[v] if seg_of(d) in segs} for v in VARIANTS}


def trade_rows(filled):
    out = []
    for v in VARIANTS:
        for d in sorted(filled[v]):
            for side, leg in (("L", filled[v][d][0]), ("S", filled[v][d][1])):
                for r in leg:
                    out.append({"D": d.isoformat(), "variant": v, "side": side, "sym": r["sym"], "perp": r["perp"],
                                "x": r["x"], "r1": r["r1"], "entry": r["entry"], "exit": r["exit"], "ret": r["ret"],
                                "fund": r["fund"], "exit_flag": r["exit_flag"]})
    return out


# ---------------------------------------------------------------- nezávislý přepočet z trades (jiná cesta)
def recount_daily(trade_rows_):
    legs = {}
    for t in trade_rows_:
        legs.setdefault(t["variant"], {}).setdefault(t["D"], []).append(t)
    out = {}
    for v, byd in legs.items():
        days = sorted(byd)
        dts = [date.fromisoformat(x) for x in days]
        end = {}
        for x in days:
            g = f = 0.0
            w0, e0 = {}, {}
            for t in byd[x]:
                if t["ret"] in ("", None):
                    continue
                sg = 1.0 if t["side"] == "L" else -1.0
                ret = float(t["ret"])
                g += 0.1 * sg * ret
                f += -0.1 * 0.0003 if t["fund"] in ("", None) else -0.1 * sg * float(t["fund"])
                w0[t["sym"]] = 0.1 * sg
                e0[t["sym"]] = 0.1 * sg * (1 + ret)
            end[x] = e0
            out[(v, x)] = {"gross": g, "fund": f, "w": w0}
        for i, (x, dt) in enumerate(zip(days, dts)):
            prev = end[days[i - 1]] if i > 0 and (dt - dts[i - 1]).days == 1 else {}
            o = out[(v, x)]
            t_open = sum(abs(o["w"].get(s, 0.0) - prev.get(s, 0.0)) for s in set(prev) | set(o["w"]))
            last = i + 1 == len(days) or (dts[i + 1] - dt).days != 1
            o["turn"] = t_open + (sum(abs(z) for z in end[x].values()) if last else 0.0)
            o["net2"] = o["gross"] - 2 * 0.00115 * o["turn"] + o["fund"]
    return out


# ---------------------------------------------------------------- síť (jen Actions)
SRC = {"coinbase_windows": [], "zips": []}


def get_zip(key):
    """Binance Vision zip + .CHECKSUM → (text | None, rec). Neshoda nebo chyba ⇒ None (fail-closed)."""
    url = S.FILES + key
    st, z = S.fetch(url, record=False)
    if st != 200:
        return None, {"key": key, "status": st}
    st2, ck = S.fetch(url + ".CHECKSUM", record=False)
    sha = hashlib.sha256(z).hexdigest()
    exp = ck.decode().split()[0] if st2 == 200 and ck else None
    rec = {"key": key, "status": st, "sha256": sha, "checksum": exp, "match": exp == sha}
    if exp != sha:
        return None, rec
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        return zf.read(zf.namelist()[0]).decode(), rec


def month_index(prefix, pattern):
    _, keys = S.s3_list(prefix, delimiter=False)
    out = {}
    for k in keys:
        m = re.search(pattern, k)
        if m:
            out[m.group(1)] = k
    return out


def coinbase_6h(base, start):
    m = f"{base}-USD"
    out, audit = [], []
    for a, b in S.coinbase_windows(start, D1, CB_WIN_DAYS):
        st, body = S.fetch(CB_6H.format(m=m, a=a.isoformat() + "T00:00:00Z", b=b.isoformat() + "T23:59:59Z"), record=False)
        time.sleep(0.15)
        page, ok = None, False
        if st == 200:
            try:
                page = json.loads(body or b"[]")
                ok = cb_schema_ok(page)
            except ValueError:
                ok = False
        audit.append({"base": base, "a": a.isoformat(), "b": b.isoformat(), "status": st, "schema_ok": ok,
                      "n": len(page) if ok else 0, "sha256": hashlib.sha256(body or b"").hexdigest()})
        if ok:
            out += page
    return out, audit


def _job_coinbase(row):
    b, first = row
    start = max(CB_FROM, (date.fromisoformat(first) - timedelta(days=1)) if first else CB_FROM)
    raw, audit = coinbase_6h(b, start)
    h = parse_cb6h(raw)
    bad = [w for w in audit if not w["schema_ok"]]
    for w in bad:  # okno s chybou ⇒ dny neznámé (vyřadit), ne nula
        a, z = date.fromisoformat(w["a"]), date.fromisoformat(w["b"])
        for d in list(h):
            if a <= d <= z:
                del h[d]
    return b, h, audit


def _job_1d(job):
    root, sym, months = job
    idx = month_index(f"{root}{sym}/1d/", r"-1d-(\d{4}-\d{2})\.zip$")
    data, recs = {}, []
    for m in sorted(months):
        if m in idx:
            text, rec = get_zip(idx[m])
            recs.append(rec)
            if text:
                data.update(parse_1d(text))
    return sym, data, recs


def _job_1m(job):
    perp, months = job
    idx = month_index(f"{UM}{perp}/1m/", r"-1m-(\d{4}-\d{2})\.zip$")
    px, recs = {}, []
    for m in sorted(months):
        if m in idx:
            text, rec = get_zip(idx[m])
            recs.append(rec)
            if text:
                px.update(parse_1m(text))
    return perp, px, recs


def _job_funding(job):
    perp, months = job
    idx = month_index(f"{FR}{perp}/", r"-fundingRate-(\d{4}-\d{2})\.zip$")
    ev, have, recs = [], set(), []
    for m in sorted(months):
        if m in idx:
            text, rec = get_zip(idx[m])
            recs.append(rec)
            if text:
                ev += parse_funding(text)
                have.add(m)
    ev.sort()
    return perp, ev, have, recs


def months_between(a, b):
    out, d = set(), date(a.year, a.month, 1)
    while d <= b:
        out.add(mkey(d))
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return out


def load_universe(path=COINS):
    with open(path, newline="") as f:
        rows = [r for r in csv.DictReader(f) if int(r["cb_candles"] or 0) > 0 and r["perp_symbol"].strip()]
    return {r["base"]: (r["cb_first"], r["perp_symbol"].split()) for r in rows}


def fetch_prices(picks, segs, ex):
    need = {}
    for v in VARIANTS:
        for d, (lo, sh) in picks[v].items():
            if seg_of(d) not in segs:
                continue
            for r in lo + sh:
                need.setdefault(r["perp"], set()).update({mkey(d + timedelta(days=1)), mkey(d + timedelta(days=2))})
    px, fund = {}, {}
    for perp, p, recs in ex.map(_job_1m, sorted(need.items())):
        px[perp] = p
        SRC["zips"] += recs
    for perp, ev, have, recs in ex.map(_job_funding, sorted(need.items())):
        fund[perp] = (ev, have)
        SRC["zips"] += recs
    return px, fund


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    t0 = datetime.now(timezone.utc).isoformat()
    uni = load_universe()
    perps_of = {b: v[1] for b, v in uni.items()}
    print(f"univerzum {len(uni)} bází", flush=True)
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        cb = {}
        with cf.ThreadPoolExecutor(2) as ex_cb:  # Coinbase: šetrně (veřejný limit ~10 req/s)
            for b, h, audit in ex_cb.map(_job_coinbase, sorted((b, v[0]) for b, v in uni.items())):
                if h:
                    cb[b] = h
                SRC["coinbase_windows"] += audit
        print(f"coinbase {len(cb)} bází, oken {len(SRC['coinbase_windows'])}", flush=True)
        spot_jobs = [(S.SPOT, f"{b}USDT", months_between(min(h) - timedelta(days=1), max(h))) for b, h in cb.items()]
        bn = {}
        for sym, data, recs in ex.map(_job_1d, spot_jobs):
            bn[sym[:-4]] = data
            SRC["zips"] += recs
        perp_jobs = []
        for b, h in cb.items():
            for p in perps_of[b]:
                perp_jobs.append((UM, p, months_between(min(h), max(h) + timedelta(days=2))))
        perp1d = {}
        for sym, data, recs in ex.map(_job_1d, perp_jobs):
            perp1d[sym] = data
            SRC["zips"] += recs
        signal, sstats = {}, {}
        d = D0
        while d <= D1:
            rows, st = day_signal(d, cb, bn, perp1d, perps_of)
            signal[d], sstats[d] = rows, st
            d += timedelta(days=1)
        picks, reasons, betas = build_picks(signal)
        with gzip.open(f"{outdir}/signal.csv.gz", "wt", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["D", "seg", "sym", "perp", "x", "r1", "n_tradable", "median_p"])
            for d in sorted(signal):
                for r in signal[d]:
                    w.writerow([d.isoformat(), seg_of(d), r["sym"], r["perp"], repr(r["x"]),
                                "" if r["r1"] is None else repr(r["r1"]), len(signal[d]), repr(sstats[d]["median_p"])])
        # fáze 1: jen ladění
        px, fund = fetch_prices(picks, ("lad",), ex)
        filled = materialize(picks, px, fund, ("lad",))
        daily = {v: simulate_variant(filled[v]) for v in VARIANTS}
        ok_pre, _, _ = pre_gates(daily)
        segs = ("lad",)
        if ok_pre:  # fáze 2: validace + holdout až po G0 + G0R
            segs = ("lad", "val", "hold")
            px2, fund2 = fetch_prices(picks, ("val", "hold"), ex)
            for k, v in px2.items():
                px.setdefault(k, {}).update(v)
            for k, (ev, have) in fund2.items():
                e0, h0 = fund.get(k, ([], set()))
                fund[k] = (sorted(set(e0) | set(ev)), h0 | have)
            filled = materialize(picks, px, fund, segs)
            daily = {v: simulate_variant(filled[v]) for v in VARIANTS}
    trades = trade_rows(filled)
    bench = {}
    for d in sorted(signal):
        if seg_of(d) not in segs or len(signal[d]) < MIN_TRADABLE:
            continue
        e1 = d + timedelta(days=1)
        rr = [perp1d[r["perp"]][e1][1] / perp1d[r["perp"]][e1][0] - 1 for r in signal[d]
              if e1 in perp1d.get(r["perp"], {}) and perp1d[r["perp"]][e1][0] > 0]
        if rr:
            bench[d] = sum(rr) / len(rr)
    prim = [t for t in trades if t["variant"] == "primary"]
    n_legs = len(prim)
    nf = sum(1 for t in prim if t["exit_flag"] == "no_fill")
    flags = sum(1 for t in prim if t["exit_flag"] in ("forced", "unresolved", "no_exit"))
    fb = sum(1 for t in prim if t["ret"] is not None and t["fund"] is None)
    cols = ["D", "variant", "side", "sym", "perp", "x", "r1", "entry", "exit", "ret", "fund", "exit_flag"]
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
    cbw = SRC["coinbase_windows"]
    cb_err = sum(1 for x in cbw if not x["schema_ok"] and x["status"] != 404) / len(cbw) if cbw else 1.0
    zips = SRC["zips"]
    data_ok = {"checksum_all": all(z.get("match", True) for z in zips if z.get("status") == 200),
               "cb_window_err_le_1pct": cb_err <= LIMITS["cb_err"],
               "no_fill_le_2pct": n_legs > 0 and nf / n_legs <= LIMITS["no_fill"],
               "forced_unresolved_le_1pct": n_legs > 0 and flags / n_legs <= LIMITS["flags"],
               "funding_fallback_le_10pct": n_legs > 0 and fb / n_legs <= LIMITS["fallback"],
               "recount_le_1e-9": err <= 1e-9}
    res = evaluate(daily, bench, data_ok)
    descr = {}
    for v in VARIANTS:
        for s in res["opened"]:
            dd = [daily[v][d] for d in sorted(daily[v]) if seg_of(d) == s]
            descr[f"{v}_{s}"] = {**seg_stats(dd, "net2"),
                                 "mean_net2_full_rt": (sum(x["net2_full_rt"] for x in dd) / len(dd)) if dd else None}
    yearly = {}
    for d, st in sstats.items():
        y = yearly.setdefault(str(d.year), {"valid": 0, "stale": 0, "mismatch": 0, "no_perp": 0, "eligible_days": 0,
                                            "median_p_sum": 0.0, "median_p_n": 0})
        for k in ("valid", "stale", "mismatch", "no_perp"):
            y[k] += st[k]
        y["eligible_days"] += int(len(signal[d]) >= MIN_TRADABLE)
        if st["median_p"] is not None:
            y["median_p_sum"] += st["median_p"]
            y["median_p_n"] += 1
    btc = [perp1d["BTCUSDT"][d + timedelta(days=1)] for d in bench if d + timedelta(days=1) in perp1d.get("BTCUSDT", {})]
    res.update({
        "protocol": "research/xs_coinbase_premium_bt/PROTOCOL.md", "started": t0,
        "finished": datetime.now(timezone.utc).isoformat(), "run_id": os.environ.get("GITHUB_RUN_ID"),
        "universe": len(uni), "cb_bases": len(cb), "cb_windows": len(cbw), "cb_window_err_rate": cb_err,
        "zips_total": len(zips), "zips_checksum_fail": sum(1 for z in zips if z.get("status") == 200 and not z.get("match")),
        "legs_primary": n_legs, "no_fill": nf, "exit_flags": flags, "funding_fallback": fb, "recount_max_err": err,
        "reasons_no_trade": reasons, "beta_mean": (sum(betas.values()) / len(betas)) if betas else None,
        "descr": descr, "signal_yearly": yearly,
        "bench_mean": {s: (lambda v: sum(v) / len(v) if v else None)([bench[d] for d in bench if seg_of(d) == s])
                       for s in res["opened"]},
        "btc_perp_1d_log": sum(math.log(c / o) for o, c, _ in btc if o > 0 and c > 0),
        "note": "PAPER backtest; descr = popisně (nevybírá se). N +3 (493 → 496)."})
    with gzip.open(f"{outdir}/sources.json.gz", "wt") as fh:
        json.dump({"started": t0, **SRC}, fh)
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
