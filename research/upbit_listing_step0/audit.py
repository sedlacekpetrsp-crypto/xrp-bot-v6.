"""UPBIT_KRW_LISTING_SHOCK — krok 0: datový / power audit (PROTOCOL_STEP0.md, FROZEN před daty). Jen GitHub Actions, PAPER.

Žádné ceny po události, žádné výnosy, žádné PnL. Veřejné API Upbitu (bez klíče) + Binance Vision (jen dostupnost perpu).
Použití:
  python -I research/upbit_listing_step0/audit.py run --outdir DIR      # stažení + events.csv + checks.csv + step0.json
  python -I research/upbit_listing_step0/audit.py recount --outdir DIR  # nezávislý přepočet z CSV
"""
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision/"
UM = "data/futures/um/monthly/klines/"
U1 = "https://api-manager.upbit.com/api/v1/announcements?os=web&page={p}&per_page=20&category=trade"
U2 = "https://api-manager.upbit.com/api/v1/notices?page={p}&per_page=20"
U3 = "https://api.upbit.com/v1/market/all"
U4 = "https://api.upbit.com/v1/candles/days?market={m}&count=200"
CAL0, CAL1 = date(2019, 9, 15), date(2026, 11, 28)
HIST_MAX = date(2020, 6, 30)
PERP_BEFORE, PERP_AFTER, DEDUP = 7, 2, 30
HOLD_FRAC = 0.2
GATE_DEV, GATE_HOLD, GATE_RATE, GATE_MIN_N = 300, 75, 0.90, 30
MAX_PAGES = 400
KST = timezone(timedelta(hours=9))
PERP_PREFIX = ("", "1000", "1000000", "1M")
NEED_ANY = ("추가", "신규", "거래지원 안내", "상장")
EXCLUDE = ("종료", "유의", "연기", "변경", "중단", "취소", "재개", "이벤트", "수수료", "입출금")
NOT_TICKER = {"KRW", "BTC", "USDT"}
TS_FIELDS = ("first_listed_at", "listed_at", "created_at")
UA = {"User-Agent": "Mozilla/5.0 (research audit; PAPER; no trading)", "Accept": "application/json"}
SOURCES = []


# ---------------------------------------------------------------- parsování (offline, testované)
def is_krw_listing(title):
    t = title or ""
    if not (("KRW" in t or "원화" in t) and "마켓" in t):
        return False
    if not any(k in t for k in NEED_ANY):
        return False
    return not any(k in t for k in EXCLUDE)


def tickers(title):
    out = []
    for m in re.findall(r"\(([A-Z0-9]{2,15})\)", title or ""):
        if m not in NOT_TICKER and m not in out:
            out.append(m)
    return out


def parse_ts(s):
    s = str(s).strip().replace("Z", "+00:00")
    if " " in s and "T" not in s:
        s = s.replace(" ", "T", 1)
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt.astimezone(timezone.utc)


def pick_t0(item):
    """Nejdřívější z TS_FIELDS → (datetime UTC, pole) nebo (None, None)."""
    best = (None, None)
    for f in TS_FIELDS:
        v = item.get(f)
        if not v:
            continue
        try:
            dt = parse_ts(v)
        except (ValueError, TypeError):
            continue
        if best[0] is None or dt < best[0]:
            best = (dt, f)
    return best


def extract_items(obj):
    """JSON odpověď oznámení → (seznam slovníků, total_pages nebo None)."""
    data = obj.get("data", obj) if isinstance(obj, dict) else {}
    if not isinstance(data, dict):
        return [], None
    for k in ("notices", "list"):
        v = data.get(k)
        if isinstance(v, list) and all(isinstance(x, dict) for x in v):
            tp = data.get("total_pages")
            return v, int(tp) if isinstance(tp, (int, float, str)) and str(tp).isdigit() else None
    return [], None


def perp_ok(ranges, d):
    """ranges: [(sym, first, last)] → první perp způsobilý k datu d (−7/+2 d) nebo None."""
    for sym, f, l in ranges:
        if f <= d - timedelta(days=PERP_BEFORE) and l >= d + timedelta(days=PERP_AFTER):
            return sym
    return None


def build_events(notices, perps):
    """notices: [(id, t0, field, title)]; perps: {ticker: [(sym, first, last)]} → řádky events (seřazené dle t0, ticker)."""
    raw = []
    for nid, t0, field, title in notices:
        if t0 is None or not is_krw_listing(title):
            continue
        for tk in tickers(title):
            raw.append((t0, tk, nid, field))
    raw.sort(key=lambda r: (r[0], r[1], str(r[2])))
    rows, last_ok = [], {}
    for t0, tk, nid, field in raw:
        d = t0.date()
        sym = perp_ok(perps.get(tk, []), d)
        if not (CAL0 <= d <= CAL1):
            reason = "mimo_kalendar"
        elif sym is None:
            reason = "bez_perpu"
        elif tk in last_ok and (d - last_ok[tk]).days < DEDUP:
            reason = "dedup30"
        else:
            reason = "ok"
            last_ok[tk] = d
        rows.append({"id": nid, "t0": t0.strftime("%Y-%m-%dT%H:%M:%SZ"), "field": field, "ticker": tk,
                     "perp": sym or "", "eligible": int(reason == "ok"), "reason": reason})
    return rows


def split_day():
    n = (CAL1 - CAL0).days + 1
    return CAL1 - timedelta(days=round(HOLD_FRAC * n) - 1)       # první den holdoutu


def power(rows):
    days = sorted({r["t0"][:10] for r in rows if int(r["eligible"]) == 1})
    h0 = split_day().isoformat()
    dev = [d for d in days if d < h0]
    hold = [d for d in days if d >= h0]
    return {"n_events": sum(int(r["eligible"]) for r in rows), "n_eff_dev": len(dev), "n_eff_hold": len(hold),
            "holdout_from": h0}


def rate(checks, kind):
    xs = [int(c["ok"]) for c in checks if c["kind"] == kind]
    return (sum(xs) / len(xs) if xs else None), len(xs)


def gate(access, earliest, pw, prec, prec_n, rec, rec_n):
    if not access:
        return "NO-GO", "BLOCKER_ACCESS"
    if earliest is None or earliest > HIST_MAX.isoformat():
        return "NO-GO", "BLOCKER_HISTORY"
    if pw["n_eff_dev"] < GATE_DEV or pw["n_eff_hold"] < GATE_HOLD:
        return "NO-GO", "POWER_NO-GO"
    if (prec is None or prec_n < GATE_MIN_N or prec < GATE_RATE or rec is None or rec_n < GATE_MIN_N
            or rec < GATE_RATE):
        return "NO-GO", "COVERAGE_FAIL"
    return "GO_FREEZE_PROTOCOL", "PASS"


def precision_checks(rows, first_candle):
    out = []
    for r in rows:
        if int(r["eligible"]) != 1 or r["ticker"] not in first_candle:
            continue
        d = date.fromisoformat(r["t0"][:10])
        f = first_candle[r["ticker"]]
        ok = d - timedelta(days=1) <= f <= d + timedelta(days=3)
        out.append({"kind": "precision", "ticker": r["ticker"], "t0_date": d.isoformat(), "first_candle": f.isoformat(),
                    "ok": int(ok)})
    return out


def recall_checks(rows, first_candle, perps):
    ann = {}
    for r in rows:
        ann.setdefault(r["ticker"], []).append(date.fromisoformat(r["t0"][:10]))
    out = []
    for tk in sorted(first_candle):
        f = first_candle[tk]
        if not (CAL0 <= f <= CAL1) or perp_ok(perps.get(tk, []), f) is None:
            continue
        ok = any(f - timedelta(days=3) <= d <= f + timedelta(days=1) for d in ann.get(tk, []))
        out.append({"kind": "recall", "ticker": tk, "t0_date": "", "first_candle": f.isoformat(), "ok": int(ok)})
    return out


# ---------------------------------------------------------------- síť (jen Actions)
def _get(url, tries=5, record=True):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                blob = r.read()
            if record:
                SOURCES.append({"url": url, "status": 200, "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)})
            return blob
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 401, 403, 404, 451):
                break
            time.sleep(2 * (i + 1))
        except Exception as e:                              # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    SOURCES.append({"url": url, "status": getattr(last, "code", None), "error": str(last)[:200]})
    raise RuntimeError(f"{url}: {last}")


def fetch_notices():
    for name, tpl in (("U1", U1), ("U2", U2)):
        items, ok = [], False
        for p in range(1, MAX_PAGES + 1):
            try:
                obj = json.loads(_get(tpl.format(p=p)))
            except Exception:                               # noqa: BLE001
                break
            lst, tp = extract_items(obj)
            if not lst:
                break
            ok = True
            items += lst
            if tp is not None and p >= tp:
                break
            time.sleep(0.25)
        if ok:
            out = []
            for it in items:
                t0, field = pick_t0(it)
                out.append((it.get("id"), t0, field, str(it.get("title", ""))))
            return name, out
    return None, []


def s3_list(prefix, delimiter="/"):
    prefixes, keys, marker = [], [], ""
    while True:
        q = {"delimiter": delimiter, "prefix": prefix}
        if marker:
            q["marker"] = marker
        xml = _get(BUCKET + "?" + urllib.parse.urlencode(q), record=False).decode()
        prefixes += re.findall(r"<CommonPrefixes><Prefix>([^<]+)</Prefix></CommonPrefixes>", xml)
        keys += re.findall(r"<Key>([^<]+)</Key>", xml)
        if "<IsTruncated>true</IsTruncated>" not in xml:
            return prefixes, keys
        nm = re.findall(r"<NextMarker>([^<]+)</NextMarker>", xml)
        marker = nm[0] if nm else (keys[-1] if keys else prefixes[-1])


def zip_days(key):
    url = FILES + urllib.parse.quote(key, safe="/")
    blob = _get(url)
    chk = _get(url + ".CHECKSUM").decode().split()[0].strip().lower()
    if hashlib.sha256(blob).hexdigest() != chk:
        raise RuntimeError(f"CHECKSUM mismatch {url}")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        text = z.read(z.namelist()[0]).decode()
    ds = []
    for line in text.splitlines():
        h = line.split(",")[0].strip()
        if h.isdigit():
            ts = int(h)
            ts = ts // 1000 if ts > 10**14 else ts
            ds.append(date(1970, 1, 1) + timedelta(days=ts // 86_400_000))
    return min(ds), max(ds)


def perp_ranges(needed):
    prefixes, _ = s3_list(UM)
    syms = {p[len(UM):].strip("/") for p in prefixes}
    out = {}
    for tk in sorted(needed):
        for pre in PERP_PREFIX:
            sym = f"{pre}{tk}USDT"
            if sym not in syms:
                continue
            _, keys = s3_list(f"{UM}{sym}/1d/", delimiter="")
            months = sorted(k for k in keys if k.endswith(".zip"))
            if not months:
                continue
            f, _ = zip_days(months[0])
            _, l = zip_days(months[-1])
            out.setdefault(tk, []).append((sym, f, l))
    return out


def first_candle(market):
    url, oldest = U4.format(m=market), None
    for _ in range(40):
        lst = json.loads(_get(url if oldest is None else url + "&to=" + urllib.parse.quote(oldest), record=False))
        if not lst:
            break
        oldest = min(x["candle_date_time_utc"] for x in lst)
        time.sleep(0.15)
        if len(lst) < 200:
            break
    return date.fromisoformat(oldest[:10]) if oldest else None


# ---------------------------------------------------------------- běh
def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


EV_FIELDS = ["id", "t0", "field", "ticker", "perp", "eligible", "reason"]
CK_FIELDS = ["kind", "ticker", "t0_date", "first_candle", "ok"]


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    src, notices = fetch_notices()
    access = src is not None
    earliest = min((t.date().isoformat() for _, t, _, _ in notices if t), default=None)
    listing_titles = [n for n in notices if is_krw_listing(n[3])]
    needed = {tk for n in listing_titles for tk in tickers(n[3])}
    krw = []
    try:
        krw = sorted(m["market"] for m in json.loads(_get(U3)) if str(m.get("market", "")).startswith("KRW-"))
    except Exception:                                       # noqa: BLE001
        pass
    needed |= {m[4:] for m in krw}
    perps = perp_ranges(needed) if access else {}
    rows = build_events(notices, perps)
    fc = {}
    for m in krw:
        try:
            f = first_candle(m)
        except Exception:                                   # noqa: BLE001
            f = None
        if f:
            fc[m[4:]] = f
    checks = precision_checks(rows, fc) + recall_checks(rows, fc, perps)
    write_csv(os.path.join(outdir, "events.csv"), rows, EV_FIELDS)
    write_csv(os.path.join(outdir, "checks.csv"), checks, CK_FIELDS)
    pw = power(rows)
    prec, prec_n = rate(checks, "precision")
    rec, rec_n = rate(checks, "recall")
    verdict, code = gate(access, earliest, pw, prec, prec_n, rec, rec_n)
    years = {}
    for r in rows:
        if int(r["eligible"]):
            years[r["t0"][:4]] = years.get(r["t0"][:4], 0) + 1
    hours = {}
    for r in rows:
        if int(r["eligible"]):
            hours[r["t0"][11:13]] = hours.get(r["t0"][11:13], 0) + 1
    fields = {}
    for _, t, f, _ in notices:
        fields[str(f)] = fields.get(str(f), 0) + 1
    res = {"verdict": verdict, "code": code, "source": src, "access": access, "n_notices": len(notices),
           "earliest_notice": earliest, "n_listing_titles": len(listing_titles), "t0_fields": fields,
           "n_krw_markets_now": len(krw), "n_first_candles": len(fc), "power": pw,
           "precision": prec, "precision_n": prec_n, "recall": rec, "recall_n": rec_n,
           "eligible_by_year": dict(sorted(years.items())), "eligible_by_hour_utc": dict(sorted(hours.items())),
           "reasons": {k: sum(1 for r in rows if r["reason"] == k) for k in ("ok", "bez_perpu", "dedup30", "mimo_kalendar")},
           "titles_sample": [n[3] for n in listing_titles[:15]]}
    with open(os.path.join(outdir, "step0.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, default=str)
    with gzip.open(os.path.join(outdir, "sources.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump(SOURCES, fh)
    with gzip.open(os.path.join(outdir, "notices.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump([{"id": i, "t0": t.isoformat() if t else None, "field": f, "title": ti} for i, t, f, ti in notices],
                  fh, ensure_ascii=False)
    print(json.dumps({k: res[k] for k in ("verdict", "code", "source", "n_notices", "earliest_notice", "power",
                                          "precision", "recall")}, ensure_ascii=False, default=str))


def recount(outdir):
    """Nezávislý přepočet: jen csv + vlastní logika (množiny dnů, ruční poměry)."""
    with open(os.path.join(outdir, "events.csv"), encoding="utf-8") as fh:
        ev = list(csv.DictReader(fh))
    with open(os.path.join(outdir, "checks.csv"), encoding="utf-8") as fh:
        ck = list(csv.DictReader(fh))
    with open(os.path.join(outdir, "step0.json"), encoding="utf-8") as fh:
        s0 = json.load(fh)
    n_days = (CAL1 - CAL0).days + 1
    hold_days = int(n_days * HOLD_FRAC + 0.5)
    h0 = CAL0 + timedelta(days=n_days - hold_days)
    dset = set()
    for r in ev:
        if r["reason"] == "ok":
            dset.add(date.fromisoformat(r["t0"][:10]))
    dev = sum(1 for d in dset if d < h0)
    hold = len(dset) - dev
    p = [c for c in ck if c["kind"] == "precision"]
    q = [c for c in ck if c["kind"] == "recall"]
    pr = (sum(c["ok"] == "1" for c in p) / len(p)) if p else None
    rc = (sum(c["ok"] == "1" for c in q) / len(q)) if q else None
    ok = (s0["access"] and s0["earliest_notice"] is not None and s0["earliest_notice"] <= HIST_MAX.isoformat()
          and dev >= GATE_DEV and hold >= GATE_HOLD and pr is not None and len(p) >= GATE_MIN_N and pr >= GATE_RATE
          and rc is not None and len(q) >= GATE_MIN_N and rc >= GATE_RATE)
    rec = {"n_eff_dev": dev, "n_eff_hold": hold, "holdout_from": h0.isoformat(), "precision": pr, "recall": rc,
           "verdict": "GO_FREEZE_PROTOCOL" if ok else "NO-GO"}
    match = (dev == s0["power"]["n_eff_dev"] and hold == s0["power"]["n_eff_hold"]
             and h0.isoformat() == s0["power"]["holdout_from"] and rec["verdict"] == s0["verdict"]
             and (pr is None and s0["precision"] is None or abs(pr - s0["precision"]) < 1e-12)
             and (rc is None and s0["recall"] is None or abs(rc - s0["recall"]) < 1e-12))
    rec["match"] = bool(match)
    with open(os.path.join(outdir, "recount.json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    print(json.dumps(rec))
    if not match:
        sys.exit(1)


if __name__ == "__main__":
    cmd, outdir = sys.argv[1], sys.argv[sys.argv.index("--outdir") + 1]
    run(outdir) if cmd == "run" else recount(outdir)
