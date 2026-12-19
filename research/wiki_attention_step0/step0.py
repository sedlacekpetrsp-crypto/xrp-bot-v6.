"""WIKI_ATTENTION_SHOCK_1D krok 0 — data + počet událostí, BEZ výnosů (PROTOCOL_STEP0.md, FROZEN 5321cf8).

Čte jen: MediaWiki API (kanonický titul + přesměrování), Wikimedia Pageviews (denní `user` počty),
Binance Vision HTTP HEAD (existence měsíčního souboru, obsah se nečte). Žádné ceny.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import json
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UA = "xrp-bot-v6-research/1.0 (PAPER research; https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6.)"
START = dt.date(2020, 1, 1)
END = dt.date(2026, 11, 29)
FETCH_START = START - dt.timedelta(days=28)
DEV_END = dt.date(2024, 12, 31)
BASE_DAYS = 28
MIN_BASE = 100
SHOCK_MULT = 3.0
COOLDOWN = 7
MIN_COVERAGE = 0.95
SIGMA = 0.04

COINS: dict[str, list[str]] = {
    "BTCUSDT": ["Bitcoin"],
    "ETHUSDT": ["Ethereum"],
    "XRPUSDT": ["XRP_Ledger", "Ripple_(payment_protocol)", "XRP"],
    "LTCUSDT": ["Litecoin"],
    "DOGEUSDT": ["Dogecoin"],
    "ADAUSDT": ["Cardano_(blockchain_platform)"],
    "SOLUSDT": ["Solana_(blockchain_platform)"],
    "DOTUSDT": ["Polkadot_(cryptocurrency)"],
    "BNBUSDT": ["Binance_Coin", "BNB_(cryptocurrency)"],
    "TRXUSDT": ["Tron_(cryptocurrency)"],
    "XLMUSDT": ["Stellar_(payment_network)"],
    "LINKUSDT": ["Chainlink_(blockchain)"],
    "XMRUSDT": ["Monero"],
    "BCHUSDT": ["Bitcoin_Cash"],
    "ETCUSDT": ["Ethereum_Classic"],
    "1000SHIBUSDT": ["Shiba_Inu_(cryptocurrency)"],
    "AVAXUSDT": ["Avalanche_(blockchain_platform)"],
    "EOSUSDT": ["EOS.IO"],
}


# ---------------------------------------------------------------- čistá logika (testovaná offline)
def days(a: dt.date, b: dt.date):
    d = a
    while d <= b:
        yield d
        d += dt.timedelta(days=1)


def detect_events(views: dict[dt.date, int], start=START, end=END) -> list[tuple[dt.date, float]]:
    """Šoky jedné mince: V(D) ≥ 3·median(V[D−28..D−1]), báze úplná a ≥ 100; cooldown 7 dní."""
    out: list[tuple[dt.date, float]] = []
    blocked_until = None
    for d in days(start, end):
        if blocked_until and d <= blocked_until:
            continue
        v = views.get(d)
        if v is None:
            continue
        base = [views.get(d - dt.timedelta(days=k)) for k in range(1, BASE_DAYS + 1)]
        if any(x is None for x in base):
            continue
        b = statistics.median(base)
        if b < MIN_BASE:
            continue
        if v >= SHOCK_MULT * b:
            out.append((d, v / b))
            blocked_until = d + dt.timedelta(days=COOLDOWN)
    return out


def coverage(views: dict[dt.date, int], start=START, end=END) -> float:
    tot = (end - start).days + 1
    return sum(1 for d in days(start, end) if views.get(d, 0) > 0) / tot


def n_eff(event_dates) -> dict:
    ds = sorted(set(event_dates))
    dev = [d for d in ds if d <= DEV_END]
    hold = [d for d in ds if d > DEV_END]
    return {"total": len(ds), "dev": len(dev), "holdout": len(hold)}


def verdict(n_ok_coins: int, n_failed_coins: int, ne: dict) -> str:
    if n_failed_coins > 3 or n_ok_coins < 10:
        return "DATA_BLOCKED"
    if ne["total"] >= 300 and ne["holdout"] >= 75:
        return "STEP0_GO"
    return "POWER_NO-GO"


def mde(n: int) -> float | None:
    return round(2.8 * SIGMA / n ** 0.5, 5) if n > 0 else None


def month_after(d: dt.date) -> str:
    n = d + dt.timedelta(days=1)
    return f"{n.year:04d}-{n.month:02d}"


# ---------------------------------------------------------------- síť
def get_json(url: str, tries: int = 6):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            last = f"HTTP {e.code}"
        except Exception as e:  # noqa: BLE001
            last = repr(e)
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def head_ok(url: str, tries: int = 4) -> bool:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status == 200
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return False
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"HEAD {url} failed")


def resolve_titles(seed: list[str]) -> dict:
    canon, titles, missing = [], set(), []
    for t in seed:
        q = urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2, "titles": t.replace("_", " "),
                                    "redirects": 1, "prop": "redirects", "rdnamespace": 0, "rdlimit": "max"})
        js = get_json(f"https://en.wikipedia.org/w/api.php?{q}")
        pages = (js or {}).get("query", {}).get("pages", [])
        if not pages or pages[0].get("missing"):
            missing.append(t)
            continue
        p = pages[0]
        canon.append(p["title"])
        titles.add(p["title"])
        for r in p.get("redirects", []) or []:
            titles.add(r["title"])
    return {"seed": seed, "canonical": sorted(set(canon)), "titles": sorted(titles), "missing": missing}


def fetch_views(title: str) -> dict[dt.date, int]:
    t = urllib.parse.quote(title.replace(" ", "_"), safe="")
    url = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
           f"{t}/daily/{FETCH_START:%Y%m%d}00/{END:%Y%m%d}00")
    js = get_json(url)
    out: dict[dt.date, int] = {}
    for it in (js or {}).get("items", []):
        d = dt.datetime.strptime(it["timestamp"][:8], "%Y%m%d").date()
        out[d] = out.get(d, 0) + int(it["views"])
    return out


def coin_views(seed: list[str]) -> tuple[dict, dict[dt.date, int]]:
    meta = resolve_titles(seed)
    total: dict[dt.date, int] = {}
    with ThreadPoolExecutor(4) as ex:
        for series in ex.map(fetch_views, meta["titles"]):
            for d, v in series.items():
                total[d] = total.get(d, 0) + v
    return meta, total


# ---------------------------------------------------------------- běh
def run(outdir: Path) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    res = {"protocol": "research/wiki_attention_step0/PROTOCOL_STEP0.md (FROZEN 5321cf8)", "coins": {},
           "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "prices_read": False}
    rows, events, failed = [], [], []
    for sym, seed in COINS.items():
        try:
            meta, views = coin_views(seed)
        except Exception as e:  # noqa: BLE001
            failed.append(sym)
            res["coins"][sym] = {"error": str(e)[:300]}
            continue
        cov = coverage(views)
        info = {**meta, "coverage": round(cov, 4), "n_titles": len(meta["titles"])}
        for d in days(FETCH_START, END):
            if d in views:
                rows.append((sym, d.isoformat(), views[d]))
        if cov < MIN_COVERAGE:
            info["excluded"] = "coverage<0.95"
            res["coins"][sym] = info
            continue
        ev = detect_events(views)
        months = sorted({month_after(d) for d, _ in ev})
        avail = {}
        for m in months:
            avail[m] = head_ok(f"https://data.binance.vision/data/futures/um/monthly/klines/{sym}/1d/{sym}-1d-{m}.zip")
        kept = [(d, r) for d, r in ev if avail.get(month_after(d))]
        info.update({"events_raw": len(ev), "events_tradable": len(kept)})
        res["coins"][sym] = info
        events += [(sym, d, r) for d, r in kept]
    ok = sum(1 for c in res["coins"].values() if "error" not in c and "excluded" not in c)
    ne = n_eff([d for _, d, _ in events])
    res.update({"n_coins_ok": ok, "failed": failed, "n_events": len(events), "n_eff": ne,
                "mde_1d_sigma4pct": mde(ne["total"]), "mde_holdout": mde(ne["holdout"]),
                "verdict": verdict(ok, len(failed), ne)})
    with gzip.open(outdir / "daily_views.csv.gz", "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["symbol", "date", "user_views"])
        w.writerows(rows)
    with open(outdir / "events.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["symbol", "date", "ratio_v_over_base"])
        for s, d, r in sorted(events, key=lambda x: (x[1], x[0])):
            w.writerow([s, d.isoformat(), f"{r:.3f}"])
    (outdir / "step0.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args(argv)
    r = run(Path(a.outdir))
    print(json.dumps({k: r[k] for k in ("verdict", "n_coins_ok", "failed", "n_events", "n_eff", "mde_1d_sigma4pct")}))


if __name__ == "__main__":
    sys.exit(main())
