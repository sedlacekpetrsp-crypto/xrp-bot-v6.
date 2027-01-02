"""RSI(2) pullback BEZ filtru SMA200 — test podle research/rsi2_nofilter/PROTOCOL.md (PAPER, veřejná data).

Znovu používá kód PR #13 (`research/rsi2_pullback/run.py`) beze změny; jediný rozdíl je `trend=False`.

    python -m research.rsi2_nofilter.run --cache /tmp/vision-1d --outdir research/rsi2_nofilter
"""
import argparse
import csv
import hashlib
import json
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from research.rsi2_pullback import run as base

FORWARD_START = date(2026, 11, 7)
FORWARD_SYMBOLS = ("BTCUSDT", "ETHUSDT", "XRPUSDT", "LTCUSDT")
FORWARD_HISTORY = (2025, 9)
TOL = 1e-6


def evaluate(market):
    res = {"strategy": {}, "with_filter": {}, "buy_hold": {}, "per_symbol": {}}
    ledger = []
    for period in base.PERIODS:
        for mult in base.COST_MULTIPLIERS:
            key = f"{period}/x{mult}"
            res["buy_hold"][key] = base.run_bh(market, period, mult)
            b, ps, tr = base.run_variant(market, period, mult, trend=False)
            res["strategy"][key], res["per_symbol"][key] = b, ps
            ledger += [{"variant": "RSI2_NO_SMA200", "period": period, "cost_multiplier": mult, **t} for t in tr]
            f, _, ftr = base.run_variant(market, period, mult)
            res["with_filter"][key] = f
            ledger += [{"variant": "RSI2_WITH_SMA200", "period": period, "cost_multiplier": mult, **t} for t in ftr]
    res["verdict"] = verdict(res)
    res["recount"] = recount(res, ledger)
    return res, ledger


def verdict(res):
    checks = dict(base.verdict(res)["checks"])
    f2, w2 = res["strategy"]["final_test/x2"], res["with_filter"]["final_test/x2"]
    checks["6_final_x2_net_and_sharpe_beat_with_filter"] = f2["net_pnl"] > w2["net_pnl"] and f2["sharpe"] > w2["sharpe"]
    return {"checks": checks, "status": "KANDIDÁT NA FORWARD PAPER" if all(checks.values()) else "ZAMÍTNUTO"}


def recount(res, ledger):
    """Nezávislý přepočet z ledgeru: součet net_pnl a počet obchodů = souhrn (vše uzavřeno na konci období)."""
    bad = []
    for variant, block in (("RSI2_NO_SMA200", "strategy"), ("RSI2_WITH_SMA200", "with_filter")):
        for key, m in res[block].items():
            period, mult = key.split("/x")
            rows = [r for r in ledger if r["variant"] == variant and r["period"] == period
                    and r["cost_multiplier"] == int(mult)]
            if len(rows) != m["trades"] or abs(sum(r["net_pnl"] for r in rows) - m["net_pnl"]) > TOL * max(1, abs(m["net_pnl"])):
                bad.append(f"{variant}/{key}")
    if bad:
        raise RuntimeError("recount mismatch: " + ", ".join(bad))
    return {"status": "MATCH", "blocks": 2 * len(res["strategy"])}


# ------------------------------------------------------------------ forward (popisný, ne kritérium)
def load_forward(cache, today, fetcher=base.fetch):
    market, manifest = {}, []
    for s in FORWARD_SYMBOLS:
        bars = {}
        y, m = FORWARD_HISTORY
        while (y, m) <= base.LAST_MONTH:
            url = f"https://data.binance.vision/data/spot/monthly/klines/{s}/1d/{s}-1d-{y}-{m:02d}.zip"
            payload = _get(cache, url, fetcher)
            manifest.append({"url": url, "sha256": hashlib.sha256(payload).hexdigest()})
            for b in base.parse(payload):
                bars[b["ts"]] = b
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        d = date(2026, 11, 1)
        while d < today:
            url = f"https://data.binance.vision/data/spot/daily/klines/{s}/1d/{s}-1d-{d.isoformat()}.zip"
            try:
                payload = _get(cache, url, fetcher)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    break  # ještě nezveřejněno: forward končí posledním souvislým dnem
                raise
            manifest.append({"url": url, "sha256": hashlib.sha256(payload).hexdigest()})
            for b in base.parse(payload):
                bars[b["ts"]] = b
            d += timedelta(days=1)
        ts = sorted(bars)
        if any(b - a != 86_400_000 for a, b in zip(ts, ts[1:])):
            raise RuntimeError(f"{s}: gap in daily bars")
        market[s] = [bars[t] for t in ts]
    return market, manifest


def _get(cache, url, fetcher):
    p = Path(cache) / url.rsplit("/", 1)[1]
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(fetcher(url))
    return p.read_bytes()


def forward_block(fmarket):
    """Obě varianty od 2026-11-07, ×1 a ×2, otevřené pozice oceněny k poslednímu close (nucené uzavření)."""
    end = min(base.day(fmarket[s][-1]["ts"]) for s in FORWARD_SYMBOLS)
    out = {"start": FORWARD_START.isoformat(), "end": end.isoformat(), "symbols": list(FORWARD_SYMBOLS),
           "note": "popisné, ne kritérium; konec = nucené ocenění za close", "variants": {}}
    for name, trend in (("no_sma200", False), ("with_sma200", True)):
        for mult in (1, 2):
            trades, curves = [], []
            for s in FORWARD_SYMBOLS:
                tr, cv = base.simulate(fmarket[s], FORWARD_START, end, mult, s, trend=trend,
                                       equity=base.START_EQUITY / len(FORWARD_SYMBOLS))
                trades += tr
                curves.append(cv)
            eq = {}
            for cv in curves:
                for d, v in cv.items():
                    eq[d] = eq.get(d, 0.0) + v
            last = eq[max(eq)]
            out["variants"][f"{name}/x{mult}"] = {
                "trades": len(trades), "wins": sum(1 for t in trades if t["net_pnl"] > 0),
                "net_pnl": sum(t["net_pnl"] for t in trades), "return_pct": 100 * (last / base.START_EQUITY - 1),
                "trades_list": trades}
    bh = []
    for s in FORWARD_SYMBOLS:
        sel = [b for b in fmarket[s] if FORWARD_START <= base.day(b["ts"]) <= end]
        bh.append(sel[-1]["close"] / sel[0]["open"] - 1)
    out["buy_hold_return_pct"] = 100 * sum(bh) / len(bh)
    return out


def report(res, fwd):
    v = res["verdict"]
    L = ["# RSI(2) pullback BEZ filtru SMA200 — výsledky (protokol `PROTOCOL.md`)", "",
         f"**Verdikt: {v['status']}**", "", "| kritérium | splněno |", "|---|---|"]
    L += [f"| {k} | {'ano' if ok else 'NE'} |" for k, ok in v["checks"].items()]
    L += ["", f"Nezávislý přepočet z `trades.csv`: {res['recount']['status']} ({res['recount']['blocks']} bloků).", "",
          "## Koš BTC/ETH 2 × 50 %: bez filtru vs s filtrem vs buy & hold", "",
          "| období | náklady | BEZ filtru výnos % | Sharpe | max DD % | obch. | PF | S filtrem výnos % | Sharpe | max DD % | obch. | B&H výnos % | B&H Sharpe | B&H DD % |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in base.PERIODS:
        for m in base.COST_MULTIPLIERS:
            k = f"{p}/x{m}"
            g, w, b = res["strategy"][k], res["with_filter"][k], res["buy_hold"][k]
            L.append(f"| {p} | ×{m} | {g['return_pct']:.1f} | {g['sharpe']:.2f} | {g['max_drawdown_pct']:.1f} | {g['trades']} | "
                     f"{g['profit_factor']:.2f} | {w['return_pct']:.1f} | {w['sharpe']:.2f} | {w['max_drawdown_pct']:.1f} | "
                     f"{w['trades']} | {b['return_pct']:.1f} | {b['sharpe']:.2f} | {b['max_drawdown_pct']:.1f} |")
    if fwd:
        L += ["", f"## Forward {fwd['start']} .. {fwd['end']} (BTC/ETH/XRP/LTC, popisné, NENÍ kritérium)", "",
              f"Buy & hold průměr: {fwd['buy_hold_return_pct']:.1f} %.", "",
              "| varianta | obchody | výhry | čistý P/L | výnos % |", "|---|---|---|---|---|"]
        for k, x in fwd["variants"].items():
            L.append(f"| {k} | {x['trades']} | {x['wins']} | {x['net_pnl']:.2f} | {x['return_pct']:.2f} |")
    L += ["", "Není slepý test (validace této varianty byla známa z PR #13). N +1. Výhradně PAPER výzkum; "
          "ani kladný verdikt neznamená ziskovou strategii.", ""]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args(argv)
    market, manifest = base.load(a.cache)
    res, ledger = evaluate(market)
    fwd, fman = None, []
    try:
        fmarket, fman = load_forward(a.cache, datetime.now(timezone.utc).date())
        fwd = forward_block(fmarket)
    except Exception as exc:  # forward je jen popisný; chyba nesmí zneplatnit hlavní test
        fwd = None
        res["forward_error"] = f"{type(exc).__name__}: {exc}"
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    fields = ["variant", "period", "cost_multiplier", "symbol", "entry_day", "exit_day", "exit_reason", "entry_px",
              "exit_px", "qty", "gross_pnl", "fees", "net_pnl"]
    with (out / "trades.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(ledger)
    res["forward"] = fwd
    (out / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    (out / "data_source.json").write_text(json.dumps({"archives": manifest, "forward_archives": fman}, indent=0) + "\n")
    (out / "RESULTS.md").write_text(report(res, fwd))
    print(json.dumps({"verdict": res["verdict"], "recount": res["recount"],
                      "forward_end": fwd and fwd["end"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
