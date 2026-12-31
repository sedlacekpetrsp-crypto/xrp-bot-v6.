"""Forward PAPER prototyp XS_INTRADAY_SEASONALITY_4H — sběr dat po NO-GO (rozhodnutí vlastníka 2026-12-17 v chatu).

NENÍ to ověřená strategie: historický test (PR #127, `c9e0a99`) = NO-GO na G0 (hrubě 4,6 bp/blok vs náklad 18,5 bp).
Cíl: změřit, zda hrubý efekt trvá i forward a kolik z něj sežerou náklady. Výhradně PAPER, veřejná data, žádné klíče,
žádné objednávky, žádný Render.

Pravidla = beze změny jádro `research/xs_intraday_seasonality/engine.py` (zmrazený protokol `b12bf8e`, L = 20).
Odchylky forward režimu (zapsané PŘED startem 2026-12-18 00:00 UTC):
- Kandidátní pool je zmrazen ex ante: top 60 nevyloučených USDT-M perpů podle quote volume za 2026-11 (měsíční zip
  Binance Vision, CHECKSUM). Denní PIT top-30 se vybírá uvnitř poolu; nové listingy po 2026-11 nevstupují.
- Data: měsíční 1h zipy 2026-10 a 2026-11, od 2026-12-01 denní 1h zipy (Vision je zveřejňuje druhý den ⇒ zpoždění ~1 den).
  Panel začíná 2026-10-29 (50 dní před startem: 30 dní historie + 20 dní skóre).
- Poslední vyhodnocený den = poslední den, pro který existuje denní zip BTCUSDT i ETHUSDT. Chybějící svíčka symbolu =
  NaN ⇒ pravidla jádra (nucené uzavření s fee + 0,10 %).
- Jádro na konci segmentu vše zlikviduje; forward přepočet běží vždy od startu, takže poslední blok je likvidační
  (equity je tím konzervativnější o jeden round-trip). Výsledky ×1, ×2, ×3 + benchmark (rovnovážný long top-30).

Použití: python -I research/forward/xs_seasonality_4h/run.py --cache /tmp/vision --outdir research/forward/xs_seasonality_4h
"""
import argparse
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
from datetime import date, datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
from research.xs_intraday_seasonality import engine as E  # noqa: E402

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision/"
ROOT_M = "data/futures/um/monthly/klines/"
ROOT_D = "data/futures/um/daily/klines/"
FORWARD_START = date(2026, 12, 18)
PANEL_START = date(2026, 10, 29)
POOL_MONTH = "2026-11"
POOL_N = 60
L = 20
CAPITAL = 10_000.0
REF_SYMS = ("BTCUSDT", "ETHUSDT")


# ------------------------------------------------------------------ síť + cache (jen GitHub Actions)
def _get(url, tries=4, missing_ok=False):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 and missing_ok:
                return None
            if i == tries - 1:
                raise RuntimeError(f"{url}: {e}") from e
        except Exception as e:                              # noqa: BLE001
            if i == tries - 1:
                raise RuntimeError(f"{url}: {e}") from e
        time.sleep(2 * (i + 1))


def fetch_zip(key, cache, prov):
    """Zip z Vision ověřený `.CHECKSUM`, cache na disku. None = soubor (zatím) neexistuje."""
    path = os.path.join(cache, key)
    if os.path.exists(path):
        blob = open(path, "rb").read()
        sha = hashlib.sha256(blob).hexdigest()
    else:
        url = FILES + urllib.parse.quote(key, safe="/")
        blob = _get(url, missing_ok=True)
        if blob is None:
            return None
        sha = hashlib.sha256(blob).hexdigest()
        chk = _get(url + ".CHECKSUM").decode().split()[0].strip().lower()
        if sha != chk:
            raise RuntimeError(f"CHECKSUM mismatch {key}: {sha} != {chk}")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(blob)
    prov[key] = sha
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return parse_rows(z.read(z.namelist()[0]).decode())


def parse_rows(text):
    out = []
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0].strip().isdigit():
            continue
        ts = int(row[0])
        if ts > 10**14:
            ts //= 1000
        out.append((ts, float(row[1]), float(row[4]), float(row[7])))
    return out


def s3_symbols():
    prefixes, marker = [], ""
    while True:
        q = {"delimiter": "/", "prefix": ROOT_M}
        if marker:
            q["marker"] = marker
        xml = _get(BUCKET + "?" + urllib.parse.urlencode(q)).decode()
        got = re.findall(r"<CommonPrefixes><Prefix>([^<]+)</Prefix></CommonPrefixes>", xml)
        prefixes += got
        if "<IsTruncated>true</IsTruncated>" not in xml:
            break
        nm = re.findall(r"<NextMarker>([^<]+)</NextMarker>", xml)
        marker = nm[0] if nm else got[-1]
    return sorted(p[len(ROOT_M):].strip("/") for p in prefixes)


def build_pool(cache, prov):
    """Top 60 podle quote volume 2026-11 (ex ante, před forward startem)."""
    syms = [s for s in s3_symbols() if not E.excluded(s)]
    vol = {}
    for s in syms:
        rows = fetch_zip(f"{ROOT_M}{s}/1h/{s}-1h-{POOL_MONTH}.zip", cache, prov)
        if rows:
            vol[s] = sum(r[3] for r in rows)
    ranked = sorted(vol, key=lambda s: (-vol[s], s))[:POOL_N]
    return {"built_at": datetime.now(timezone.utc).isoformat(), "rule": f"top {POOL_N} by quote volume {POOL_MONTH}",
            "candidates": len(syms), "with_data": len(vol), "pool": sorted(ranked),
            "qvol": {s: vol[s] for s in ranked}}


# ------------------------------------------------------------------ panel
def keys_for(sym, last_day):
    ks = [f"{ROOT_M}{sym}/1h/{sym}-1h-2026-10.zip", f"{ROOT_M}{sym}/1h/{sym}-1h-2026-11.zip"]
    d = date(2026, 12, 1)
    while d <= last_day:
        ks.append(f"{ROOT_D}{sym}/1h/{sym}-1h-{d.isoformat()}.zip")
        d += timedelta(days=1)
    return ks


def last_complete_day(cache, prov, today, probes=None):
    """Poslední den s denním zipem BTCUSDT i ETHUSDT; `probes` zaznamená výsledek každé zkoušky (diagnostika)."""
    d = today - timedelta(days=1)
    while d >= FORWARD_START - timedelta(days=1):
        ok = all(fetch_zip(f"{ROOT_D}{s}/1h/{s}-1h-{d.isoformat()}.zip", cache, prov) for s in REF_SYMS)
        if probes is not None:
            probes[d.isoformat()] = bool(ok)
        if ok:
            return d
        d -= timedelta(days=1)
    return None


def build_panel(symbols, rows_by_sym, last_day):
    """Hodinová mřížka PANEL_START 00:00 … last_day 23:00 UTC; chybějící svíčka = NaN."""
    t0 = int(datetime(PANEL_START.year, PANEL_START.month, PANEL_START.day, tzinfo=timezone.utc).timestamp() * 1000)
    n_days = (last_day - PANEL_START).days + 1
    H = n_days * 24
    o = np.full((H, len(symbols)), np.nan)
    c = np.full_like(o, np.nan)
    v = np.full_like(o, np.nan)
    for j, s in enumerate(symbols):
        for ts, op, cl, qv in rows_by_sym.get(s, []):
            h = (ts - t0) // 3_600_000
            if 0 <= h < H and (ts - t0) % 3_600_000 == 0:
                o[h, j], c[h, j], v[h, j] = op, cl, qv
    return E.Panel(symbols, t0, o, c, v)


# ------------------------------------------------------------------ vyhodnocení
def evaluate(p):
    d_start = (FORWARD_START - PANEL_START).days
    d_end = p.D - 1
    tables = E.day_tables(p)
    br = E.block_returns(p)
    sched = E.strategy_schedule(p, L, d_start, d_end, tables=tables, br=br)
    out = {"forward_start": FORWARD_START.isoformat(), "days": d_end - d_start + 1, "blocks": len(sched)}
    res1 = None
    for m in (1.0, 2.0, 3.0):
        r = E.simulate(p, sched, mult=m, qvol30=tables[1], capital=CAPITAL, log=(m == 1.0))
        g = np.array([b[3] for b in r["blocks"]])
        cst = np.array([b[4] for b in r["blocks"]])
        eq = E.daily_equity(r)
        out[f"x{int(m)}"] = {"equity_end": r["blocks"][-1][5], "net_return": r["blocks"][-1][5] / CAPITAL - 1,
                             "gross_bp_per_block": float(g.mean() * 1e4), "cost_bp_per_block": float(cst.mean() * 1e4),
                             "max_dd": E.max_dd(eq), "legs": r["legs"], "missing_legs": r["missing_legs"]}
        if m == 1.0:
            res1 = r
            out["x1"]["gross_nw_t"] = E.newey_west_t(g)
            out["x1"]["active_blocks"] = int(sum(1 for b in r["blocks"] if b[6] > 0))
            out["replay_max_rel_err"] = E.replay(r["trades"], CAPITAL)[0]
    bm = E.simulate(p, E.benchmark_schedule(p, d_start, d_end, tables=tables), mult=1.0, qvol30=tables[1],
                    capital=CAPITAL, log=False)
    out["benchmark_long_top30_x1"] = {"net_return": bm["blocks"][-1][5] / CAPITAL - 1,
                                      "max_dd": E.max_dd(E.daily_equity(bm))}
    return out, res1


def track_revisions(outdir, prov, run_at):
    """Retrospektivní revize dat: zip za den ≤ minulý last_day, který v minulém data_source.json chyběl nebo má jiný hash.
    Kumulativně do revisions.json (Dot PR #131 8247674772). Vrací celkový počet revizí."""
    path = os.path.join(outdir, "revisions.json")
    revs = json.load(open(path)) if os.path.exists(path) else []
    try:
        prev = json.load(open(os.path.join(outdir, "data_source.json")))["files_sha256"]
        prev_last = json.load(open(os.path.join(outdir, "summary.json"))).get("last_day")
    except (OSError, ValueError, KeyError):
        prev, prev_last = None, None
    if prev is not None and prev_last:
        for k, sha in sorted(prov.items()):
            m = re.search(r"-1h-(\d{4}-\d{2}-\d{2})\.zip$", k)
            if m and m.group(1) <= prev_last and prev.get(k) != sha:
                revs.append({"detected_run_at": run_at, "file_date": m.group(1), "key": k, "sha256": sha,
                             "kind": "added" if k not in prev else "hash_changed"})
    with open(path, "w") as f:
        json.dump(revs, f, indent=1)
    return len(revs)


def write_outputs(outdir, summary, res, p):
    with open(os.path.join(outdir, "trades.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["seq", "time_utc", "symbol", "kind", "dq", "price", "cost", "equity"])
        for seq, t, sym, kind, dq, price, cost, eq in res["trades"]:
            if kind == "MARK":
                continue
            ts = datetime.fromtimestamp(t / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M")
            w.writerow([seq, ts, sym, kind, f"{dq:.10g}", f"{price:.10g}", f"{cost:.6f}", eq if eq == "" else f"{eq:.4f}"])
    with open(os.path.join(outdir, "blocks.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["block_start_utc", "equity_start", "gross_ret", "cost_ret", "equity_end", "legs"])
        for h0, h1, e0, g, c, e1, n in res["blocks"]:
            ts = datetime.fromtimestamp(p.hour_ms(h0) / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M")
            w.writerow([ts, f"{e0:.4f}", f"{g:.6f}", f"{c:.6f}", f"{e1:.4f}", n])
    forced = [{"time_utc": datetime.fromtimestamp(t / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M"), "symbol": sym,
               "dq": dq, "assumed_price": price, "cost": cost}
              for _, t, sym, kind, dq, price, cost, _ in res["trades"] if kind == "FORCED"]
    summary["unverified_forced_fills"] = forced
    with open(os.path.join(outdir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    x1, x2, x3, bm = summary["x1"], summary["x2"], summary["x3"], summary["benchmark_long_top30_x1"]
    md = f"""# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál {CAPITAL:,.0f} USD.

- Období: {summary['forward_start']} … {summary['last_day']} ({summary['days']} dní, {summary['blocks']} 4h bloků, aktivních {x1['active_blocks']})
- Hrubý výnos: {x1['gross_bp_per_block']:+.2f} bp/blok (NW t {x1['gross_nw_t']:+.2f}); náklady ×1: {x1['cost_bp_per_block']:.2f} bp/blok
- Čistý výsledek ×1 / ×2 / ×3: {x1['net_return']*100:+.2f} % / {x2['net_return']*100:+.2f} % / {x3['net_return']*100:+.2f} %
- Max. propad ×1: {x1['max_dd']*100:.2f} %; benchmark long top-30: {bm['net_return']*100:+.2f} % (max. propad {bm['max_dd']*100:.2f} %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka {summary['replay_max_rel_err']:.2e}; chybějící nohy {x1['missing_legs']}
- Neověřené nohy: {len(forced)} — nucené uzavření (FORCED) při chybějící svíčce za poslední známou cenu; skutečně dosažitelný fill nedoložen ⇒ čistý P/L není přesný (seznam `summary.json:unverified_forced_fills`, Dot PR #131).
- Povaha výsledku: **rekonstruovaný model z dat dostupných v době přepočtu, ne in-time pozorování**; Binance může denní zipy doplnit později a tím revidovat minulé bloky. Retrospektivně doplněné/změněné soubory celkem: {summary.get('retro_revisions', 0)} (`revisions.json`).
- Data: Binance Vision USDT-M 1h, {summary['files']} zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool {summary['pool_n']} symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
"""
    with open(os.path.join(outdir, "STATUS.md"), "w") as f:
        f.write(md)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--today", default=None, help="YYYY-MM-DD (jen pro test); jinak dnešní datum UTC")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else datetime.now(timezone.utc).date()
    prov = {}
    pool_path = os.path.join(a.outdir, "pool.json")
    if os.path.exists(pool_path):
        pool = json.load(open(pool_path))
    else:
        if today > FORWARD_START:
            sys.exit("pool.json chybí a forward už začal — pool se smí sestavit jen ex ante")
        pool = build_pool(a.cache, prov)
        json.dump(pool, open(pool_path, "w"), indent=1, sort_keys=True)
    probes = {}
    last = last_complete_day(a.cache, prov, today, probes)
    status = {"run_at": datetime.now(timezone.utc).isoformat(), "pool_n": len(pool["pool"]), "daily_probes": probes}
    if last is None or last < FORWARD_START:
        status["state"] = "WAITING_FOR_FIRST_FORWARD_DAY"
        json.dump(status, open(os.path.join(a.outdir, "summary.json"), "w"), indent=1, sort_keys=True)
        print("čeká na první forward den", FORWARD_START)
        return 0
    rows = {}
    for s in pool["pool"]:
        rows[s] = []
        for k in keys_for(s, last):
            rows[s] += fetch_zip(k, a.cache, prov) or []
    p = build_panel(pool["pool"], rows, last)
    summary, res = evaluate(p)
    summary.update(status, last_day=last.isoformat(), files=len(prov), state="RUNNING")
    summary["retro_revisions"] = track_revisions(a.outdir, prov, summary["run_at"])
    json.dump({"files_sha256": dict(sorted(prov.items()))}, open(os.path.join(a.outdir, "data_source.json"), "w"), indent=0)
    write_outputs(a.outdir, summary, res, p)
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
