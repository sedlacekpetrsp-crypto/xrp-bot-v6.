"""G0 dodatek 1: structural anomaly census of the frozen 204 archives (diagnostic only).

Triggered by G0 run 47444490148 = INVALID_RUN (`XRPUSDT-1m-2018-07.zip: row 4343:
close_time inconsistent with 1m bar`). The strict B3 parser stops at the first
defect, so the full extent is unknown. This census verifies every archive's
.CHECKSUM and classifies EVERY row instead of stopping, so a handling rule can be
proposed and frozen before any label/feature is computed.

NO MODEL, NO LABEL, NO FEATURE, NO METRIC. Reports structure only.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import timedelta
from pathlib import Path

from research.top_risk_radar_v1 import g1_g0_data as g0
from research.top_risk_radar_v1.binance_spot_trades import epoch_to_utc

MINUTE = timedelta(minutes=1)
KINDS = ("columns", "unit", "non_minute_open", "close_time", "ohlc", "price", "trades", "dup_or_disorder", "outside_month")


def classify(lines, ym):
    """Return (counts, samples, n_rows); a row may hit several kinds."""
    counts = {k: 0 for k in KINDS}
    samples = []
    start, end = g0.month_bounds(ym)
    prev = None
    n = 0
    for i, row in enumerate(csv.reader(lines), 1):
        if not row or (i == 1 and row[0].strip().lower() in ("open_time", "open time")):
            continue
        n += 1
        hits = []
        if len(row) != 12:
            hits.append("columns")
        else:
            try:
                t = epoch_to_utc(row[0].strip())
                c = epoch_to_utc(row[6].strip())
            except ValueError:
                hits.append("unit")
                t = c = None
            if t is not None:
                if t.second or t.microsecond:
                    hits.append("non_minute_open")
                if not (t + MINUTE - timedelta(milliseconds=1) <= c < t + MINUTE):
                    hits.append("close_time")
                if t < start or t >= end:
                    hits.append("outside_month")
                if prev is not None and t <= prev:
                    hits.append("dup_or_disorder")
                prev = t
            try:
                o, h, lo, cl = (float(row[k]) for k in (1, 2, 3, 4))
                if min(o, h, lo, cl) <= 0:
                    hits.append("price")
                elif lo > min(o, cl) or h < max(o, cl) or lo > h:
                    hits.append("ohlc")
            except ValueError:
                hits.append("price")
            if not row[8].strip().isdigit():
                hits.append("trades")
        for k in hits:
            counts[k] += 1
        if hits and len(samples) < 20:
            samples.append({"row": i, "kinds": hits, "raw": ",".join(row)[:200],
                            "open_utc": t.isoformat() if len(row) == 12 and t is not None else None,
                            "close_utc": c.isoformat() if len(row) == 12 and c is not None else None})
    return counts, samples, n


def run(fetch):
    out = []
    for ym in g0.months():
        for s in g0.SYMBOLS:
            name = g0.archive_name(s, ym)
            url = g0.archive_url(s, ym)
            data = fetch(url)
            sha = g0.verify_zip(data, fetch(url + ".CHECKSUM").decode("ascii"), name)
            counts, samples, n = classify(g0.zip_csv_lines(data, name), ym)
            out.append({"archive": name, "sha256": sha, "rows": n, "counts": counts, "samples": samples})
    total = {k: sum(a["counts"][k] for a in out) for k in KINDS}
    return {"version": "g1-g0-anomaly-census-v1", "archives": out, "total": total,
            "affected_archives": [a["archive"] for a in out if any(a["counts"].values())],
            "note": "Structure only: no label, feature, model or metric."}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rep = run(g0._http_fetch)
    (out / "anomaly_census.json").write_text(json.dumps(rep, indent=1) + "\n")
    lines = ["# G0 anomaly census (diagnostic, no labels/model)", "", f"Total: {rep['total']}", "",
             f"Affected archives ({len(rep['affected_archives'])}): " + ", ".join(rep["affected_archives"]), ""]
    for arc in rep["archives"]:
        for smp in arc["samples"]:
            lines.append(f"- {arc['archive']} row {smp['row']} {smp['kinds']} open {smp['open_utc']} "
                         f"close {smp['close_utc']} `{smp['raw'][:120]}`")
    (out / "anomaly_census.md").write_text("\n".join(lines) + "\n")
    print("CENSUS_TOTAL", json.dumps(rep["total"]), "affected", len(rep["affected_archives"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
