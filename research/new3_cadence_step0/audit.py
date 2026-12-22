"""NEW3 A CADENCE — krok 0: datový / power audit (PROTOCOL_STEP0.md, FROZEN před daty). Jen GitHub Actions, výhradně PAPER.

Žádné ceny po vstupu, žádné výnosy, žádné PnL. Jen veřejné Binance Vision (bez klíčů), každý zip ověřen `.CHECKSUM`.
Použití:
  python -I research/new3_cadence_step0/audit.py run --outdir DIR      # stažení + panel + step0.json
  python -I research/new3_cadence_step0/audit.py recount --outdir DIR  # nezávislý přepočet z panel.csv.gz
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
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.new3.core import cadence  # noqa: E402  (6375ba4, beze změny)

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision/"
SPOT = "data/spot/monthly/klines/"
UM = "data/futures/um/monthly/klines/"
D0, D1 = date(2020, 1, 1), date(2026, 11, 30)          # formační dny (PROTOCOL §2)
M_FIRST, M_LAST = "2019-11", "2026-11"                 # měsíce spot 1d (30d obrat před D0)
TOP, LEG, WIN, SHIFT = 20, 5, 60, 4
TURN_DAYS, TF_DAYS = 30, 5
TIE = 1e-12
LAGS = 10
HOLD_FRAC = 0.2
GATE_DEV, GATE_HOLD, GATE_RHO = 300, 75, 0.5
DAY_MS = 86_400_000
W_START_MS = (22 * 60 + 56) * 60_000                   # 22:56 UTC (okno 23:00–23:59 + posun až 4 min)
N_OFF = WIN + SHIFT                                    # 64 minut
PERP_PREFIX = ("", "1000", "1000000", "1M")
STABLE_BASES = {"USDC", "BUSD", "TUSD", "FDUSD", "USDP", "DAI", "EUR", "GBP", "AEUR", "USDE", "PAX", "UST", "USDS",
                "USD1", "RLUSD", "PYUSD", "BFUSD", "XUSD", "SUSD", "AUD", "BRL", "TRY", "EURI", "USDT"}
WORKERS = 32


# ---------------------------------------------------------------- síť (Actions)
def _get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except Exception as e:                              # noqa: BLE001
            if i == tries - 1:
                raise RuntimeError(f"{url}: {e}") from e
            time.sleep(2 * (i + 1))


def s3_list(prefix, delimiter="/"):
    prefixes, keys, marker = [], [], ""
    while True:
        q = {"delimiter": delimiter, "prefix": prefix}
        if marker:
            q["marker"] = marker
        xml = _get(BUCKET + "?" + urllib.parse.urlencode(q)).decode()
        prefixes += re.findall(r"<CommonPrefixes><Prefix>([^<]+)</Prefix></CommonPrefixes>", xml)
        keys += re.findall(r"<Key>([^<]+)</Key>", xml)
        if "<IsTruncated>true</IsTruncated>" not in xml:
            return prefixes, keys
        nm = re.findall(r"<NextMarker>([^<]+)</NextMarker>", xml)
        marker = nm[0] if nm else (keys[-1] if keys else prefixes[-1])


def fetch_zip(key):
    """Stáhne zip, ověří .CHECKSUM, vrátí (text CSV, záznam do sources)."""
    url = FILES + urllib.parse.quote(key, safe="/")
    blob = _get(url)
    sha = hashlib.sha256(blob).hexdigest()
    chk = _get(url + ".CHECKSUM").decode().split()[0].strip().lower()
    if sha != chk:
        raise RuntimeError(f"CHECKSUM mismatch {url}: {sha} != {chk}")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        text = z.read(z.namelist()[0]).decode()
    return text, {"url": url, "sha256": sha}


def month_keys(root, sym, interval):
    _, keys = s3_list(f"{root}{sym}/{interval}/", delimiter="")
    out = {}
    for k in keys:
        m = re.search(rf"-{interval}-(\d{{4}}-\d{{2}})\.zip$", k)
        if m:
            out[m.group(1)] = k
    return out


# ---------------------------------------------------------------- parsování (offline, testované)
def ts_ms(raw):
    ts = int(raw)
    return ts // 1000 if ts > 10**14 else ts


def day_of(ms):
    return date(1970, 1, 1) + timedelta(days=ms // DAY_MS)


def parse_1d(text):
    """Spot/UM 1d CSV → {date: (quote_volume, taker_buy_quote)}."""
    out = {}
    for line in text.splitlines():
        p = line.split(",")
        if len(p) < 11 or not p[0].strip().isdigit():
            continue
        out[day_of(ts_ms(p[0]))] = (float(p[7]), float(p[10]))
    return out


def parse_1m_window(text, days):
    """Spot 1m CSV → {den okna: {offset 0..63 od 22:56: (q, tb)}} jen pro dny v `days`."""
    out = {}
    for line in text.splitlines():
        i = line.find(",")
        head = line[:i]
        if i <= 0 or not head.isdigit():
            continue
        ms = ts_ms(head)
        t = ms % DAY_MS
        if t < W_START_MS:
            continue
        d = day_of(ms)
        if d not in days:
            continue
        p = line.split(",")
        out.setdefault(d, {})[(t - W_START_MS) // 60_000] = (float(p[7]), float(p[10]))
    return out


def window_x(mins, shift):
    """x pro 60 minut okna posunutého o `shift` min dříve; None = neplatné (chybí minuta, q ≤ 0, tb mimo [0, q])."""
    xs, q_sum, tb_sum = [], 0.0, 0.0
    for off in range(SHIFT - shift, SHIFT - shift + WIN):
        v = mins.get(off)
        if v is None:
            return None
        q, tb = v
        if not (math.isfinite(q) and math.isfinite(tb)) or q <= 0 or tb < 0 or tb > q * (1 + 1e-9):
            return None
        xs.append((2 * tb - q) / q)
        q_sum += q
        tb_sum += tb
    return xs, q_sum, tb_sum


def member_features(mins):
    """Příznaky člena (PROTOCOL §3) z minut okna; None = neplatný člen."""
    w = window_x(mins or {}, 0)
    if w is None:
        return None
    xs, q_sum, tb_sum = w
    f = {"cad": cadence(xs), "sumx": sum(xs), "nf": (2 * tb_sum - q_sum) / q_sum}
    for s in range(1, SHIFT + 1):
        ws = window_x(mins, s)
        f[f"c{s}"] = cadence(ws[0]) if ws else None
    return f


def tf5(daily, d):
    vals = []
    for k in range(1, TF_DAYS + 1):
        v = daily.get(d - timedelta(days=k))
        if v is None or v[0] <= 0:
            return None
        vals.append(v[1] / v[0] - 0.5)
    return sum(vals) / TF_DAYS


def perp_for(spot_sym, perps):
    """Všechny odpovídající USDT-M perpy (BASE, 1000BASE, …); prázdná n-tice = žádný."""
    base = spot_sym[:-4]
    return tuple(p + base + "USDT" for p in PERP_PREFIX if p + base + "USDT" in perps)


def eligible_spot(sym):
    return sym.endswith("USDT") and "_" not in sym and sym[:-4] not in STABLE_BASES and len(sym) > 4


def perp_available(info, d):
    months, first, last = info
    return d.strftime("%Y-%m") in months and first <= d <= last


def universe(spot1d, perp_info, perp_of, d):
    """Top-20 podle Σ quote volume D−30 … D−1 (30 přítomných dní), s dostupným perpem v D; remíza: symbol."""
    cand = []
    for sym, daily in spot1d.items():
        if not any(p in perp_info and perp_available(perp_info[p], d) for p in perp_of.get(sym, ())):
            continue
        tot = 0.0
        for k in range(1, TURN_DAYS + 1):
            v = daily.get(d - timedelta(days=k))
            if v is None:
                break
            tot += v[0]
        else:
            cand.append((-tot, sym))
    cand.sort()
    return [s for _, s in cand[:TOP]]


def segment(d):
    n = (D1 - D0).days + 1
    cut = D0 + timedelta(days=n - round(HOLD_FRAC * n))
    return "hold" if d >= cut else "dev"


# ---------------------------------------------------------------- analýza (numpy cesta)
def _avg_rank(v):
    import numpy as np
    v = np.asarray(v, float)
    order = np.argsort(v, kind="mergesort")
    r = np.empty(len(v))
    sv = v[order]
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and sv[j + 1] == sv[i]:
            j += 1
        r[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return r


def _spearman(a, b):
    import numpy as np
    ra, rb = _avg_rank(a), _avg_rank(b)
    if np.std(ra) == 0 or np.std(rb) == 0:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])


def day_tie(cads):
    s = sorted(cads, reverse=True)
    return abs(s[LEG - 1] - s[LEG]) <= TIE or abs(s[-LEG] - s[-LEG - 1]) <= TIE


def legs(rows, key="cad"):
    o = sorted(rows, key=lambda r: (-r[key], r["sym"]))
    return {r["sym"] for r in o[:LEG]}, {r["sym"] for r in o[-LEG:]}


def group_days(panel):
    days = {}
    for r in panel:
        days.setdefault(r["D"], []).append(r)
    return days


def analyze(panel):
    import numpy as np
    days = group_days(panel)
    stats = {"dev": {}, "hold": {}}
    for seg in stats:
        stats[seg] = {"calendar": 0, "univ_lt20": 0, "incomplete": 0, "tie": 0, "valid": 0}
    valid_days, rho = {}, {"sumx": [], "nf": [], "tf5": [], "c1": [], "c2": [], "c3": [], "c4": []}
    overlap = {f"c{s}": [] for s in range(1, SHIFT + 1)}
    cads_all = []
    d = D0
    while d <= D1:
        seg = segment(d)
        st = stats[seg]
        st["calendar"] += 1
        rows = days.get(d, [])
        if len(rows) < TOP:
            st["univ_lt20"] += 1
        elif not all(r["valid"] for r in rows):
            st["incomplete"] += 1
        elif day_tie([r["cad"] for r in rows]):
            st["tie"] += 1
        else:
            st["valid"] += 1
            valid_days[d] = rows
        if len(rows) == TOP and all(r["valid"] for r in rows):
            cads_all += [r["cad"] for r in rows]
        d += timedelta(days=1)
    for d, rows in valid_days.items():
        c = [r["cad"] for r in rows]
        for k in ("sumx", "nf"):
            v = _spearman(c, [r[k] for r in rows])
            if v is not None:
                rho[k].append(v)
        if all(r["tf5"] is not None for r in rows):
            v = _spearman(c, [r["tf5"] for r in rows])
            if v is not None:
                rho["tf5"].append(v)
        l0, s0 = legs(rows)
        for s in range(1, SHIFT + 1):
            k = f"c{s}"
            if all(r[k] is not None for r in rows):
                v = _spearman(c, [r[k] for r in rows])
                if v is not None:
                    rho[k].append(v)
                ls, ss = legs(rows, k)
                overlap[k].append((len(l0 & ls) + len(s0 & ss)) / (2 * LEG))
    out = {"segments": stats}
    for seg in ("dev", "hold"):
        out["segments"][seg].update(neff_numpy({d: r for d, r in valid_days.items() if segment(d) == seg}))
    out["rho_mean"] = {k: (float(np.mean(v)) if v else None) for k, v in rho.items()}
    out["rho_days"] = {k: len(v) for k, v in rho.items()}
    out["leg_overlap_phase"] = {k: (float(np.mean(v)) if v else None) for k, v in overlap.items()}
    out["jaccard_consecutive"] = jaccard(valid_days)
    ca = np.asarray(cads_all) if cads_all else np.zeros(1)
    out["score_dist"] = {"n": len(cads_all), "zero_share": float(np.mean(ca == 0)),
                         "q": {str(q): float(np.quantile(ca, q)) for q in (0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99)}}
    out["gate"] = gate(out)
    return out


def neff_numpy(vdays):
    import numpy as np
    ranks = {}
    for d, rows in vdays.items():
        r = _avg_rank([x["cad"] for x in rows])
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


def jaccard(valid_days):
    out = {"long": [], "short": []}
    for d, rows in valid_days.items():
        nxt = valid_days.get(d + timedelta(days=1))
        if nxt is None:
            continue
        l0, s0 = legs(rows)
        l1, s1 = legs(nxt)
        out["long"].append(len(l0 & l1) / len(l0 | l1))
        out["short"].append(len(s0 & s1) / len(s0 | s1))
    return {k: (sum(v) / len(v) if v else None) for k, v in out.items()} | {"pairs": len(out["long"])}


def gate(res):
    dev, hold, rm = res["segments"]["dev"]["neff"], res["segments"]["hold"]["neff"], res["rho_mean"]
    checks = {"neff_dev>=300": dev >= GATE_DEV, "neff_hold>=75": hold >= GATE_HOLD}
    for k in ("sumx", "nf", "tf5"):
        checks[f"|rho_{k}|<0.5"] = rm[k] is not None and abs(rm[k]) < GATE_RHO
    return {"checks": checks, "verdict": "GO_FREEZE_PROTOCOL" if all(checks.values()) else "NO-GO"}


# ---------------------------------------------------------------- nezávislý přepočet (čistý Python, bez numpy)
def _ranks_py(vals):
    idx = sorted(range(len(vals)), key=lambda i: vals[i])
    out = [0.0] * len(vals)
    pos = 0
    while pos < len(idx):
        end = pos
        while end + 1 < len(idx) and vals[idx[end + 1]] == vals[idx[pos]]:
            end += 1
        for j in range(pos, end + 1):
            out[idx[j]] = (pos + end + 2) / 2
        pos = end + 1
    return out


def _pearson_py(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return None if saa == 0 or sbb == 0 else sab / math.sqrt(saa * sbb)


def recount(panel):
    by = {}
    for r in panel:
        by.setdefault(r["D"], {})[r["sym"]] = r
    valid = {}
    for d, m in by.items():
        if len(m) != TOP or not all(r["valid"] for r in m.values()):
            continue
        c = sorted((r["cad"] for r in m.values()), reverse=True)
        if c[4] - c[5] <= TIE or c[14] - c[15] <= TIE:
            continue
        valid[d] = m
    res = {}
    for seg in ("dev", "hold"):
        vd = {d: m for d, m in valid.items() if segment(d) == seg}
        rk = {}
        for d, m in vd.items():
            syms = sorted(m)
            rr = _ranks_py([m[s]["cad"] for s in syms])
            rk[d] = {s: (rr[i] - 10.5) / 9.5 for i, s in enumerate(syms)}
        total = 0.0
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
            lags.append((_pearson_py(a, b) or 0.0) if len(a) > 2 else 0.0)
        for v in lags:
            if v <= 0:
                break
            total += v
        res[seg] = {"valid": len(vd), "neff": min(len(vd), len(vd) / (1 + 2 * total)) if vd else 0.0, "rho_lags": lags}
    for key in ("sumx", "nf", "tf5"):
        vals = []
        for m in valid.values():
            rows = list(m.values())
            if key == "tf5" and any(r["tf5"] is None for r in rows):
                continue
            v = _pearson_py(_ranks_py([r["cad"] for r in rows]), _ranks_py([r[key] for r in rows]))
            if v is not None:
                vals.append(v)
        res[f"rho_{key}"] = sum(vals) / len(vals) if vals else None
    return res


# ---------------------------------------------------------------- I/O panelu
COLS = ["D", "seg", "rank", "sym", "valid", "cad", "sumx", "nf", "tf5", "c1", "c2", "c3", "c4"]


def write_panel(path, panel):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in panel:
            w.writerow([r["D"].isoformat(), segment(r["D"]), r["rank"], r["sym"], int(r["valid"])]
                       + ["" if r[k] is None else repr(r[k]) for k in COLS[5:]])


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
def _months(a, b):
    y, m = map(int, a.split("-"))
    while f"{y:04d}-{m:02d}" <= b:
        yield f"{y:04d}-{m:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _perp_span(perp):
    mk = month_keys(UM, perp, "1d")
    if not mk:
        return perp, None, []
    ms = sorted(mk)
    srcs, days = [], set()
    for m in {ms[0], ms[-1]}:
        text, src = fetch_zip(mk[m])
        srcs.append(src)
        days |= set(parse_1d(text))
    return perp, (set(ms), min(days), max(days)), srcs


def _spot_1d(sym):
    mk = month_keys(SPOT, sym, "1d")
    daily, srcs = {}, []
    for m in _months(M_FIRST, M_LAST):
        if m in mk:
            text, src = fetch_zip(mk[m])
            daily.update(parse_1d(text))
            srcs.append(src)
    return sym, daily, srcs


def _spot_1m(job):
    key, days = job
    text, src = fetch_zip(key)
    return parse_1m_window(text, days), src


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    t0 = datetime.now(timezone.utc).isoformat()
    sp, _ = s3_list(SPOT)
    up, _ = s3_list(UM)
    spot_all = sorted(p[len(SPOT):].strip("/") for p in sp)
    perps = {p[len(UM):].strip("/") for p in up}
    perp_of = {s: perp_for(s, perps) for s in spot_all if eligible_spot(s)}
    perp_of = {s: p for s, p in perp_of.items() if p}
    print(f"spot {len(spot_all)}, perps {len(perps)}, kandidáti {len(perp_of)}", flush=True)
    sources = {"started": t0, "spot_listing_sha256": hashlib.sha256("\n".join(spot_all).encode()).hexdigest(),
               "um_listing_sha256": hashlib.sha256("\n".join(sorted(perps)).encode()).hexdigest(),
               "spot_listing_count": len(spot_all), "um_listing_count": len(perps),
               "perp_of": {k: list(v) for k, v in perp_of.items()},
               "files": []}
    perp_info = {}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for perp, info, srcs in ex.map(_perp_span, sorted({p for ps in perp_of.values() for p in ps})):
            sources["files"] += srcs
            if info:
                perp_info[perp] = info
    spot1d = {}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for sym, daily, srcs in ex.map(_spot_1d, sorted(perp_of)):
            sources["files"] += srcs
            if daily:
                spot1d[sym] = daily
    print(f"perp spany {len(perp_info)}, spot 1d {len(spot1d)}", flush=True)
    univ, need = {}, {}
    d = D0
    while d <= D1:
        univ[d] = universe(spot1d, perp_info, perp_of, d)
        for s in univ[d]:
            need.setdefault(s, set()).add(d - timedelta(days=1))
        d += timedelta(days=1)
    jobs = []
    for s, ds in sorted(need.items()):
        mk = month_keys(SPOT, s, "1m")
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
        for rank, s in enumerate(syms, 1):
            f = member_features(windows.get((s, d - timedelta(days=1))))
            r = {"D": d, "rank": rank, "sym": s, "valid": f is not None, "tf5": tf5(spot1d[s], d)}
            r.update(f or {"cad": None, "sumx": None, "nf": None, "c1": None, "c2": None, "c3": None, "c4": None})
            panel.append(r)
    write_panel(f"{outdir}/panel.csv.gz", panel)
    res = analyze(read_panel(f"{outdir}/panel.csv.gz"))
    res.update({"protocol": "research/new3_cadence_step0/PROTOCOL_STEP0.md", "started": t0,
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
    for k in ("sumx", "nf", "tf5"):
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
