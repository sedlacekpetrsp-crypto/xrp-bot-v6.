"""DODATEK 2 krok 0b — stažení veřejných obchodů 40 trhů okna D + datová brána (KROK_0B_PROTOKOL.md §3–§5).

Jen veřejné GET (Gamma API, data-api.polymarket.com), bez klíčů a objednávek. Bez PnL a bez verdiktu o výkonu.
Použití: python -I fetch_0b.py <adresář s sample_0b.tsv, fills_0b.tsv, eval_d2.py> <výstupní adresář>
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

GAMMA = "https://gamma-api.polymarket.com/events?slug={slug}"
TRADES = "https://data-api.polymarket.com/v2/trades?condition={cid}&limit={lim}&taker_only=true"  # v1 retired (HTTP 410)
LIMIT = 1000
MAX_PAGES = 20  # = 20 000 obchodů, analogie stropu offsetu 10 000 v1 (KROK_0B_DODATEK_1)
PRE = 60
FIELDS = ("token_id", "side", "price", "size", "timestamp")
GATE_MIN = 38


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "paper-research/1.0 (d2 data gate)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def get_retry(url: str, tries: int = 3):
    err = None
    for i in range(tries):
        try:
            return get(url), None
        except Exception as e:  # noqa: BLE001
            err = repr(e)[:200]
            time.sleep(1.0 + i)
    return None, err


def parse_tokens(raw: bytes):
    evs = json.loads(raw)
    if not evs or not evs[0].get("markets"):
        return None
    m = evs[0]["markets"][0]
    toks = m.get("clobTokenIds")
    outs = m.get("outcomes")
    toks = json.loads(toks) if isinstance(toks, str) else toks
    outs = json.loads(outs) if isinstance(outs, str) else outs
    fs = m.get("feeSchedule") or {}
    rate = fs.get("rate") if isinstance(fs, dict) else None
    if not toks or not outs or len(toks) != 2 or len(outs) != 2:
        return None
    side = {}
    for o, t in zip(outs, toks):
        if str(o).lower() == "up":
            side["UP"] = str(t)
        elif str(o).lower() == "down":
            side["DOWN"] = str(t)
    if set(side) != {"UP", "DOWN"} or rate is None:
        return None
    return {"conditionId": m.get("conditionId"), "tokens": side, "rate": float(rate)}


def market_complete(meta, pages_ok, natural_end, trades, first_fill_ts):
    """KROK_0B_PROTOKOL §4. Vrací (bool, důvod)."""
    if meta is None:
        return False, "gamma"
    if not pages_ok:
        return False, "page_error"
    if any(any(t.get(f) is None for f in FIELDS) for t in trades):
        return False, "fields"
    if natural_end:
        return True, "natural_end"
    for side, tok in meta["tokens"].items():
        ts = [int(t["timestamp"]) for t in trades if str(t["token_id"]) == tok]
        if not ts or min(ts) > first_fill_ts - PRE:
            return False, f"coverage_{side}"
    return True, "coverage"


def load_eval(src_dir: Path):
    spec = importlib.util.spec_from_file_location("eval_d2", src_dir / "eval_d2.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["eval_d2"] = mod  # dataclasses potřebují modul v sys.modules
    spec.loader.exec_module(mod)
    return mod


def main(src: str, out_dir: str) -> int:
    src_dir, out = Path(src), Path(out_dir)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    ev = load_eval(src_dir)
    sample = [ln.split("\t") for ln in (src_dir / "sample_0b.tsv").read_text().strip().splitlines()[1:]]
    fills = defaultdict(list)
    for ln in (src_dir / "fills_0b.tsv").read_text().strip().splitlines()[1:]:
        slug, side, ts, sh, cost = ln.split("\t")
        fills[slug].append((side, float(ts), float(sh), float(cost)))
    sums, res = [], []
    for seg, slug, ff, st in sample:
        rec = {"seg": seg, "slug": slug, "first_fill_ts": float(ff), "settle_ts": float(st)}
        raw, err = get_retry(GAMMA.format(slug=slug))
        meta = None
        if raw is not None:
            (out / "raw" / f"{slug}.gamma.json").write_bytes(raw)
            sums.append(f"{hashlib.sha256(raw).hexdigest()}  raw/{slug}.gamma.json")
            meta = parse_tokens(raw)
        rec["gamma_err"] = err
        rec["meta"] = meta
        trades, pages_ok, natural_end, npages, cursor = [], True, False, 0, None
        if meta is not None:
            while npages < MAX_PAGES:
                url = TRADES.format(cid=meta["conditionId"], lim=LIMIT)
                if cursor:
                    url += "&cursor=" + urllib.parse.quote(cursor, safe="")
                raw, err = get_retry(url)
                if raw is None:
                    pages_ok, rec["page_err"] = False, f"page {npages}: {err}"
                    break
                name = f"{slug}.trades.{npages:03d}.json"
                (out / "raw" / name).write_bytes(raw)
                sums.append(f"{hashlib.sha256(raw).hexdigest()}  raw/{name}")
                npages += 1
                body = json.loads(raw)
                page = body.get("data") if isinstance(body, dict) else None
                if not isinstance(page, list):
                    pages_ok, rec["page_err"] = False, f"page {npages}: no data list"
                    break
                trades.extend(page)
                cursor = (body.get("pagination") or {}).get("next_cursor")
                if not cursor:
                    natural_end = True
                    break
                time.sleep(0.3)
        ok, why = market_complete(meta, pages_ok, natural_end, trades, float(ff))
        rec.update(complete=ok, reason=why, n_trades=len(trades), pages=npages, natural_end=natural_end)
        if trades:
            rec["min_trade_ts"] = min(int(t["timestamp"]) for t in trades if t.get("timestamp") is not None)
            rec["max_trade_ts"] = max(int(t["timestamp"]) for t in trades if t.get("timestamp") is not None)
        # Popis §5 (jen kompletní trhy)
        if ok:
            by_tok = defaultdict(list)
            tx = defaultdict(set)
            for t in trades:
                by_tok[str(t["token_id"])].append(ev.Trade(int(t["timestamp"]), str(t["side"]), float(t["price"]),
                                                        float(t["size"])))
                if t.get("transaction_hash"):
                    tx[t["transaction_hash"]].add(str(t["token_id"]))
            both = sum(1 for t in trades if len(tx.get(t.get("transaction_hash"), ())) == 2)
            rec["share_tx_both_tokens"] = both / len(trades) if trades else None
            legs = []
            for side, ts, sh, cost in fills.get(slug, []):
                leg = ev.Leg(side, ts, sh, cost, by_tok[meta["tokens"][side]])
                p = ev.net_price(cost / sh, meta["rate"])
                legs.append({"side": side, "ts": ts, "p": round(p, 6),
                             **{f"feasible_L{lat}": ev.leg_feasible(leg, p, lat) for lat in (1, 2, 5)}})
            rec["legs"] = legs
        res.append(rec)
        print(json.dumps({k: rec.get(k) for k in ("slug", "complete", "reason", "n_trades", "pages",
                                                  "min_trade_ts", "first_fill_ts", "page_err", "gamma_err")}))
        time.sleep(0.3)
    n_ok = sum(r["complete"] for r in res)
    legs = [lg for r in res if r["complete"] for lg in r.get("legs", [])]
    summary = {"fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "n_markets": len(res),
               "n_complete": n_ok, "gate": "GO" if n_ok >= GATE_MIN else "NO-GO",
               "reasons": {k: sum(1 for r in res if r["reason"] == k) for k in {r["reason"] for r in res}},
               "n_legs_desc": len(legs),
               **{f"feasible_share_L{lat}": (sum(lg[f"feasible_L{lat}"] for lg in legs) / len(legs) if legs else None)
                  for lat in (1, 2, 5)}}
    (out / "markets_0b.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    (out / "gate_0b.json").write_text(json.dumps(summary, indent=1, sort_keys=True))
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    print("SUMMARY " + json.dumps(summary, sort_keys=True))
    for r in res:
        if r["complete"]:
            print("LEGS", r["slug"], json.dumps(r.get("legs")), "tx_both", r.get("share_tx_both_tokens"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
