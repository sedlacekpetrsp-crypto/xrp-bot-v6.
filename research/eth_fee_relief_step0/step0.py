"""ETH_FEE_RELIEF_V1 krok 0 — data a počet událostí podle PROTOCOL_STEP0.md (FROZEN).

Výhradně PAPER výzkum. Nepočítá žádný výnos: ceny se čtou jen do okamžiku spouštěče (close[i], close[i-4]).
Bez secrets, bez objednávek, bez Renderu. Spuštění: python -I step0.py run --outdir DIR --cache DIR
"""
import csv
import gzip
import hashlib
import io
import json
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from statistics import median

MERGE_BLOCK = 15_537_394
END_TS = int(datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp())
HOLDOUT_TS = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
CHUNK = 1024
LAG = 900
MIN_BLOCKS = 200
ENDPOINTS = ["https://ethereum-rpc.publicnode.com", "https://eth.llamarpc.com",
             "https://cloudflare-eth.com", "https://eth.drpc.org"]
VISION = "https://data.binance.vision/data/spot/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-{}.zip"
UA = {"Content-Type": "application/json", "User-Agent": "xrp-bot-v6-research-paper/1.0"}


# ---------- čisté funkce (testované offline) ----------

def block_bounds(s, ts_s, ts_next, n=CHUNK):
    """Interval možných časů bloků s..s+n-1, víme-li ts(s) a ts(s+n); po Merge je krok ≥ 12 s."""
    return [(ts_s + 12 * k, ts_next - 12 * (n - k)) for k in range(n)]


def assign_hours(chunks, lag=LAG):
    """chunks: [(s, ts_s, ts_next, fees[1024])] → {hour_end: [fees]}; nejednoznačné bloky vyřazeny."""
    out, ambiguous = {}, 0
    for s, ts_s, ts_next, fees in chunks:
        for (lo, hi), fee in zip(block_bounds(s, ts_s, ts_next, len(fees)), fees):
            if hi < lo:
                raise ValueError(f"nekonzistentní časy v bloku {s}")
            h_lo, h_hi = (lo + lag) // 3600, (hi + lag) // 3600
            if h_lo != h_hi:
                ambiguous += 1
                continue
            out.setdefault((h_lo + 1) * 3600, []).append(fee)
    return out, ambiguous


def hourly_series(assigned, start, end):
    """Medián po hodinách [start, end] (konce hodin); None = neplatná hodina (< MIN_BLOCKS)."""
    res = {}
    for e in range(start, end + 1, 3600):
        v = assigned.get(e, [])
        res[e] = median(v) if len(v) >= MIN_BLOCKS else None
    return res


def triggers(ends, fee, close, use_fee=True, cooldown=24):
    """Spouštěče dle §3 s pevným 24h cooldownem (§4). ends seřazené po 3600 s."""
    out, block_until = [], -1
    for i in range(25, len(ends)):
        if i < block_until:
            continue
        c, c4 = close.get(ends[i]), close.get(ends[i - 4])
        if c is None or c4 is None or not c <= 0.98 * c4:
            continue
        if use_fee:
            base = [fee.get(ends[j]) for j in range(i - 25, i - 1)]
            f1, f0 = fee.get(ends[i - 1]), fee.get(ends[i])
            if None in base or f1 is None or f0 is None:
                continue
            b = median(base)
            if not (f1 >= 3 * b and f0 <= 1.5 * b):
                continue
        out.append(ends[i])
        block_until = i + cooldown
    return out


def vision_closes(rows):
    """Řádky Vision 1h → {konec hodiny (s): close}; normalizace µs/ms."""
    out = {}
    for r in rows:
        t = int(r[0])
        t = t // 1000 if t > 10 ** 14 else t
        out[t // 1000 + 3600] = float(r[4])
    return out


# ---------- síť ----------

ERRORS = {}      # endpoint -> {"n": počet chyb, "last": poslední zpráva}
RANGE_LIMITED = set()  # endpointy, které odmítly blockCount 1024 (DODATEK 1)
XCHECK_BLOCKS = 10     # křížová kontrola: prvních 10 bloků vzorku (DODATEK 1)


def _range_error(msg):
    m = msg.lower()
    return "range" in m or "too large" in m or "-32047" in m or "exceed" in m


def rpc(calls, prefer=0, tries=16, exclude=None, big_range=False):
    body = json.dumps([{"jsonrpc": "2.0", "id": k, "method": m, "params": p}
                       for k, (m, p) in enumerate(calls)]).encode()
    last = None
    for t in range(tries):
        eps = [e for e in ENDPOINTS if e != exclude and not (big_range and e in RANGE_LIMITED)]
        if not eps:
            break
        ep = eps[(prefer + t) % len(eps)]
        try:
            req = urllib.request.Request(ep, data=body, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.loads(r.read())
            if not isinstance(res, list):
                raise ValueError(str(res)[:300])
            res = sorted(res, key=lambda x: x["id"])
            if any("error" in x or x.get("result") is None for x in res):
                raise ValueError(str([x.get("error") for x in res])[:300])
            return ep, [x["result"] for x in res]
        except Exception as e:  # noqa: BLE001 — zaznamenat a zkusit další endpoint
            last = f"{ep}: {e}"
            rec = ERRORS.setdefault(ep, {"n": 0, "last": ""})
            rec["n"] += 1
            rec["last"] = str(e)[:300]
            if big_range and _range_error(str(e)):
                RANGE_LIMITED.add(ep)
                continue
            time.sleep(min(30, 2 ** min(t, 5)))
    raise RuntimeError(last)


def fetch_chunk(s, prefer=0, exclude=None, cache=None):
    path = f"{cache}/chunks/{s}.json" if cache else None
    if path and exclude is None:
        try:
            with open(path) as fh:
                d = json.load(fh)
            return d["ep"], d["ts"], d["fees"]
        except (FileNotFoundError, ValueError, KeyError):
            pass
    ep, (fh, blk) = rpc([("eth_feeHistory", [hex(CHUNK), hex(s + CHUNK - 1), []]),
                         ("eth_getBlockByNumber", [hex(s), False])], prefer, exclude=exclude, big_range=True)
    if int(fh["oldestBlock"], 16) != s or len(fh["baseFeePerGas"]) < CHUNK:
        raise ValueError(f"feeHistory {s}: neočekávaný rozsah")
    out = (ep, int(blk["timestamp"], 16), [int(x, 16) for x in fh["baseFeePerGas"][:CHUNK]])
    if path:
        with open(path, "w") as fh2:
            json.dump({"ep": out[0], "ts": out[1], "fees": out[2]}, fh2)
    return out


def fetch_sample(s, exclude):
    """Křížová kontrola: ts(s) a prvních XCHECK_BLOCKS base fee z jiného endpointu (blockCount 10)."""
    ep, (fh, blk) = rpc([("eth_feeHistory", [hex(XCHECK_BLOCKS), hex(s + XCHECK_BLOCKS - 1), []]),
                         ("eth_getBlockByNumber", [hex(s), False])], exclude=exclude)
    if int(fh["oldestBlock"], 16) != s:
        raise ValueError(f"feeHistory vzorek {s}: neočekávaný rozsah")
    return ep, int(blk["timestamp"], 16), [int(x, 16) for x in fh["baseFeePerGas"][:XCHECK_BLOCKS]]


def block_ts(n):
    return int(rpc([("eth_getBlockByNumber", [hex(n), False])])[1][0]["timestamp"], 16)


def last_block_before(ts):
    lo = MERGE_BLOCK
    hi = int(rpc([("eth_blockNumber", [])])[1][0], 16)
    while lo < hi:  # největší n s ts(n) < ts
        mid = (lo + hi + 1) // 2
        if block_ts(mid) < ts:
            lo = mid
        else:
            hi = mid - 1
    return lo


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def run(outdir, cache):
    import os
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(cache, exist_ok=True)
    rep = {"protocol": "research/eth_fee_relief_step0/PROTOCOL_STEP0.md", "returns_computed": False,
           "started_utc": datetime.now(timezone.utc).isoformat()}
    try:
        last = last_block_before(END_TS)
        # poslední úplný blok délky 1024 + blok s' pro horní mez času
        starts = list(range(MERGE_BLOCK, last - CHUNK + 1, CHUNK))
        rep["blocks"] = [MERGE_BLOCK, starts[-1] + CHUNK - 1]
        res, served, by = {}, {}, {}

        os.makedirs(f"{cache}/chunks", exist_ok=True)

        def job(s):
            return s, fetch_chunk(s, prefer=(s // CHUNK) % 2, cache=cache)

        with ThreadPoolExecutor(4) as ex:
            for s, (ep, ts, fees) in ex.map(job, starts):
                res[s] = (ts, fees)
                by[s] = ep
                served[ep] = served.get(ep, 0) + 1
        tail = starts[-1] + CHUNK
        ts_tail = block_ts(tail)
        rep["served"] = served
        # křížová kontrola každého 100. bloku délky 1024 z jiného endpointu
        mism, checked, xs = 0, 0, {}
        for s in starts[::100]:
            ep, ts, fees = fetch_sample(s, exclude=by[s])
            assert ep != by[s]
            xs[ep] = xs.get(ep, 0) + 1
            checked += 1
            mism += int((ts, fees) != (res[s][0], res[s][1][:XCHECK_BLOCKS]))
        rep["crosscheck"] = {"chunks": checked, "mismatch": mism, "served": xs}
        chunks = [(s, res[s][0], res[s + CHUNK][0] if s + CHUNK in res else ts_tail, res[s][1])
                  for s in starts]
        first_end = (res[starts[0]][0] // 3600 + 3) * 3600
        last_end = (ts_tail // 3600 - 1) * 3600
        assigned, amb = assign_hours(chunks)
        fee = hourly_series(assigned, first_end, last_end)
        fee0 = hourly_series(assign_hours(chunks, lag=0)[0], first_end, last_end)
        valid = sum(v is not None for v in fee.values())
        rep["hours"] = {"first_end": first_end, "last_end": last_end, "total": len(fee),
                        "valid": valid, "valid_share": valid / len(fee), "ambiguous_blocks": amb}
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["hour_end_utc", "median_base_fee_wei_lag900", "n_blocks_lag900", "median_base_fee_wei_lag0"])
        for e in fee:
            w.writerow([e, "" if fee[e] is None else int(fee[e]), len(assigned.get(e, [])),
                        "" if fee0[e] is None else int(fee0[e])])
        raw = buf.getvalue().encode()
        with gzip.GzipFile(f"{outdir}/hourly_fee.csv.gz", "wb", mtime=0) as g:
            g.write(raw)
        rep["hourly_fee_csv_sha256"] = hashlib.sha256(raw).hexdigest()
        # Vision ETHUSDT 1h
        months, vis = [], {}
        y, m = 2022, 9
        while (y, m) <= (2026, 11):
            months.append(f"{y}-{m:02d}")
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        close, bad = {}, 0
        for ym in months:
            path = f"{cache}/ETHUSDT-1h-{ym}.zip"
            try:
                data = open(path, "rb").read()
            except FileNotFoundError:
                data = get(VISION.format(ym))
                open(path, "wb").write(data)
            sha = hashlib.sha256(data).hexdigest()
            want = get(VISION.format(ym) + ".CHECKSUM").decode().split()[0]
            bad += int(sha != want)
            vis[ym] = sha
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                rows = list(csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))))
            close.update(vision_closes(r for r in rows if r and r[0].isdigit()))
        rep["vision"] = {"months": len(months), "checksum_mismatch": bad, "sha256": vis}
        ends = list(fee.keys())
        out = {}
        for name, f, uf in (("primary_lag900", fee, True), ("info_lag0", fee0, True), ("control_price_only", fee, False)):
            tr = triggers(ends, f, close, use_fee=uf)
            out[name] = {"n_eff": len(tr), "dev": sum(t < HOLDOUT_TS for t in tr),
                         "holdout": sum(t >= HOLDOUT_TS for t in tr),
                         "by_year": {str(yy): sum(datetime.fromtimestamp(t, timezone.utc).year == yy for t in tr)
                                     for yy in range(2022, 2027)},
                         "trigger_hour_ends_utc": tr if uf else None}
        rep["triggers"] = out
        p = out["primary_lag900"]
        if mism or rep["hours"]["valid_share"] < 0.95 or bad:
            verdict = "DATA_BLOCKED"
        elif p["n_eff"] >= 300 and p["holdout"] >= 75:
            verdict = "STEP0_GO"
        else:
            verdict = "POWER_NO-GO"
    except Exception as e:  # noqa: BLE001
        rep["error"] = repr(e)[:500]
        verdict = "DATA_BLOCKED"
    rep["endpoint_errors"] = ERRORS
    rep["range_limited"] = sorted(RANGE_LIMITED)
    rep["verdict"] = verdict
    rep["finished_utc"] = datetime.now(timezone.utc).isoformat()
    with open(f"{outdir}/step0.json", "w") as fh:
        json.dump(rep, fh, indent=1, sort_keys=True)
    print(json.dumps({k: rep.get(k) for k in ("verdict", "hours", "crosscheck", "error", "endpoint_errors", "served")}, indent=1))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "trigger_hour_ends_utc"}
                      for k, v in rep.get("triggers", {}).items()}, indent=1))


if __name__ == "__main__":
    a = sys.argv
    if len(a) >= 2 and a[1] == "run":
        kw = dict(zip(a[2::2], a[3::2]))
        run(kw.get("--outdir", "research/eth_fee_relief_step0/run"), kw.get("--cache", "/tmp/vision"))
    else:
        print(__doc__)
