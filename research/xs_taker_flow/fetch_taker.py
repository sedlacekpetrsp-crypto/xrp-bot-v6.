"""XS_TAKER_FLOW_IMBALANCE_1D — stažení Binance Vision USDT-M 1h vč. taker_buy_quote_volume (veřejné, bez klíčů). Jen GitHub Actions.

Použití: python -I research/xs_taker_flow/fetch_taker.py run
S3 listing, výběr symbolů, období 2020-01 … 2026-11, ověření `.CHECKSUM` a data_source.json beze změny sdíleného fetch
research/xs_intraday_seasonality/fetch_data.py (1a0df04; funkce `_get`, `s3_list` se volají přímo). Jediný rozdíl: z řádku kline
CSV se navíc ukládá sloupec 10 `taker_buy_quote_volume` (PROTOCOL §0, 6a3070f). Chybějící/nečíselný sloupec ⇒ prázdná hodnota
(den pak není taker-platný, G1 §2).
Výstup: run/data/<SYM>.csv (open_time_ms,open,close,quote_volume,taker_buy_quote_volume), run/data_source.json.
"""
import concurrent.futures as cf
import csv
import hashlib
import io
import json
import os
import re
import sys
import urllib.parse
import zipfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.xs_intraday_seasonality import fetch_data as F  # noqa: E402
from research.xs_intraday_seasonality.engine import excluded  # noqa: E402


def parse_rows(text):
    """Řádky futures kline CSV → [(open_time_ms, open, close, quote_volume, taker_buy_quote_volume|"")]; µs → ms."""
    out = []
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0].strip().isdigit():
            continue
        ts = int(row[0])
        if ts > 10**14:
            ts //= 1000
        try:
            tb = float(row[10])
        except (IndexError, ValueError):
            tb = ""
        out.append((ts, float(row[1]), float(row[4]), float(row[7]), tb))
    return out


def fetch_symbol(sym, out_dir):
    _, keys = F.s3_list(f"{F.ROOT}{sym}/1h/", delimiter="")
    zips = sorted(k for k in keys if k.endswith(".zip"))
    files, rows = [], []
    for k in zips:
        m = re.search(r"-1h-(\d{4}-\d{2})\.zip$", k)
        if not m or not (F.FIRST <= m.group(1) <= F.LAST):
            continue
        url = F.FILES + urllib.parse.quote(k, safe="/")
        blob = F._get(url)
        sha = hashlib.sha256(blob).hexdigest()
        chk = F._get(url + ".CHECKSUM").decode().split()[0].strip().lower()
        if sha != chk:
            raise RuntimeError(f"CHECKSUM mismatch {url}: {sha} != {chk}")
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            got = parse_rows(z.read(z.namelist()[0]).decode())
        rows += got
        files.append({"url": url, "sha256": sha, "checksum_ok": True, "rows": len(got),
                      "taker_missing": sum(1 for r in got if r[4] == "")})
    if not rows:
        return sym, files, 0, 0
    ts = [r[0] for r in rows]
    dup = len(ts) - len(set(ts))
    rows.sort(key=lambda r: r[0])
    with open(f"{out_dir}/data/{sym}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["open_time_ms", "open", "close", "quote_volume", "taker_buy_quote_volume"])
        w.writerows(rows)
    return sym, files, len(rows), dup


def run(out_dir="run"):
    os.makedirs(f"{out_dir}/data", exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    prefixes, _ = F.s3_list(F.ROOT)
    all_syms = sorted(p[len(F.ROOT):].strip("/") for p in prefixes)
    syms = [s for s in all_syms if not excluded(s)]
    listing = "\n".join(all_syms).encode()
    src = {"fetched_at": started, "listing_prefix": F.ROOT, "listing_count": len(all_syms),
           "listing_sha256": hashlib.sha256(listing).hexdigest(), "listing": all_syms,
           "symbols_kept": len(syms), "files": [], "symbols": {}}
    with cf.ThreadPoolExecutor(F.WORKERS) as ex:
        for sym, files, n, dup in ex.map(lambda s: fetch_symbol(s, out_dir), syms):
            src["files"] += files
            src["symbols"][sym] = {"rows": n, "duplicates": dup, "zips": len(files),
                                   "taker_missing": sum(f["taker_missing"] for f in files)}
            print(sym, len(files), n, dup, flush=True)
    src["finished_at"] = datetime.now(timezone.utc).isoformat()
    with open(f"{out_dir}/data_source.json", "w") as f:
        json.dump(src, f, indent=1)


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("usage: fetch_taker.py run")
    run()
