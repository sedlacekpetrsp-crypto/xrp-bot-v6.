"""CFTC_COT_LEVFUNDS_BTC_1W — krok 0 DATA-ONLY (PAPER, N +0).

Stáhne veřejné roční archivy CFTC Traders in Financial Futures (futures only),
najde trhy BTC/ETH na CME a spočítá týdenní report dates, PIT dostupnost dle
zmrazeného pravidla (PROTOCOL.md §3), vyloučená okna a počty vývoj/holdout.
NEČTE žádné ceny ani výnosy, NEPOČÍTÁ signál. Hodnoty pozic se neexportují,
jen úplnost polí (počet neprázdných).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import sys
import urllib.request
import zipfile

BASE = "https://www.cftc.gov/files/dea/history/fut_fin_txt_{y}.zip"
YEARS = list(range(2017, 2027))
PRIMARY_CODE = "133741"  # BITCOIN - CHICAGO MERCANTILE EXCHANGE (ověřuje se jménem)
REQ_FIELDS = ["Open_Interest_All", "Lev_Money_Positions_Long_All", "Lev_Money_Positions_Short_All",
              "Asset_Mgr_Positions_Long_All", "Asset_Mgr_Positions_Short_All"]
DEV = (dt.date(2017, 12, 1), dt.date(2024, 6, 30))
HOLD = (dt.date(2024, 7, 1), dt.date(2026, 12, 31))
# Report dates s doloženým zpožděním publikace (shutdown USA) => UNKNOWN, vyloučit.
EXCLUDE = [(dt.date(2018, 12, 18), dt.date(2019, 3, 5)), (dt.date(2025, 9, 30), dt.date(2025, 12, 31))]
LAG_DAYS = 7  # použitelné od report_date + 7 d 00:05 UTC (úterý po pátečním zveřejnění)
GATE_DEV, GATE_HOLD = 300, 75


def parse_date(row: dict) -> dt.date | None:
    for k, v in row.items():
        if k and "Report_Date" in k and v:
            v = v.strip()
            for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S"):
                try:
                    return dt.datetime.strptime(v, fmt).date()
                except ValueError:
                    pass
    v = (row.get("As_of_Date_In_Form_YYMMDD") or "").strip()
    if len(v) == 6 and v.isdigit():
        return dt.date(2000 + int(v[:2]), int(v[2:4]), int(v[4:]))
    return None


def read_zip(blob: bytes) -> tuple[list[str], list[dict]]:
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".txt")]
        if len(names) != 1:
            raise ValueError(f"čekán 1 .txt v zipu, nalezeno {names}")
        text = z.read(names[0]).decode("latin-1")
    rdr = csv.DictReader(io.StringIO(text))
    hdr = [h.strip() for h in (rdr.fieldnames or [])]
    rows = [{(k or "").strip(): (v or "") for k, v in r.items()} for r in rdr]
    return hdr, rows


def crypto_market(name: str) -> bool:
    n = name.upper()
    return ("BITCOIN" in n or "ETHER" in n) and "CHICAGO MERCANTILE" in n


def excluded(d: dt.date) -> bool:
    return any(a <= d <= b for a, b in EXCLUDE)


def holiday_week(d: dt.date) -> bool:
    return (d.month == 12 and d.day >= 20) or (d.month == 1 and d.day <= 3)


def analyse(files: dict[int, bytes]) -> dict:
    out: dict = {"files": {}, "markets": {}, "blockers": []}
    prim: dict[dt.date, dict] = {}
    for y, blob in sorted(files.items()):
        hdr, rows = read_zip(blob)
        miss = [f for f in REQ_FIELDS + ["CFTC_Contract_Market_Code", "Market_and_Exchange_Names"] if f not in hdr]
        out["files"][str(y)] = {"sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob),
                                "rows": len(rows), "missing_fields": miss}
        if miss:
            out["blockers"].append(f"{y}: chybí pole {miss}")
            continue
        for r in rows:
            name = r["Market_and_Exchange_Names"].strip()
            if not crypto_market(name):
                continue
            code = r["CFTC_Contract_Market_Code"].strip()
            d = parse_date(r)
            m = out["markets"].setdefault(code, {"names": set(), "dates": set()})
            m["names"].add(name)
            if d is None:
                out["blockers"].append(f"{y}: neparsovatelné datum u {code}")
                continue
            m["dates"].add(d)
            if code == PRIMARY_CODE:
                if d in prim:
                    out["blockers"].append(f"duplicitní report {d} u {PRIMARY_CODE}")
                prim[d] = {f: bool(r[f].strip()) for f in REQ_FIELDS}
    for code, m in out["markets"].items():
        ds = sorted(m["dates"])
        out["markets"][code] = {"names": sorted(m["names"]), "n_reports": len(ds),
                                "first": str(ds[0]) if ds else None, "last": str(ds[-1]) if ds else None}
    if PRIMARY_CODE not in out["markets"] or not any("BITCOIN" in n.upper() for n in out["markets"][PRIMARY_CODE]["names"]):
        out["blockers"].append(f"primární kód {PRIMARY_CODE} není BITCOIN CME")
        out["verdict"] = "BLOCKER"
        return out
    ds = sorted(prim)
    gaps = [(str(a), str(b), (b - a).days) for a, b in zip(ds, ds[1:]) if (b - a).days != 7]
    complete = [d for d in ds if all(prim[d].values())]

    def count(lo, hi, drop_hol=False):
        return sum(1 for d in complete if lo <= d <= hi and not excluded(d) and not (drop_hol and holiday_week(d)))

    n_dev, n_hold = count(*DEV), count(*HOLD)
    n_dev_h, n_hold_h = count(*DEV, True), count(*HOLD, True)
    out["primary"] = {
        "code": PRIMARY_CODE, "n_reports": len(ds), "n_complete": len(complete),
        "first": str(ds[0]), "last": str(ds[-1]), "cadence_gaps_ne_7d": gaps,
        "excluded_unknown_pit": sum(1 for d in ds if excluded(d)),
        "pit_rule": f"report_date + {LAG_DAYS} d 00:05 UTC",
        "last_usable_from": str(ds[-1] + dt.timedelta(days=LAG_DAYS)),
        "n_dev": n_dev, "n_hold": n_hold,
        "n_dev_excl_holiday": n_dev_h, "n_hold_excl_holiday": n_hold_h,
    }
    gate = n_dev >= GATE_DEV and n_hold >= GATE_HOLD and not out["blockers"]
    out["verdict"] = "GO_FREEZE_STEP1" if gate else ("BLOCKER" if out["blockers"] else "POWER_NO-GO")
    return out


def fetch() -> tuple[dict[int, bytes], dict]:
    files, http = {}, {}
    for y in YEARS:
        url = BASE.format(y=y)
        req = urllib.request.Request(url, headers={"User-Agent": "xrp-bot-v6 research (PAPER, data-only)"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                files[y] = r.read()
                http[str(y)] = {"url": url, "status": r.status, "last_modified": r.headers.get("Last-Modified")}
        except Exception as e:  # noqa: BLE001
            http[str(y)] = {"url": url, "error": repr(e)[:200]}
    return files, http


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args(argv)
    files, http = fetch()
    res = analyse(files) if files else {"blockers": ["žádný soubor nestažen"], "verdict": "BLOCKER"}
    missing = [y for y in YEARS if y not in files]
    if missing:
        res.setdefault("blockers", []).append(f"nestaženo: {missing}")
        res["verdict"] = "BLOCKER"
    res["http"] = http
    res["fetched_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with open(f"{a.outdir}/results.json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: res.get(k) for k in ("verdict", "primary", "blockers")}, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
