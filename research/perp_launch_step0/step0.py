"""PERP_LAUNCH_SHORT_RELIEF_1D — krok 0 (datový/power audit), PROTOCOL.md v téže složce.
Jen datum spotového listingu a příznak objemu > 0; žádné ceny k výnosům, žádné PnL. PAPER výzkum.

    python -I research/perp_launch_step0/step0.py --cache /tmp/vision-pl --outdir research/perp_launch_step0/run
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import hashlib
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LISTINGS = HERE.parent / "new_listing_inventory" / "listings.csv"
LISTINGS_SHA = "c3489dbbf00e2113a642d0aca2c24ed3830c2a9b22d5a6dfd16ee57f9f698c80"
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
FROM, TO = date(2020, 2, 1), date(2026, 9, 30)
HOLDOUT_FROM = date(2025, 1, 1)
SPOT_AGE_DAYS = 30
SPOT_PREFIXES = ("1000000", "1000", "1M")
GATE_DEV, GATE_HOLD = 300, 75
D1_MIN = 0.98
EPOCH = date(1970, 1, 1)


def fetch(url, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(urllib.parse.quote(url, safe=":/?=&%._-~"),
                                         headers={"User-Agent": "paper-research/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 451):
                raise
            last = e
        except Exception as e:  # síť: opakovat
            last = e
        time.sleep(1.5 * (i + 1))
    raise last


def s3_list(prefix, fetcher=fetch):
    prefixes, keys, marker = [], [], ""
    while True:
        q = {"delimiter": "/", "prefix": prefix}
        if marker:
            q["marker"] = marker
        root = ET.fromstring(fetcher(f"{S3}?{urllib.parse.urlencode(q)}"))
        pp = [e.findtext(f"{NS}Prefix") for e in root.findall(f"{NS}CommonPrefixes")]
        kk = [e.findtext(f"{NS}Key") for e in root.findall(f"{NS}Contents")]
        prefixes += pp
        keys += kk
        if root.findtext(f"{NS}IsTruncated") != "true":
            return prefixes, keys
        marker = root.findtext(f"{NS}NextMarker") or max(pp + kk)


def spot_symbol_for(perp, spot_set):
    if perp in spot_set:
        return perp
    for pre in SPOT_PREFIXES:
        if perp.startswith(pre) and perp[len(pre):] in spot_set:
            return perp[len(pre):]
    return None


def _ms_day(v):
    v = int(v)
    v = v // 1000 if v > 10 ** 14 else v
    return EPOCH + timedelta(days=v // 86_400_000)


def volume_days(payload):
    """→ {date: volume} z 1d klines zipu (jen sloupec objemu; ceny se nečtou)."""
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        text = z.read(z.namelist()[0]).decode()
    return {_ms_day(r[0]): float(r[5]) for r in csv.reader(io.StringIO(text)) if r and r[0].strip().isdigit()}


def load_perps(path=LISTINGS):
    out = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["reused_ticker"] != "False":
                continue
            fd = date.fromisoformat(r["first_day"])
            if FROM <= fd <= TO:
                out.append({"symbol": r["symbol"], "first_day": fd, "first_trade_utc": r["first_trade_utc"]})
    return sorted(out, key=lambda x: (x["first_day"], x["symbol"]))


def classify(perp, spot, S, prev_vol):
    """Událost dle PROTOCOL.md: spot ≥ 30 d před perpem a spot aktivní den před spuštěním."""
    if spot is None or S is None:
        return False
    return S <= perp["first_day"] - timedelta(days=SPOT_AGE_DAYS) and (prev_vol or 0) > 0


def split_of(d):
    return "holdout" if d >= HOLDOUT_FROM else "dev"


def gates(rows):
    ev = [r for r in rows if r["event"]]
    dev = [r for r in ev if r["split"] == "dev"]
    hold = [r for r in ev if r["split"] == "holdout"]
    neff_dev = len({r["first_day"] for r in dev})
    neff_hold = len({r["first_day"] for r in hold})
    with_spot = [r for r in rows if r["spot"]]
    s_ok = sum(1 for r in with_spot if r["S"])
    d1 = (s_ok / len(with_spot)) if with_spot else 0.0
    p1 = neff_dev >= GATE_DEV and neff_hold >= GATE_HOLD
    d1_ok = d1 >= D1_MIN
    verdict = "DATA_NO-GO" if not d1_ok else ("GO_FREEZE_PROTOCOL" if p1 else "POWER_NO-GO")
    return {"perps_in_window": len(rows), "perps_with_spot_symbol": len(with_spot), "S_loaded": s_ok,
            "D1_share": round(d1, 4), "D1_pass": d1_ok,
            "events_dev": len(dev), "events_holdout": len(hold),
            "neff_dev_days": neff_dev, "neff_holdout_days": neff_hold,
            "gate": {"dev": GATE_DEV, "holdout": GATE_HOLD}, "P1_pass": p1, "verdict": verdict}


def get_verified(url, cache, manifest, fetcher=fetch):
    p = Path(cache) / url.split("data.binance.vision/", 1)[1]
    if p.exists():
        payload = p.read_bytes()
    else:
        payload = fetcher(url)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(payload)
    sha = hashlib.sha256(payload).hexdigest()
    try:
        exp = fetcher(url + ".CHECKSUM").decode().split()[0].lower()
        st = "ok" if exp == sha else "MISMATCH"
    except urllib.error.HTTPError:
        st = "missing"
    manifest.append({"url": url, "sha256": sha, "checksum": st})
    return payload


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    lsha = hashlib.sha256(LISTINGS.read_bytes()).hexdigest()
    if lsha != LISTINGS_SHA:
        raise SystemExit(f"listings.csv SHA mismatch {lsha}")
    perps = load_perps()
    prefixes, _ = s3_list("data/spot/monthly/klines/")
    spot_set = {p.rstrip("/").rsplit("/", 1)[1] for p in prefixes}
    base = "https://data.binance.vision/"

    def one(perp):
        man, err = [], ""
        sp = spot_symbol_for(perp["symbol"], spot_set)
        S, prev_vol = None, None
        if sp:
            try:
                _, keys = s3_list(f"data/spot/monthly/klines/{sp}/1d/")
                zips = sorted(k for k in keys if k.endswith(".zip"))
                for k in zips[:3]:
                    vd = volume_days(get_verified(base + k, a.cache, man))
                    days = sorted(d for d, v in vd.items() if v > 0)
                    if days:
                        S = days[0]
                        break
                prev = perp["first_day"] - timedelta(days=1)
                key = f"data/spot/monthly/klines/{sp}/1d/{sp}-1d-{prev:%Y-%m}.zip"
                if S is not None and S <= prev and key in keys:
                    prev_vol = volume_days(get_verified(base + key, a.cache, man)).get(prev, 0.0)
                elif S is not None and S <= prev:
                    prev_vol = 0.0
                    err = "prev_month_archive_missing"
            except Exception as e:  # zaznamenat, D1 rozhodne
                err = f"{type(e).__name__}: {e}"[:200]
        row = {**perp, "spot": sp or "", "S": S, "spot_prev_day_volume_pos": bool(prev_vol and prev_vol > 0),
               "event": classify(perp, sp, S, prev_vol), "split": split_of(perp["first_day"]), "error": err}
        return row, man

    rows, manifest = [], []
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for row, man in ex.map(one, perps):
            rows.append(row)
            manifest += man
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    cols = ["symbol", "spot", "first_trade_utc", "first_day", "S", "spot_prev_day_volume_pos", "event", "split", "error"]
    with open(out / "events.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({**r, "S": r["S"].isoformat() if r["S"] else ""})
    g = gates(rows)
    by_year = {}
    for r in rows:
        if r["event"]:
            by_year[str(r["first_day"].year)] = by_year.get(str(r["first_day"].year), 0) + 1
    g.update({"events_by_year": dict(sorted(by_year.items())), "spot_symbols_listed": len(spot_set),
              "checksum_mismatch": sum(1 for m in manifest if m["checksum"] == "MISMATCH"),
              "checksum_missing": sum(1 for m in manifest if m["checksum"] == "missing"),
              "errors": sum(1 for r in rows if r["error"]), "listings_sha256": lsha,
              "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    (out / "step0.json").write_text(json.dumps(g, indent=1, ensure_ascii=False))
    (out / "data_source.json").write_text(json.dumps({"source": S3, "archives": manifest}, indent=1))
    print(json.dumps(g, ensure_ascii=False))


if __name__ == "__main__":
    main()
