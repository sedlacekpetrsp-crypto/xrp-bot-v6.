"""DODATEK 2 — výkonový běh okna E (jediný; PIPELINE_E.md). Jen veřejné GET, bez klíčů, bez DB, bez objednávek.

Použití: python -I run_e.py <adresář se skripty a vstupy e_*.tsv/json> <výstupní adresář>
Výstupy: results.json, markets.csv, legs.csv, trades_windows.csv, population.json, SHA256SUMS (raw/ jen do artefaktu).
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import sys
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path


def load(src_dir: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, src_dir / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def read_tsv(p: Path):
    lines = p.read_text().strip().splitlines()
    return [ln.split("\t") for ln in lines[1:]]


def fetch_market(fb, slug, out, sums):
    raw, err = fb.get_retry(fb.GAMMA.format(slug=slug))
    meta = None
    if raw is not None:
        (out / "raw" / f"{slug}.gamma.json").write_bytes(raw)
        sums.append(f"{hashlib.sha256(raw).hexdigest()}  raw/{slug}.gamma.json")
        try:
            meta = fb.parse_tokens(raw)
            evs = json.loads(raw)
            if meta is not None and (not meta.get("conditionId") or evs[0].get("slug") != slug):
                meta = None  # chybí conditionId nebo jiný event ⇒ bez tokenu (integrita)
        except Exception:  # noqa: BLE001 — vadná odpověď ⇒ bez tokenu, ne pád běhu (review #184 MAJOR 2)
            meta = None
    trades, pages_ok, natural_end, npages, cursor = [], True, False, 0, None
    if meta is not None:
        while npages < fb.MAX_PAGES:
            url = fb.TRADES.format(cid=meta["conditionId"], lim=fb.LIMIT)
            if cursor:
                url += "&cursor=" + urllib.parse.quote(cursor, safe="")
            raw, err = fb.get_retry(url)
            if raw is None:
                pages_ok = False
                break
            name = f"{slug}.trades.{npages:03d}.json"
            (out / "raw" / name).write_bytes(raw)
            sums.append(f"{hashlib.sha256(raw).hexdigest()}  raw/{name}")
            npages += 1
            try:
                body = json.loads(raw)
            except ValueError:
                body = None
            page = body.get("data") if isinstance(body, dict) else None
            if not isinstance(page, list):
                pages_ok = False
                break
            trades.extend(page)
            cursor = (body.get("pagination") or {}).get("next_cursor")
            if not cursor:
                natural_end = True
                break
            time.sleep(0.2)
    return meta, pages_ok, natural_end, trades, npages, err


def main(src: str, out_dir: str) -> int:
    src_dir, out = Path(src), Path(out_dir)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    ev, asm, fb = load(src_dir, "eval_d2"), load(src_dir, "assemble_d2"), load(src_dir, "fetch_0b")
    fills = asm.parse_fills(read_tsv(src_dir / "e_fills.tsv"))
    settles, dup = asm.parse_settlements(read_tsv(src_dir / "e_settlements.tsv"))
    dep = json.loads((src_dir / "e_deploys.json").read_text())
    pop, recon_why = asm.population(fills, settles, dup, [float(t) for t in dep["deploy_ts"]])
    sums, fetched, fetch_log = [], {}, []
    for slug in pop["eval"]:
        meta, ok, nat, trades, npages, err = fetch_market(fb, slug, out, sums)
        comp, why = asm.complete_history(meta, ok, nat, trades, fills[slug][0][1])
        fetched[slug] = {"meta": meta, "complete": comp, "trades": trades}
        fetch_log.append({"slug": slug, "complete": comp, "reason": why, "pages": npages, "n_trades": len(trades),
                          "err": err})
        time.sleep(0.2)
    markets, n_tok, n_comp, excl = asm.build_markets(ev, pop, fills, settles, fetched)
    stats = asm.integrity_stats(pop, n_tok, n_comp, dep["instant_pair_code_changed"])
    res = ev.evaluate(markets, stats, asm.c_markets(pop, fills))

    # Per-trh a per-noha výstupy pro nezávislý přepočet (bez raw JSON).
    with open(out / "markets.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["slug", "settle_ts", "winner", "rate"] + [f"pnl_L{lat}_k{k}" for lat in (1, 2, 5) for k in (1, 2, 3)]
                   + ["state_L2"])
        for m in markets:
            row = [m.slug, m.settle_ts, m.winner, m.rate]
            for lat in (1, 2, 5):
                for k in (1, 2, 3):
                    row.append(repr(ev.market_pnl(m, k, lat)[0]))
            row.append(ev.market_pnl(m, 1, 2)[1])
            w.writerow(row)
    with open(out / "legs.csv", "w", newline="") as fh, open(out / "trades_windows.csv", "w", newline="") as fw:
        w, ww = csv.writer(fh), csv.writer(fw)
        w.writerow(["slug", "side", "ts", "shares", "cost", "p_net", "need_shares", "feasible_L1", "feasible_L2", "feasible_L5"])
        ww.writerow(["slug", "leg_side", "leg_ts", "trade_ts", "taker_side", "price", "size"])
        for m in markets:
            for i, lg in enumerate(m.legs):
                p = ev.net_price(lg.cost / lg.shares, m.rate)
                need = ev.overlap_shares(m.legs, i)
                w.writerow([m.slug, lg.side, repr(lg.ts), lg.shares, lg.cost, repr(p), need]
                           + [int(ev.leg_feasible(lg, p, lat, ev.W, need)) for lat in (1, 2, 5)])
                lo, hi = math.floor(lg.ts) + 1, math.floor(lg.ts) + 5 + ev.W
                for tr in lg.trades:
                    if lo <= tr.ts <= hi:
                        ww.writerow([m.slug, lg.side, repr(lg.ts), tr.ts, tr.side, repr(tr.price), repr(tr.size)])
    population = {k: v for k, v in pop.items()}
    population.update({"recon_why": recon_why, "excl_fetch": excl, "dup_settlements": sorted(dup),
                       "deploys": dep, "fetch_log": fetch_log})
    (out / "population.json").write_text(json.dumps(population, indent=1, sort_keys=True))
    summary = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "stats": stats,
               "counts": {k: len(v) for k, v in pop.items()}, "n_markets_evaluated": len(markets),
               "n_c": len(pop["c"]), **res}
    (out / "results.json").write_text(json.dumps(summary, indent=1, sort_keys=True, default=str))
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    print("RESULT " + json.dumps({k: summary[k] for k in ("verdict", "issues", "counts", "n_markets_evaluated")
                                  if k in summary}, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
