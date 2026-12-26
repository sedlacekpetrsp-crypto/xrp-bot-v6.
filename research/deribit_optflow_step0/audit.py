"""DERIBIT_OPTION_FLOW_1D — krok 0 (datový / power / překryvový audit). Výhradně PAPER, N +0, žádné výnosy ani PnL.

Implementuje ZMRAZENÝ research/deribit_optflow_step0/PROTOCOL_STEP0.md. Čistý Python (bez numpy), aby recount byl nezávislý.
Použití (jen GitHub Actions): python -I research/deribit_optflow_step0/audit.py run|recount --outdir DIR
"""
import concurrent.futures as cf
import csv
import gzip
import hashlib
import io
import json
import math
import sys
import threading
import time
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone

ASSETS = ("BTC", "ETH")
D0, D1 = date(2019, 7, 1), date(2026, 11, 30)          # formační dny
FETCH0 = D0 - timedelta(days=92)                       # opční dny D−91 … (báze z)
BASE_DAYS, BASE_MIN = 90, 60
MIN_TRADES = 100
Z_TH = 1.0
LAGS = 10
HOLD_FRAC = 0.20
GATE_COV, GATE_DEV, GATE_HOLD, GATE_RHO, MIN_PAIRS = 0.95, 300, 75, 0.5, 100
CONTROLS = ("ret1d", "ret5d", "rng", "tf1d", "tbuy_opt")   # DODATEK 1: přejmenováno z dvol_opt (jen taker-buy notional)
COLS = ["asset", "D", "seg", "state", "n_trades", "CB", "PB", "block", "flow", "z", "s"] + list(CONTROLS)
VERIFY_DAYS, VERIFY_SEED = 20, 20261227                 # DODATEK 1: nezávislá hodinová kontrola úplnosti
DERIBIT = ("https://history.deribit.com/api/v2/public/get_last_trades_by_currency_and_time"
           "?currency={c}&kind=option&start_timestamp={s}&end_timestamp={e}&count=1000&sorting=asc")
BINANCE = "https://data.binance.vision/data/spot/monthly/klines/{sym}/1d/{sym}-1d-{y}-{m:02d}.zip"
DAY_MS = 86_400_000
TOL = 1e-9


def day_ms(d):
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def days(a, b):
    out, d = [], a
    while d <= b:
        out.append(d)
        d += timedelta(days=1)
    return out


def segment(d):
    """Holdout = posledních 20 % kalendářních dní D0 … D1."""
    n = (D1 - D0).days + 1
    cut = D0 + timedelta(days=n - int(round(n * HOLD_FRAC)))
    return "hold" if d >= cut else "dev"


# ---------------------------------------------------------------- agregace (offline, testované)
def opt_type(instrument):
    t = instrument.rsplit("-", 1)[-1]
    return t if t in ("C", "P") else None


def valid_trade(t):
    """DODATEK 1: fail-closed schéma jednoho obchodu."""
    try:
        tid, ts = t["trade_id"], t["timestamp"]
        if not isinstance(tid, str) or not tid or isinstance(ts, bool) or not isinstance(ts, int):
            return False
        if t["direction"] not in ("buy", "sell") or opt_type(t["instrument_name"]) is None:
            return False
        amount, idx = float(t["amount"]), float(t["index_price"])
        return math.isfinite(amount) and math.isfinite(idx) and amount > 0 and idx > 0
    except (KeyError, TypeError, ValueError):
        return False


def aggregate(trades, start_ms, end_ms):
    """Obchody jednoho dne → dict (deduplikace trade_id, jen [start, end)). Vadný záznam ⇒ None (den neúplný)."""
    seen, cb, pb, blk, n = set(), 0.0, 0.0, 0.0, 0
    for t in trades:
        if not valid_trade(t):
            return None
        tid, ts = t["trade_id"], t["timestamp"]
        if tid in seen or not (start_ms <= ts < end_ms):
            continue
        seen.add(tid)
        n += 1
        if t["direction"] != "buy":
            continue
        notional = float(t["amount"]) * float(t["index_price"])
        if opt_type(t["instrument_name"]) == "C":
            cb += notional
        else:
            pb += notional
        if t.get("block_trade_id"):
            blk += notional
    ids = sorted(seen)
    return {"n_trades": n, "CB": cb, "PB": pb, "block": blk,
            "ids_sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest(), "ids": ids}


def flow_of(cb, pb):
    return (cb - pb) / (cb + pb) if cb + pb > 0 else None


def zscores(flows, dlist):
    """flows: {den formace D: flow nebo None}. z(D) z platných D−91 … D−2."""
    out = {}
    for d in dlist:
        f = flows.get(d)
        if f is None:
            out[d] = None
            continue
        base = [flows.get(d - timedelta(days=k)) for k in range(2, BASE_DAYS + 2)]
        base = [x for x in base if x is not None]
        if len(base) < BASE_MIN:
            out[d] = None
            continue
        m = sum(base) / len(base)
        sd = math.sqrt(sum((x - m) ** 2 for x in base) / (len(base) - 1))
        out[d] = (f - m) / sd if sd > 0 else None
    return out


def autocorr(x, k):
    n = len(x)
    if n <= k + 1:
        return 0.0
    m = sum(x) / n
    den = sum((v - m) ** 2 for v in x)
    if den == 0:
        return 0.0
    return sum((x[i] - m) * (x[i + k] - m) for i in range(n - k)) / den


def n_eff(s):
    """s = řada {−1,0,+1} v kalendářním pořadí; N_act sníženo o persistenci (useknutí na prvním ρ ≤ 0)."""
    n_act = sum(1 for v in s if v != 0)
    acc = 0.0
    for k in range(1, LAGS + 1):
        r = autocorr(s, k)
        if r <= 0:
            break
        acc += r
    return min(float(n_act), n_act / (1 + 2 * acc)) if n_act else 0.0


def _ranks(v):
    idx = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[idx[j + 1]] == v[idx[i]]:
            j += 1
        for k in range(i, j + 1):
            r[idx[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def _pearson(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    if sa == 0 or sb == 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def spearman(a, b):
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(pairs) < MIN_PAIRS:
        return None
    return _pearson(_ranks([p[0] for p in pairs]), _ranks([p[1] for p in pairs]))


# ---------------------------------------------------------------- statistiky z panelu (sdílí run i recount)
def _f(v):
    return None if v in (None, "", "None") else float(v)


def stats(rows):
    """rows: list dictů s klíči COLS (hodnoty str nebo čísla). Vrací souhrn + verdikt (DODATEK 1)."""
    out = {"assets": {}, "gates": {}}
    cov_ok, rho_ok = True, True
    sig = {}
    for a in ASSETS:
        ra = sorted((r for r in rows if r["asset"] == a), key=lambda r: str(r["D"]))
        st = {}
        for seg in ("dev", "hold"):
            rs = [r for r in ra if r["seg"] == seg]
            states = {}
            for r in rs:
                states[r["state"]] = states.get(r["state"], 0) + 1
            n = len(rs)
            complete = n - states.get("incomplete", 0)
            s = [int(float(r["s"])) for r in rs]
            cov = complete / n if n else 0.0
            cov_ok = cov_ok and cov >= GATE_COV
            tb = sum(_f(r["CB"]) + _f(r["PB"]) for r in rs if r["state"] != "incomplete")
            bl = sum(_f(r["block"]) for r in rs if r["state"] != "incomplete")
            st[seg] = {"days": n, "states": states, "coverage": cov, "active": sum(1 for v in s if v),
                       "long": sum(1 for v in s if v > 0), "short": sum(1 for v in s if v < 0),
                       "n_eff_asset_descriptive": n_eff(s), "block_share": (bl / tb) if tb > 0 else None}
            for r in rs:
                sig.setdefault((seg, str(r["D"])), {})[a] = int(float(r["s"]))
        for seg in ("dev", "hold"):
            valid = [r for r in ra if r["state"] == "valid" and r["seg"] == seg]
            z = [_f(r["z"]) for r in valid]
            rho = {k: spearman(z, [_f(r[k]) for r in valid]) for k in CONTROLS}
            if seg == "dev":
                for v in rho.values():
                    rho_ok = rho_ok and v is not None and abs(v) < GATE_RHO
                st["rho_dev_gate"] = rho
            else:
                st["rho_hold_reused_descriptive"] = rho
        out["assets"][a] = st
    neff, pooled = {}, {}
    for seg in ("dev", "hold"):
        ds = sorted(d for (sg, d) in sig if sg == seg)
        sb = [sig[(seg, d)].get("BTC", 0) for d in ds]
        se = [sig[(seg, d)].get("ETH", 0) for d in ds]
        p = [x + y for x, y in zip(sb, se)]
        any_act = [1 if (x or y) else 0 for x, y in zip(sb, se)]
        n_act = sum(any_act)
        acc = 0.0
        for k in range(1, LAGS + 1):
            r = autocorr(p, k)
            if r <= 0:
                break
            acc += r
        neff[seg] = min(float(n_act), n_act / (1 + 2 * acc)) if n_act else 0.0
        both = sum(1 for x, y in zip(sb, se) if x and y)
        pooled[seg] = {"days_any_active": n_act, "days_both_active": both,
                       "both_same_direction": sum(1 for x, y in zip(sb, se) if x and y and x == y),
                       "rho_sBTC_sETH": _pearson([float(x) for x in sb], [float(y) for y in se]) if len(ds) > 2 else None}
    out["n_eff"] = neff
    out["pooled_calendar"] = pooled
    if not cov_ok:
        verdict = "DATA_NO-GO"
    elif neff["dev"] < GATE_DEV or neff["hold"] < GATE_HOLD:
        verdict = "POWER_NO-GO"
    elif not rho_ok:
        verdict = "OVERLAP_NO-GO"
    else:
        verdict = "GO_FREEZE_PROTOCOL"
    out["gates"] = {"D1_coverage": cov_ok, "P1_power": neff["dev"] >= GATE_DEV and neff["hold"] >= GATE_HOLD,
                    "P5_overlap": rho_ok}
    out["verdict"] = verdict
    return out


def parse_binance_1d(text):
    """Spot 1d CSV → {date: (high, low, close, quote_volume, taker_buy_quote)}."""
    out = {}
    for line in text.splitlines():
        p = line.split(",")
        if len(p) < 11 or not p[0].strip().isdigit():
            continue
        ms = int(p[0])
        if ms > 10 ** 14:                                  # μs (Binance Vision od 2025)
            ms //= 1000
        d = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date()
        out[d] = (float(p[2]), float(p[3]), float(p[4]), float(p[7]), float(p[10]))
    return out


def controls(spot, opt_tot, d):
    """Kontroly pro den formace d (jen data ≤ d−1)."""
    def c(k):
        v = spot.get(d - timedelta(days=k))
        return v[2] if v and v[2] > 0 else None
    out = {k: None for k in CONTROLS}
    c1, c2, c6 = c(1), c(2), c(6)
    if c1 and c2:
        out["ret1d"] = math.log(c1 / c2)
    if c1 and c6:
        out["ret5d"] = math.log(c1 / c6)
    y = spot.get(d - timedelta(days=1))
    if y and y[1] > 0 and y[0] > 0:
        out["rng"] = math.log(y[0] / y[1])
        if y[3] > 0:
            out["tf1d"] = y[4] / y[3] - 0.5
    cur = opt_tot.get(d)
    base = [opt_tot.get(d - timedelta(days=k)) for k in range(2, 32)]
    if cur and cur > 0 and all(b is not None and b > 0 for b in base):
        out["tbuy_opt"] = math.log(cur / (sum(base) / len(base)))
    return out


def build_rows(asset, opt, spot, dlist):
    """opt: {den obchodování t: agregát nebo None (neúplný)}; formační den D používá t = D−1."""
    flows, tot = {}, {}
    for d in days(FETCH0 + timedelta(days=1), D1):
        g = opt.get(d - timedelta(days=1))
        ok = g is not None and g["n_trades"] >= MIN_TRADES
        flows[d] = flow_of(g["CB"], g["PB"]) if ok else None
        tot[d] = (g["CB"] + g["PB"]) if g is not None else None
    zs = zscores(flows, dlist)
    rows = []
    for d in dlist:
        g = opt.get(d - timedelta(days=1))
        if g is None:
            state = "incomplete"
        elif g["n_trades"] < MIN_TRADES or flows[d] is None:
            state = "thin"
        elif zs[d] is None:
            state = "no_base"
        else:
            state = "valid"
        z = zs[d] if state == "valid" else None
        s = 0 if z is None or abs(z) < Z_TH else (1 if z > 0 else -1)
        row = {"asset": asset, "D": d.isoformat(), "seg": segment(d), "state": state,
               "n_trades": g["n_trades"] if g else 0, "CB": g["CB"] if g else 0.0, "PB": g["PB"] if g else 0.0,
               "block": g["block"] if g else 0.0,
               "flow": flows[d], "z": z, "s": s}
        row.update(controls(spot, tot, d))
        rows.append(row)
    return rows


# ---------------------------------------------------------------- síť (jen Actions)
_lock = threading.Lock()
_last = [0.0]


def _get(url, tries=6):
    for i in range(tries):
        with _lock:                                        # ≤ ~12 požadavků/s celkem
            wait = _last[0] + 0.085 - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "xrp-bot-v6-research-paper/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:                             # noqa: BLE001
            if getattr(e, "code", None) == 404:
                return None
            time.sleep(2 ** i)
    raise RuntimeError("fetch failed: " + url)


def fetch_window(c, s, e):
    """Obchody [s, e) se stránkováním po čase (včetně), fail closed: (agregát|None, hashe stránek)."""
    trades, hashes, start = [], [], s
    try:
        for _ in range(2000):
            raw = _get(DERIBIT.format(c=c, s=start, e=e - 1))
            if raw is None:
                return None, hashes
            hashes.append(hashlib.sha256(raw).hexdigest())
            res = json.loads(raw)["result"]
            page, more = res["trades"], res["has_more"]
            if not isinstance(page, list) or not isinstance(more, bool):
                return None, hashes
            trades.extend(page)
            if not more:
                g = aggregate(trades, s, e)
                if g is None:
                    return None, hashes
                g["pages"] = len(hashes)
                return g, hashes
            if not page or not valid_trade(page[-1]):
                return None, hashes
            last = page[-1]["timestamp"]
            if last <= start:                              # žádný posun (zacyklení na stejném ms) ⇒ fail closed
                return None, hashes
            start = last
        return None, hashes
    except Exception:                                      # noqa: BLE001
        return None, hashes


def fetch_day(c, d):
    return fetch_window(c, day_ms(d), day_ms(d) + DAY_MS)


def verify_day_hourly(c, d, ids):
    """DODATEK 1: nezávislá cesta stránkování (24 hodinových oken) ⇒ shoda množiny trade_id se stažením po dni."""
    got = set()
    for h in range(24):
        s = day_ms(d) + h * 3_600_000
        g, _ = fetch_window(c, s, s + 3_600_000)
        if g is None:
            return False
        got.update(g["ids"])
    return got == set(ids)


def fetch_spot(asset):
    sym, out, src = asset + "USDT", {}, []
    y, m = 2019, 3
    while (y, m) <= (2026, 11):
        url = BINANCE.format(sym=sym, y=y, m=m)
        raw = _get(url)
        chk = _get(url + ".CHECKSUM")
        h = hashlib.sha256(raw).hexdigest() if raw else None
        ok = bool(raw and chk and chk.decode().split()[0] == h)
        src.append({"url": url, "sha256": h, "checksum_ok": ok})
        if ok:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                out.update(parse_binance_1d(z.read(z.namelist()[0]).decode()))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out, src


def write_panel(path, rows):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r[k] is None else r[k]) for k in COLS})


def read_panel(path):
    with gzip.open(path, "rt", newline="") as f:
        return list(csv.DictReader(f))


def run(outdir):
    import os
    os.makedirs(outdir, exist_ok=True)
    dlist = days(D0, D1)
    tdays = days(FETCH0, D1 - timedelta(days=1))
    sources, rows, desc = {"deribit": {}, "binance": {}}, [], {}
    verify, verify_ok = {}, True
    for a in ASSETS:
        opt = {}
        with cf.ThreadPoolExecutor(6) as ex:
            futs = {ex.submit(fetch_day, a, d): d for d in tdays}
            for f in cf.as_completed(futs):
                d = futs[f]
                g, hs = f.result()
                opt[d] = g
                sources["deribit"][f"{a}:{d.isoformat()}"] = {"pages": hs, "complete": g is not None,
                                                              "n_ids": len(g["ids"]) if g else None,
                                                              "ids_sha256": g["ids_sha256"] if g else None}
        import random
        sample = sorted(random.Random(VERIFY_SEED).sample([d for d in tdays if opt.get(d)], VERIFY_DAYS)) \
            if sum(1 for d in tdays if opt.get(d)) >= VERIFY_DAYS else []
        ver = {d.isoformat(): verify_day_hourly(a, d, opt[d]["ids"]) for d in sample}
        verify[a] = {"days": len(ver), "match": sum(ver.values()), "detail": ver}
        verify_ok = verify_ok and len(ver) == VERIFY_DAYS and all(ver.values())
        for g in opt.values():
            if g:
                g.pop("ids", None)
        spot, src = fetch_spot(a)
        sources["binance"][a] = src
        rows += build_rows(a, opt, spot, dlist)
        good = [g for g in opt.values() if g]
        nt = sorted(g["n_trades"] for g in good)
        notional = sum(g["CB"] + g["PB"] for g in good)
        desc[a] = {"trade_days_fetched": len(tdays), "trade_days_complete": len(good),
                   "median_trades_per_day": nt[len(nt) // 2] if nt else None,
                   "pages_total": sum(g["pages"] for g in good),
                   "block_share_taker_buy_notional": (sum(g["block"] for g in good) / notional) if notional else None,
                   "spot_months_checksum_ok": sum(1 for x in src if x["checksum_ok"]), "spot_months": len(src)}
    write_panel(f"{outdir}/panel.csv.gz", rows)
    res = stats(read_panel(f"{outdir}/panel.csv.gz"))
    res["completeness_verify"] = {"ok": verify_ok, "assets": verify}
    if not verify_ok and res["verdict"] != "DATA_NO-GO":
        res["verdict"] = "DATA_NO-GO"                       # DODATEK 1: nezávislá kontrola úplnosti selhala
        res["gates"]["D1_coverage"] = False
    zb = {r["D"]: _f(r["z"]) for r in rows if r["asset"] == "BTC"}
    ze = {r["D"]: _f(r["z"]) for r in rows if r["asset"] == "ETH"}
    common = sorted(set(zb) & set(ze))
    res["descriptive"] = {"assets": desc, "rho_zBTC_zETH": spearman([zb[d] for d in common], [ze[d] for d in common]),
                          "z_lag1_autocorr": {a: autocorr([_f(r["z"]) for r in rows if r["asset"] == a and r["z"] is not None], 1)
                                              for a in ASSETS}}
    res["protocol"] = "research/deribit_optflow_step0/PROTOCOL_STEP0.md (+ DODATEK 1)"
    res["generated_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(f"{outdir}/step0.json", "w") as f:
        json.dump(res, f, indent=2, sort_keys=True, default=str)
    with gzip.open(f"{outdir}/sources.json.gz", "wt") as f:
        json.dump(sources, f, sort_keys=True)
    print(json.dumps({"verdict": res["verdict"], "n_eff": res["n_eff"], "gates": res["gates"]}))


def _cmp(a, b, path=""):
    if isinstance(a, dict):
        return all(_cmp(a[k], b.get(k), f"{path}.{k}") for k in a)
    if isinstance(a, float) or isinstance(b, float):
        if a is None or b is None:
            return a is None and b is None
        return abs(a - b) <= TOL
    return a == b


def recount(outdir):
    rows = read_panel(f"{outdir}/panel.csv.gz")
    mine = stats(rows)
    with open(f"{outdir}/step0.json") as f:
        theirs = json.load(f)
    if not theirs.get("completeness_verify", {}).get("ok", False) and mine["verdict"] != "DATA_NO-GO":
        mine["verdict"] = "DATA_NO-GO"                      # verifikace úplnosti je síťová, přebírá se ze step0.json
        mine["gates"]["D1_coverage"] = False
    keys = ("assets", "n_eff", "pooled_calendar", "gates", "verdict")
    ok = all(_cmp(mine[k], theirs[k]) for k in keys)
    with open(f"{outdir}/recount.json", "w") as f:
        json.dump({"match": ok, "verdict": mine["verdict"], "n_eff": mine["n_eff"]}, f, indent=2)
    print("recount", "MATCH" if ok else "MISMATCH")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    cmd = sys.argv[1]
    out = sys.argv[sys.argv.index("--outdir") + 1]
    {"run": run, "recount": recount}[cmd](out)
