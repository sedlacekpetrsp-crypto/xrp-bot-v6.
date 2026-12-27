"""XS_ONCHAIN_ACTIVITY_SHOCK_1D — krok 0 (datový / power / překryvový audit). PAPER research, N +0.

Protokol: research/onchain_activity_step0/PROTOCOL_STEP0.md (FROZEN). Žádné ceny po rozhodnutí, žádné výnosy, žádné PnL.
Univerzum = PIT panel XS_TRADE_SIZE_1D krok 0 (run 50960308124, commit 1a50d0e) beze změny (input/, SHA-256 ve FROZEN.sha256).
Zdroj signálu: Coin Metrics Community API v4 (bez klíče), metrika AdrActCnt, frekvence 1d.
Čistý Python (bez numpy); analýza a nezávislý přepočet jsou dvě oddělené implementace.
"""
import csv
import gzip
import hashlib
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
PANEL = os.path.join(HERE, "input", "panel_xs_trade_size_1a50d0e.csv.gz")
API = "https://community-api.coinmetrics.io/v4"
METRIC = "AdrActCnt"
START, END = "2019-10-01", "2026-11-30"
TOP, MIN_VALID, LEG, TIE, LAGS = 20, 10, 3, 1e-12, 10
GATE_DEV, GATE_HOLD, GATE_RHO = 300.0, 75.0, 0.5
CONTROLS = ("av", "an", "size", "ret1d", "tf5")
EXCLUDE = {"usdc", "usdt", "fdusd", "tusd", "busd", "dai", "usdp", "paxg", "xaut", "eur", "usd1"}
SLEEP = 0.7


# ---------------------------------------------------------------- mapování a příznaky
def base_of(sym):
    """BTCUSDT -> btc; 1000SATSUSDT -> sats; None = vyřazeno (§1)."""
    if not sym.endswith("USDT"):
        return None
    b = sym[:-4]
    if b.startswith("1000") and len(b) > 4:
        b = b[4:]
    b = b.lower()
    if len(b) <= 2 or not b.isascii() or not b.isalnum() or b in EXCLUDE:
        return None
    return b


def aa_feature(series, d):
    """aa = ln A(D−2) − ln průměr A(D−32…D−3); všechny dny přítomné a > 0, jinak None. gr7 popisně."""
    a2 = series.get(d - timedelta(days=2))
    base = [series.get(d - timedelta(days=k)) for k in range(3, 33)]
    if a2 is None or a2 <= 0 or any(v is None or v <= 0 for v in base):
        return None, None
    aa = math.log(a2) - math.log(sum(base) / len(base))
    w1 = [series.get(d - timedelta(days=k)) for k in range(2, 9)]
    w0 = [series.get(d - timedelta(days=k)) for k in range(9, 37)]
    gr7 = None
    if all(v is not None and v > 0 for v in w1 + w0):
        gr7 = math.log(sum(w1) / len(w1)) - math.log(sum(w0) / len(w0))
    return aa, gr7


def day_status(n_univ, vals):
    if n_univ < TOP:
        return "univ_lt20"
    if len(vals) < MIN_VALID:
        return "incomplete"
    s = sorted(vals, reverse=True)
    if abs(s[LEG - 1] - s[LEG]) <= TIE or abs(s[-LEG] - s[-LEG - 1]) <= TIE:
        return "tie"
    return "valid"


def avg_rank(x):
    o = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and x[o[j + 1]] == x[o[i]]:
            j += 1
        for t in range(i, j + 1):
            r[o[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def corr(a, b):
    n = len(a)
    if n < 3:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    if saa <= 0 or sbb <= 0:
        return None
    return sab / math.sqrt(saa * sbb)


# ---------------------------------------------------------------- analýza
def analyze(panel):
    by = {}
    for r in panel:
        by.setdefault(r["D"], []).append(r)
    seg_of = {r["D"]: r["seg"] for r in panel}
    status, vdays = {}, {}
    for d, rows in by.items():
        ok = [r for r in rows if r["valid"] and r["aa"] is not None]
        st = day_status(len(rows), [r["aa"] for r in ok])
        status[d] = st
        if st == "valid":
            vdays[d] = ok
    res = {"segments": {}, "rho_mean": {}, "rho_days": {}}
    for seg in ("dev", "hold"):
        sd = [d for d in status if seg_of[d] == seg]
        cnt = {}
        for d in sd:
            cnt[status[d]] = cnt.get(status[d], 0) + 1
        vd = {d: vdays[d] for d in sd if d in vdays}
        ranks = {}
        for d, rows in vd.items():
            rr = avg_rank([x["aa"] for x in rows])
            n = len(rows)
            ranks[d] = {x["sym"]: (rr[i] - (n + 1) / 2) / ((n - 1) / 2) for i, x in enumerate(rows)}
        rhos = []
        for k in range(1, LAGS + 1):
            a, b = [], []
            for d, m in ranks.items():
                m2 = ranks.get(d + timedelta(days=k))
                if m2:
                    for s, v in m.items():
                        if s in m2:
                            a.append(v)
                            b.append(m2[s])
            rhos.append(corr(a, b) or 0.0)
        acc = 0.0
        for v in rhos:
            if v <= 0:
                break
            acc += v
        n = len(vd)
        res["segments"][seg] = {
            "days": len(sd), "status": cnt, "valid": n, "rho_lags": rhos,
            "neff": min(n, n / (1 + 2 * acc)) if n else 0.0,
            "mean_members_valid": (sum(len(v) for v in vd.values()) / n) if n else None,
            "first_valid": min(vd).isoformat() if vd else None}
    for key in CONTROLS + ("gr7",):
        vals = []
        for rows in vdays.values():
            if any(r[key] is None for r in rows):
                continue
            v = corr(avg_rank([r["aa"] for r in rows]), avg_rank([r[key] for r in rows]))
            if v is not None:
                vals.append(v)
        res["rho_mean"][key] = sum(vals) / len(vals) if vals else None
        res["rho_days"][key] = len(vals)
    cov = {}
    for d, rows in by.items():
        c = sum(1 for r in rows if r["aa"] is not None)
        cov[c] = cov.get(c, 0) + 1
    res["members_with_aa_hist"] = {str(k): cov[k] for k in sorted(cov)}
    res["gate"] = gate(res)
    return res


def gate(res):
    dev, hold, rm = res["segments"]["dev"]["neff"], res["segments"]["hold"]["neff"], res["rho_mean"]
    checks = {"neff_dev>=300": dev >= GATE_DEV, "neff_hold>=75": hold >= GATE_HOLD}
    for k in CONTROLS:
        checks[f"|rho_{k}|<0.5"] = rm[k] is not None and abs(rm[k]) < GATE_RHO
    return {"checks": checks, "verdict": "GO_FREEZE_PROTOCOL" if all(checks.values()) else "NO-GO"}


# ---------------------------------------------------------------- nezávislý přepočet (jiná cesta)
def recount(panel):
    days = sorted({r["D"] for r in panel})
    rows_of = {d: [] for d in days}
    seg_of = {}
    for r in panel:
        rows_of[r["D"]].append(r)
        seg_of[r["D"]] = r["seg"]
    valid = {}
    for d in days:
        rows = rows_of[d]
        if len(rows) < TOP:
            continue
        ok = sorted((r for r in rows if r["valid"] and r["aa"] is not None), key=lambda r: r["sym"])
        if len(ok) < MIN_VALID:
            continue
        c = sorted((r["aa"] for r in ok), reverse=True)
        if c[LEG - 1] - c[LEG] <= TIE or c[-LEG - 1] - c[-LEG] <= TIE:
            continue
        valid[d] = ok
    out = {}
    for seg in ("dev", "hold"):
        vd = [d for d in sorted(valid) if seg_of[d] == seg]
        rk = {}
        for d in vd:
            vals = [r["aa"] for r in valid[d]]
            n = len(vals)
            rr = [sum(1 for w in vals if w < v) + (sum(1 for w in vals if w == v) + 1) / 2 for v in vals]
            rk[d] = {r["sym"]: (rr[i] - (n + 1) / 2) / ((n - 1) / 2) for i, r in enumerate(valid[d])}
        lags, total, stop = [], 0.0, False
        for k in range(1, LAGS + 1):
            a, b = [], []
            for d in vd:
                o = rk.get(d + timedelta(days=k))
                if o:
                    for s in sorted(rk[d]):
                        if s in o:
                            a.append(rk[d][s])
                            b.append(o[s])
            v = corr(a, b) or 0.0
            lags.append(v)
            if v <= 0:
                stop = True
            if not stop:
                total += v
        out[seg] = {"valid": len(vd), "neff": min(len(vd), len(vd) / (1 + 2 * total)) if vd else 0.0}
    for key in CONTROLS:
        vals = []
        for d in sorted(valid):
            rows = valid[d]
            if any(r[key] is None for r in rows):
                continue
            x = [r["aa"] for r in rows]
            y = [r[key] for r in rows]
            rx = [sum(1 for w in x if w < v) + (sum(1 for w in x if w == v) + 1) / 2 for v in x]
            ry = [sum(1 for w in y if w < v) + (sum(1 for w in y if w == v) + 1) / 2 for v in y]
            v = corr(rx, ry)
            if v is not None:
                vals.append(v)
        out[f"rho_{key}"] = sum(vals) / len(vals) if vals else None
    return out


# ---------------------------------------------------------------- I/O
def _f(x):
    return None if x in ("", None) else float(x)


def read_universe(path=PANEL):
    rows = []
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            rows.append({"D": date.fromisoformat(r["D"]), "seg": r["seg"], "rank": int(r["rank"]), "sym": r["sym"],
                         "valid": r["valid"] == "1", **{k: _f(r[k]) for k in CONTROLS}})
    return rows


COLS = ["D", "seg", "rank", "sym", "valid", "aa", "gr7"] + list(CONTROLS)


def write_panel(path, panel):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in panel:
            w.writerow([r["D"].isoformat(), r["seg"], r["rank"], r["sym"], int(r["valid"])]
                       + ["" if r.get(k) is None else repr(r[k]) for k in COLS[5:]])


def read_panel(path):
    out = []
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            out.append({"D": date.fromisoformat(r["D"]), "seg": r["seg"], "rank": int(r["rank"]), "sym": r["sym"],
                        "valid": r["valid"] == "1", **{k: _f(r[k]) for k in COLS[5:]}})
    return out


def http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "xrp-bot-v6-paper-research/1.0"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
                return resp.status, body
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(6 * (attempt + 1))
                continue
            return e.code, e.read()
        except Exception as e:  # síť
            if attempt == 3:
                return -1, repr(e).encode()
            time.sleep(5)
    return -1, b""


def fetch_asset(asset, log):
    q = urllib.parse.urlencode({"assets": asset, "metrics": METRIC, "frequency": "1d", "start_time": START,
                                "end_time": END, "page_size": 10000})
    url = f"{API}/timeseries/asset-metrics?{q}"
    series, h = {}, hashlib.sha256()
    while url:
        time.sleep(SLEEP)
        st, body = http_json(url)
        log.append({"asset": asset, "status": st, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
        if st != 200:
            return None, st, None
        h.update(body)
        j = json.loads(body)
        for row in j.get("data", []):
            v = row.get(METRIC)
            if v not in (None, ""):
                series[date.fromisoformat(row["time"][:10])] = float(v)
        url = j.get("next_page_url")
    return series, 200, h.hexdigest()


def fetch_name(asset, log):
    time.sleep(SLEEP)
    st, body = http_json(f"{API}/catalog/assets?" + urllib.parse.urlencode({"assets": asset}))
    log.append({"asset": asset, "kind": "catalog", "status": st, "bytes": len(body)})
    if st != 200:
        return None
    try:
        d = json.loads(body).get("data", [])
        return d[0].get("full_name") if d else None
    except Exception:
        return None


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    uni = read_universe()
    syms = sorted({r["sym"] for r in uni})
    bases = {s: base_of(s) for s in syms}
    log, series, srcs = [], {}, {}
    for s in syms:
        b = bases[s]
        if b is None:
            srcs[s] = {"base": None, "status": "excluded"}
            continue
        ser, st, sha = fetch_asset(b, log)
        if ser:
            series[s] = ser
            srcs[s] = {"base": b, "status": st, "days": len(ser), "first": min(ser).isoformat(),
                       "last": max(ser).isoformat(), "sha256_pages": sha, "full_name": fetch_name(b, log)}
        else:
            srcs[s] = {"base": b, "status": st, "days": 0}
    panel = []
    for r in uni:
        aa, gr7 = aa_feature(series.get(r["sym"], {}), r["D"])
        panel.append({**r, "aa": aa, "gr7": gr7})
    write_panel(os.path.join(outdir, "panel.csv.gz"), panel)
    with gzip.open(os.path.join(outdir, "sources.json.gz"), "wt") as f:
        json.dump({"symbols": srcs, "http_log": log}, f, indent=1)
    res = analyze(read_panel(os.path.join(outdir, "panel.csv.gz")))
    res["coverage"] = {"symbols": len(syms), "excluded": sum(1 for v in srcs.values() if v["status"] == "excluded"),
                       "with_series": len(series),
                       "status_counts": _counts(v["status"] for v in srcs.values())}
    res["panel_input_sha256"] = hashlib.sha256(open(PANEL, "rb").read()).hexdigest()
    with open(os.path.join(outdir, "step0.json"), "w") as f:
        json.dump(res, f, indent=1, default=str)
    print(json.dumps({"gate": res["gate"], "segments": res["segments"], "rho_mean": res["rho_mean"],
                      "coverage": res["coverage"]}, indent=1, default=str))


def _counts(it):
    c = {}
    for x in it:
        c[str(x)] = c.get(str(x), 0) + 1
    return c


def do_recount(outdir):
    panel = read_panel(os.path.join(outdir, "panel.csv.gz"))
    rc = recount(panel)
    res = json.load(open(os.path.join(outdir, "step0.json")))
    diffs = {}
    for seg in ("dev", "hold"):
        diffs[f"{seg}_valid"] = rc[seg]["valid"] - res["segments"][seg]["valid"]
        diffs[f"{seg}_neff"] = rc[seg]["neff"] - res["segments"][seg]["neff"]
    for k in CONTROLS:
        a, b = rc[f"rho_{k}"], res["rho_mean"][k]
        diffs[f"rho_{k}"] = 0.0 if a is None and b is None else (999.0 if a is None or b is None else a - b)
    ok = all(abs(v) <= 1e-9 for v in diffs.values())
    json.dump({"recount": rc, "diffs": diffs, "match": ok}, open(os.path.join(outdir, "recount.json"), "w"), indent=1)
    print("recount", "MATCH" if ok else "MISMATCH", diffs)
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    cmd, out = sys.argv[1], sys.argv[sys.argv.index("--outdir") + 1]
    {"run": run, "recount": do_recount}[cmd](out)
