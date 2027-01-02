"""XS_COINBASE_PREMIUM_1D — krok 0: datový / power / překryvový audit (PROTOCOL_STEP0.md, FROZEN před daty). PAPER.

Šablona: XS_KOREAN_PREMIUM_1D krok 0 (PR #175) se Upbitem nahrazeným Coinbase Exchange (USD trhy).
Žádné budoucí výnosy, žádné PnL. Veřejné API Coinbase Exchange (bez klíče) + Binance Vision (spot 1d, výpis perpů).
Použití:
  python -I research/xs_coinbase_premium_step0/audit.py run --outdir DIR
  python -I research/xs_coinbase_premium_step0/audit.py recount --outdir DIR
"""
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
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision/"
SPOT = "data/spot/monthly/klines/"
UM = "data/futures/um/monthly/klines/"
C_ALL = "https://api.exchange.coinbase.com/products"
C_DAYS = "https://api.exchange.coinbase.com/products/{m}/candles?granularity=86400&start={a}&end={b}"
START, DEV_END, END = date(2018, 1, 1), date(2024, 12, 31), date(2026, 11, 30)
CB_FLOOR = date(2017, 12, 1)
CB_WINDOW = 300  # max svíček na požadavek Coinbase
DEL_CUTOFF = date(2026, 10, 31)
MISMATCH, MIN_TRADABLE, MIN_RHO_PAIRS = 0.25, 15, 10
GATE_A1, GATE_DEL, GATE_MIS, GATE_DEV, GATE_HOLD, GATE_RHO = 100, 5, 0.05, 300, 75, 0.5
DEL_MIN_CANDLES = 30
PERP_PREFIX = ("", "1000", "1000000", "1M")
STABLE = {"USDC", "BUSD", "TUSD", "USDP", "PAX", "FDUSD", "DAI", "EUR", "GBP", "AUD", "TRY", "BRL", "USDE", "EURI",
          "AEUR", "UST", "USTC", "USDS", "USDSB", "SUSD", "BKRW", "IDRT", "BIDR", "RUB", "UAH", "NGN", "ZAR", "PLN",
          "RON", "ARS", "JPY", "MXN", "COP", "CZK", "XUSD", "USD1", "BFUSD", "PYUSD", "RLUSD"}
LEVER = re.compile(r".+(UP|DOWN|BULL|BEAR)$")
UA = {"User-Agent": "Mozilla/5.0 (research audit; PAPER; no trading)", "Accept": "application/json"}
SOURCES = []


# ---------------------------------------------------------------- čisté funkce (offline, testované)
def candidate_bases(spot_symbols):
    out = set()
    for s in spot_symbols:
        if not s.endswith("USDT") or len(s) <= 4:
            continue
        b = s[:-4]
        if not re.fullmatch(r"[A-Z0-9]+", b):  # jen ASCII tickery (převzato z DODATKU 1 šablony)
            continue
        if b in STABLE or LEVER.match(b):
            continue
        out.add(b)
    return sorted(out)


def month_key(d):
    return f"{d.year:04d}-{d.month:02d}"


def split_of(d):
    if START <= d <= DEV_END:
        return "dev"
    if DEV_END < d <= END:
        return "holdout"
    return None


def median(v):
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return r


def spearman(a, b):
    if len(a) < 2:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((y - mb) ** 2 for y in rb)
    if va == 0 or vb == 0:
        return None
    return cov / math.sqrt(va * vb)


def day_row(d, cb, binance, perp_months):
    """cb (Coinbase USD) / binance: {base: {date: (close, quote_vol)}}; perp_months: {base: set('YYYY-MM')} → řádek daily."""
    p = {}
    for b, cbh in cb.items():
        u = cbh.get(d)
        bn = binance.get(b, {}).get(d)
        if not u or not bn:
            continue
        if u[0] > 0 and u[1] > 0 and bn[0] > 0 and bn[1] > 0:
            p[b] = math.log(u[0]) - math.log(bn[0])
    n_valid = len(p)
    row = {"date": d.isoformat(), "split": split_of(d) or "", "n_valid": n_valid, "n_mismatch": 0, "n_tradable": 0,
           "rho_r1": "", "rho_r5": "", "n_rho1": 0, "n_rho5": 0}
    if n_valid == 0:
        return row
    m = median(list(p.values()))
    x = {b: v - m for b, v in p.items()}
    ok = {b: v for b, v in x.items() if abs(v) <= MISMATCH}
    row["n_mismatch"] = n_valid - len(ok)
    mk = month_key(d)
    trad = {b: v for b, v in ok.items() if mk in perp_months.get(b, ())}
    row["n_tradable"] = len(trad)
    if len(trad) >= MIN_TRADABLE:
        for lag, key in ((1, "r1"), (5, "r5")):
            xs, rs = [], []
            for b, v in trad.items():
                c0 = binance[b].get(d - timedelta(days=lag))
                if c0 and c0[0] > 0:
                    xs.append(v)
                    rs.append(math.log(binance[b][d][0] / c0[0]))
            row["n_rho" + key[1:]] = len(xs)
            if len(xs) >= MIN_RHO_PAIRS:
                r = spearman(xs, rs)
                row["rho_" + key] = "" if r is None else round(r, 6)
    return row


def gates(access_ok, n_usd_mk, s_del, daily):
    dev = [r for r in daily if r["split"] == "dev"]
    hold = [r for r in daily if r["split"] == "holdout"]
    valid = sum(int(r["n_valid"]) for r in daily if r["split"])
    mis = sum(int(r["n_mismatch"]) for r in daily if r["split"])
    mis_rate = mis / valid if valid else 1.0
    neff_dev = sum(1 for r in dev if int(r["n_tradable"]) >= MIN_TRADABLE)
    neff_hold = sum(1 for r in hold if int(r["n_tradable"]) >= MIN_TRADABLE)
    rho = {}
    for k in ("rho_r1", "rho_r5"):
        v = [float(r[k]) for r in dev if int(r["n_tradable"]) >= MIN_TRADABLE and r[k] not in ("", None)]
        rho[k] = sum(v) / len(v) if v else None
        rho["n_" + k] = len(v)
    g = {"A1": bool(access_ok and n_usd_mk >= GATE_A1), "D2": s_del >= GATE_DEL, "D3": mis_rate <= GATE_MIS,
         "P1": neff_dev >= GATE_DEV and neff_hold >= GATE_HOLD,
         "P5": all(rho[k] is not None and abs(rho[k]) < GATE_RHO for k in ("rho_r1", "rho_r5"))}
    if not g["A1"]:
        verdict = "BLOCKER_ACCESS"
    elif not g["D2"]:
        verdict = "BLOCKER_SURVIVORSHIP"
    elif not g["D3"]:
        verdict = "DATA_NO-GO"
    elif not g["P1"]:
        verdict = "POWER_NO-GO"
    elif not g["P5"]:
        verdict = "OVERLAP_NO-GO"
    else:
        verdict = "GO_FREEZE_PROTOCOL"
    return {"gates": g, "verdict": verdict, "n_usd_markets": n_usd_mk, "s_del": s_del, "valid_coin_days": valid,
            "mismatch_coin_days": mis, "mismatch_rate": round(mis_rate, 6), "neff_dev": neff_dev,
            "neff_holdout": neff_hold, "mean_rho": {k: (None if v is None else round(v, 6)) if k.startswith("rho")
                                                     else v for k, v in rho.items()}}


def coverage_by_year(daily):
    """Popisně: po rocích dny s ≥ 1 platnou mincí, dny s ≥ MIN_TRADABLE obchodovatelnými, Σ platných mince-dní."""
    out = {}
    for r in daily:
        y = str(r["date"])[:4]
        o = out.setdefault(y, {"days": 0, "days_nonempty": 0, "days_neff": 0, "valid_coin_days": 0})
        o["days"] += 1
        o["days_nonempty"] += int(int(r["n_valid"]) > 0)
        o["days_neff"] += int(int(r["n_tradable"]) >= MIN_TRADABLE)
        o["valid_coin_days"] += int(r["n_valid"])
    return out


def parse_kline_csv(text):
    """Binance 1d CSV → {date: (close, quote_vol)}; čas otevření v ms nebo µs (spot od 2025)."""
    out = {}
    for line in text.splitlines():
        f = line.split(",")
        if len(f) < 8 or not f[0].strip().isdigit():
            continue
        t = int(f[0])
        if t > 10 ** 14:
            t //= 1000
        d = datetime.fromtimestamp(t / 1000, tz=timezone.utc).date()
        out[d] = (float(f[4]), float(f[7]))
    return out


def parse_coinbase(candles):
    """Coinbase [[time_s, low, high, open, close, volume_base], ...] → {date: (close, quote_vol_usd ≈ close × volume)}.
    Čas = začátek denního intervalu UTC; svíčka dne D zavírá 00:00 UTC D+1 (jako Binance 1d)."""
    out = {}
    for c in candles:
        if not isinstance(c, (list, tuple)) or len(c) < 6:
            continue
        d = datetime.fromtimestamp(int(c[0]), tz=timezone.utc).date()
        close, vol = float(c[4]), float(c[5])
        out[d] = (close, close * vol)
    return out


def coinbase_windows(floor, end, size=CB_WINDOW):
    """Nepřekrývající se okna [a, b] po `size` dnech od `end` zpět do `floor` (včetně)."""
    out, b = [], end
    while b >= floor:
        a = max(floor, b - timedelta(days=size - 1))
        out.append((a, b))
        b = a - timedelta(days=1)
    return out


def usd_online(products):
    """/products → (množina bází s USD trhem status=online a bez trading_disabled, počet takových trhů)."""
    bases = set()
    for p in products if isinstance(products, list) else []:
        if str(p.get("quote_currency")) != "USD":
            continue
        if str(p.get("status", "")).lower() == "online" and not p.get("trading_disabled", False):
            bases.add(str(p.get("base_currency")))
    return bases, len(bases)


# ---------------------------------------------------------------- síť
def fetch(url, tries=6, record=True):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                body = r.read()
                if record:
                    SOURCES.append({"url": url, "status": r.status, "bytes": len(body),
                                    "sha256": hashlib.sha256(body).hexdigest()})
                return r.status, body
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(1.5 * (i + 1))
                continue
            if record:
                SOURCES.append({"url": url, "status": e.code, "bytes": 0, "sha256": None})
            return e.code, b""
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i < tries - 1:
                time.sleep(2 * (i + 1))
                continue
            if record:
                SOURCES.append({"url": url, "status": -1, "bytes": 0, "sha256": None})
            return -1, b""
    return -1, b""


def s3_list(prefix, delimiter=True):
    """→ (common prefixes, keys) pro S3 výpis Binance Vision."""
    pres, keys, marker = [], [], ""
    while True:
        q = {"prefix": prefix, "marker": marker}
        if delimiter:
            q["delimiter"] = "/"
        st, body = fetch(BUCKET + "?" + urllib.parse.urlencode(q))
        if st != 200:
            raise RuntimeError(f"S3 list {prefix} HTTP {st}")
        t = body.decode()
        p = re.findall(r"<Prefix>([^<]+)</Prefix>", t)[1:]
        k = re.findall(r"<Key>([^<]+)</Key>", t)
        pres += p
        keys += k
        if "<IsTruncated>true</IsTruncated>" not in t:
            return pres, keys
        nm = re.findall(r"<NextMarker>([^<]+)</NextMarker>", t)
        marker = nm[0] if nm else (k[-1] if k else p[-1])


def coinbase_history(base):
    """Všechna okna END → CB_FLOOR (i přes mezery; prázdné okno ≠ konec historie). 404 v prvním okně = trh neexistuje."""
    m = f"{base}-USD"
    out, code = [], None
    for i, (a, b) in enumerate(coinbase_windows(CB_FLOOR, END)):
        st, body = fetch(C_DAYS.format(m=m, a=a.isoformat() + "T00:00:00Z", b=b.isoformat() + "T23:59:59Z"))
        time.sleep(0.15)
        code = st if code in (None, 200) else code
        if st == 404 and i == 0:
            return out, st
        if st != 200:
            continue
        try:
            page = json.loads(body or b"[]")
        except ValueError:
            continue
        if isinstance(page, list):
            out += page
    return out, code


def binance_month(sym, mk):
    base = f"{FILES}{SPOT}{sym}/1d/{sym}-1d-{mk}.zip"
    st, z = fetch(base, record=False)
    if st != 200:
        return mk, None, {"url": base, "status": st}
    st2, ck = fetch(base + ".CHECKSUM", record=False)
    sha = hashlib.sha256(z).hexdigest()
    exp = ck.decode().split()[0] if st2 == 200 and ck else None
    rec = {"url": base, "status": st, "sha256": sha, "checksum": exp, "match": exp == sha}
    if exp != sha:
        return mk, None, rec
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        txt = zf.read(zf.namelist()[0]).decode()
    return mk, parse_kline_csv(txt), rec


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    st, body = fetch(C_ALL)
    usd_now, n_usd = set(), 0  # báze s online USD trhem Coinbase
    if st == 200:
        usd_now, n_usd = usd_online(json.loads(body))
    access_ok = st == 200
    spot_pres, _ = s3_list(SPOT)
    spot_syms = [p.rstrip("/").split("/")[-1] for p in spot_pres]
    bases = candidate_bases(spot_syms)
    print(f"A1 /products HTTP {st}, USD online {n_usd}; Binance spot USDT báze {len(bases)}", flush=True)

    cb, coins = {}, []
    for i, b in enumerate(bases):
        raw, code = coinbase_history(b) if access_ok else ([], None)
        h = parse_coinbase(raw)
        first = min(h) if h else None
        last = max(h) if h else None
        listed = b in usd_now
        delisted = (not listed) and len(h) >= DEL_MIN_CANDLES and last is not None and last <= DEL_CUTOFF
        if h:
            cb[b] = h
        coins.append({"base": b, "cb_online_now": int(listed), "cb_candles": len(h), "cb_first": first or "",
                      "cb_last": last or "", "cb_http": code, "delisted_retrievable": int(delisted),
                      "binance_months": 0, "checksum_fail": 0, "perp_symbol": "", "perp_months": 0})
        if i % 50 == 0:
            print(f"  coinbase {i}/{len(bases)} matched {len(cb)}", flush=True)
    s_del = sum(c["delisted_retrievable"] for c in coins)

    binance, perp_months, recs = {}, {}, []
    row_of = {c["base"]: c for c in coins}
    jobs = []
    for b, h in cb.items():
        months = sorted({month_key(d) for d in h if START - timedelta(days=10) <= d <= END})
        jobs += [(b, mk) for mk in months]
        pm = set()
        for pre in PERP_PREFIX:
            _, keys = s3_list(f"{UM}{pre}{b}USDT/1d/", delimiter=False)
            ms = {re.search(r"-(\d{4}-\d{2})\.zip$", k).group(1) for k in keys if re.search(r"-(\d{4}-\d{2})\.zip$", k)}
            if ms:
                pm |= ms
                row_of[b]["perp_symbol"] = (row_of[b]["perp_symbol"] + " " if row_of[b]["perp_symbol"] else "") + f"{pre}{b}USDT"
        perp_months[b] = pm
        row_of[b]["perp_months"] = len(pm)
    print(f"Binance spot měsíců ke stažení: {len(jobs)}", flush=True)
    with ThreadPoolExecutor(max_workers=12) as ex:
        res = list(ex.map(lambda j: (j[0],) + binance_month(f"{j[0]}USDT", j[1]), jobs))
    for b, mk, data, rec in res:
        recs.append(rec)
        if rec.get("status") == 200 and not rec.get("match"):
            row_of[b]["checksum_fail"] += 1
        if data:
            binance.setdefault(b, {}).update(data)
            row_of[b]["binance_months"] += 1

    daily, d = [], START
    while d <= END:
        daily.append(day_row(d, cb, binance, perp_months))
        d += timedelta(days=1)
    res_g = gates(access_ok, n_usd, s_del, daily)
    res_g["candidates"] = len(bases)
    res_g["cb_matched"] = len(cb)
    res_g["binance_archives"] = sum(1 for r in recs if r.get("status") == 200)
    res_g["checksum_fail"] = sum(1 for r in recs if r.get("status") == 200 and not r.get("match"))
    res_g["protocol"] = "PROTOCOL_STEP0.md (FROZEN.sha256)"
    res_g["coverage_by_year"] = coverage_by_year(daily)  # popisné (poučení D1 z PR #187), mimo brány

    with open(os.path.join(outdir, "coins.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(coins[0].keys()) if coins else ["base"])
        w.writeheader()
        w.writerows(coins)
    with open(os.path.join(outdir, "daily.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(daily[0].keys()))
        w.writeheader()
        w.writerows(daily)
    with gzip.open(os.path.join(outdir, "sources.json.gz"), "wt") as f:
        json.dump({"api": SOURCES, "binance_archives": recs}, f)
    with open(os.path.join(outdir, "step0.json"), "w") as f:
        json.dump(res_g, f, indent=1, default=str)
    print(json.dumps(res_g, indent=1, default=str))


def recount(outdir):
    with open(os.path.join(outdir, "step0.json")) as f:
        s = json.load(f)
    with open(os.path.join(outdir, "coins.csv")) as f:
        coins = list(csv.DictReader(f))
    with open(os.path.join(outdir, "daily.csv")) as f:
        daily = list(csv.DictReader(f))
    s_del = sum(int(c["delisted_retrievable"]) for c in coins)
    g = gates(s["gates"]["A1"] or False, s["n_usd_markets"], s_del, daily)
    keys = ("verdict", "s_del", "neff_dev", "neff_holdout", "mismatch_coin_days", "valid_coin_days", "mean_rho")
    ok = all(g[k] == s[k] for k in keys) and g["gates"] == s["gates"]
    out = {"recount": "MATCH" if ok else "MISMATCH", **{k: g[k] for k in keys}}
    with open(os.path.join(outdir, "recount.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    cmd = sys.argv[1]
    od = sys.argv[sys.argv.index("--outdir") + 1]
    run(od) if cmd == "run" else recount(od)
