"""XS_INTRADAY_SEASONALITY_4H — stažení Binance Vision USDT-M 1h (veřejné, bez klíčů). Jen GitHub Actions.

Použití: python -I research/xs_intraday_seasonality/fetch_data.py run
1) S3 listing `data/futures/um/monthly/klines/` (všechny symboly vč. delistovaných; PROTOCOL §2) → uložen s časem a SHA-256.
2) Pro každý nevyloučený symbol listing jeho `1h/` a stažení měsíčních zipů 2020-01 … 2026-11, každý ověřen `.CHECKSUM`.
Výstup: run/data/<SYM>.csv (open_time_ms,open,close,quote_volume), run/data_source.json (URL, SHA-256, řádky, duplicity).
Fail closed: nesedící CHECKSUM nebo nedostupný zip, který listing uvádí ⇒ výjimka (G1 neprojde, běh skončí chybou).
"""
import concurrent.futures as cf
import csv
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.xs_intraday_seasonality.engine import excluded  # noqa: E402

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision/"
ROOT = "data/futures/um/monthly/klines/"
FIRST, LAST = "2020-01", "2026-11"                         # PROTOCOL §3
WORKERS = 16


def _get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=90) as r:
                return r.read()
        except Exception as e:                              # noqa: BLE001 — opakování sítě, pak selhat
            if i == tries - 1:
                raise RuntimeError(f"{url}: {e}") from e
            time.sleep(2 * (i + 1))


def s3_list(prefix, delimiter="/"):
    """Vrací (common_prefixes, keys) přes všechny stránky S3 ListObjects (marker)."""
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


def parse_rows(text):
    """Řádky futures kline CSV → [(open_time_ms, open, close, quote_volume)]; hlavička se přeskočí, µs → ms."""
    out = []
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0].strip().isdigit():
            continue
        ts = int(row[0])
        if ts > 10**14:
            ts //= 1000
        out.append((ts, float(row[1]), float(row[4]), float(row[7])))
    return out


def fetch_symbol(sym, out_dir):
    _, keys = s3_list(f"{ROOT}{sym}/1h/", delimiter="")
    zips = sorted(k for k in keys if k.endswith(".zip"))
    files, rows = [], []
    for k in zips:
        m = re.search(r"-1h-(\d{4}-\d{2})\.zip$", k)
        if not m or not (FIRST <= m.group(1) <= LAST):
            continue
        url = FILES + urllib.parse.quote(k, safe="/")         # i ne-ASCII symboly (např. 哈基米USDT)
        blob = _get(url)
        sha = hashlib.sha256(blob).hexdigest()
        chk = _get(url + ".CHECKSUM").decode().split()[0].strip().lower()
        if sha != chk:
            raise RuntimeError(f"CHECKSUM mismatch {url}: {sha} != {chk}")
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            got = parse_rows(z.read(z.namelist()[0]).decode())
        rows += got
        files.append({"url": url, "sha256": sha, "checksum_ok": True, "rows": len(got)})
    if not rows:
        return sym, files, 0, 0
    ts = [r[0] for r in rows]
    dup = len(ts) - len(set(ts))
    rows.sort(key=lambda r: r[0])
    with open(f"{out_dir}/data/{sym}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["open_time_ms", "open", "close", "quote_volume"])
        w.writerows(rows)
    return sym, files, len(rows), dup


def run(out_dir="run"):
    os.makedirs(f"{out_dir}/data", exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    prefixes, _ = s3_list(ROOT)
    all_syms = sorted(p[len(ROOT):].strip("/") for p in prefixes)
    syms = [s for s in all_syms if not excluded(s)]
    listing = "\n".join(all_syms).encode()
    src = {"fetched_at": started, "listing_prefix": ROOT, "listing_count": len(all_syms),
           "listing_sha256": hashlib.sha256(listing).hexdigest(), "listing": all_syms,
           "symbols_kept": len(syms), "files": [], "symbols": {}}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for sym, files, n, dup in ex.map(lambda s: fetch_symbol(s, out_dir), syms):
            src["files"] += files
            src["symbols"][sym] = {"rows": n, "duplicates": dup, "zips": len(files)}
            print(sym, len(files), n, dup, flush=True)
    src["finished_at"] = datetime.now(timezone.utc).isoformat()
    with open(f"{out_dir}/data_source.json", "w") as f:
        json.dump(src, f, indent=1)


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("usage: fetch_data.py run")
    run()
