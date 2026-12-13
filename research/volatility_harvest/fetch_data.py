"""XRP_VOLATILITY_HARVEST_V1 (#112) — stažení Binance Vision spot 1d (veřejné, bez klíčů). Jen GitHub Actions.

Použití: python -I research/volatility_harvest/fetch_data.py run
Výstup: run/data/<SYM>.csv (day,open,close), run/data_source.json (URL + SHA-256 zipu + ověření CHECKSUM).
Fail closed: nesedící CHECKSUM nebo chybějící měsíc => výjimka (G1 neprojde, běh skončí chybou).
"""
import csv
import hashlib
import io
import json
import os
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timezone

SYMBOLS = ("XRPUSDT", "BTCUSDT", "SOLUSDT", "HBARUSDT")
FIRST_MONTH, LAST_MONTH = (2020, 8), (2026, 11)          # zmrazeno v PROTOCOL.md §2
BASE = "https://data.binance.vision/data/spot/monthly/klines/{s}/1d/{s}-1d-{y:04d}-{m:02d}.zip"


def months(first=FIRST_MONTH, last=LAST_MONTH):
    y, m = first
    while (y, m) <= last:
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception as e:                            # noqa: BLE001 — opakování sítě, pak selhat
            if i == tries - 1:
                raise RuntimeError(f"{url}: {e}") from e
            time.sleep(2 * (i + 1))


def parse_kline_rows(text):
    """Řádky Binance kline CSV -> [(day, open, close)]. open_time v ms nebo µs (spot od 2025)."""
    out = []
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0].strip().isdigit():
            continue                                      # případná hlavička
        ts = int(row[0])
        if ts > 10**14:
            ts //= 1000                                   # µs -> ms
        day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        out.append((day, float(row[1]), float(row[4])))
    return out


def run(out_dir="run"):
    os.makedirs(f"{out_dir}/data", exist_ok=True)
    src = {"fetched_at": datetime.now(timezone.utc).isoformat(), "files": []}
    for s in SYMBOLS:
        rows = []
        for y, m in months():
            url = BASE.format(s=s, y=y, m=m)
            blob = _get(url)
            sha = hashlib.sha256(blob).hexdigest()
            chk = _get(url + ".CHECKSUM").decode().split()[0].strip().lower()
            if sha != chk:
                raise RuntimeError(f"CHECKSUM mismatch {url}: {sha} != {chk}")
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                text = z.read(z.namelist()[0]).decode()
            got = parse_kline_rows(text)
            rows += got
            src["files"].append({"url": url, "sha256": sha, "checksum_ok": True, "rows": len(got)})
        with open(f"{out_dir}/data/{s}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["day", "open", "close"])
            w.writerows(rows)
        print(s, len(rows), rows[0][0] if rows else None, rows[-1][0] if rows else None, flush=True)
    with open(f"{out_dir}/data_source.json", "w") as f:
        json.dump(src, f, indent=1)


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("usage: fetch_data.py run")
    run()
