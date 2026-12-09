"""H-AUCTION-01 krok 0 (issue #102). Read-only veřejné XRPL JSON-RPC + výpis S3 Binance Vision.

Viz PROTOCOL.md. Žádné klíče, transakce ani zápisy. Výstup: řádky `H_AUCTION_JSON <json>` do logu + run/*.json.
Čisté funkce (parsování metadat, obsazenost slotu, denní medián, brána) jsou testované offline v tests/.
"""
from __future__ import annotations

import hashlib
import json
import re
import statistics
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RIPPLE_EPOCH = 946684800
WIN_START, WIN_END = 847497600, 850089600  # 2026-11-09 00:00Z .. 2026-12-09 00:00Z (ripple epoch)
DAYS = 30
ENDPOINTS = ("https://s2.ripple.com:51234/", "https://xrplcluster.com/")
MAX_PAGES = 150
PAGE_LIMIT = 400
GATE_RATIO = 0.13
AMM_TX = {"AMMBid", "AMMDeposit", "AMMWithdraw", "AMMVote", "AMMCreate", "AMMDelete", "AMMClawback"}
POOLS = [
    {"id": "P1_RLUSD", "currency": "524C555344000000000000000000000000000000",
     "issuer": "rMxCKbEDwqr76QuheSUMdEGf4B9xJ8m5De", "domain": "ripple.com"},
    {"id": "P2_USD_BITSTAMP", "currency": "USD", "issuer": "rvYAfWj5gh67oV6fW32ZzP3Aw4Eubs59B", "domain": "bitstamp.net"},
    {"id": "P3_USD_GATEHUB", "currency": "USD", "issuer": "rhub8VRN55s94qWKDv6jmDy1pUykJzF3wq", "domain": "gatehub.net"},
    {"id": "P4_USDC", "currency": "5553444300000000000000000000000000000000",
     "issuer": "rGm7WCVp9gb4jZHWTEtGUr4dd74z2XuWhE", "domain": "circle.com"},
]
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"


# ---------------------------------------------------------------- pure helpers (tested offline)
def _nodes(meta):
    for n in (meta or {}).get("AffectedNodes", []):
        for kind in ("ModifiedNode", "CreatedNode", "DeletedNode"):
            if kind in n:
                yield kind, n[kind]


def amm_state(meta) -> dict | None:
    """Final AMM ledger-object fields after the tx (AuctionSlot, LPTokenBalance, TradingFee).

    Adds `_prev_lp` = LPTokenBalance before the tx when the tx changed it (AMMBid burns part of the price)."""
    for _, node in _nodes(meta):
        if node.get("LedgerEntryType") == "AMM":
            st = dict(node.get("FinalFields") or node.get("NewFields") or {})
            prev = (node.get("PreviousFields") or {}).get("LPTokenBalance")
            if isinstance(prev, dict):
                st["_prev_lp"] = prev.get("value")
            return st
    return None


def xrp_delta(meta, amm: str) -> int:
    for _, node in _nodes(meta):
        if node.get("LedgerEntryType") == "AccountRoot":
            ff = node.get("FinalFields") or {}
            pf = node.get("PreviousFields") or {}
            if ff.get("Account") == amm and "Balance" in pf:
                return int(ff["Balance"]) - int(pf["Balance"])
    return 0


def stable_line(meta, amm: str, currency: str, issuer: str):
    """(abs delta, final abs balance or None, previous abs balance or None) of the AMM trust line."""
    for _, node in _nodes(meta):
        if node.get("LedgerEntryType") != "RippleState":
            continue
        ff = node.get("FinalFields") or node.get("NewFields") or {}
        pf = node.get("PreviousFields") or {}
        parties = {(ff.get("HighLimit") or {}).get("issuer"), (ff.get("LowLimit") or {}).get("issuer")}
        if parties != {amm, issuer} or (ff.get("Balance") or {}).get("currency") != currency:
            continue
        fin = abs(float(ff["Balance"]["value"]))
        prev = abs(float(pf["Balance"]["value"])) if "Balance" in pf else None
        return (abs(fin - prev) if prev is not None else 0.0), fin, prev
    return 0.0, None, None


def classify(tx: dict, meta: dict, amm: str, currency: str, issuer: str) -> dict:
    ok = (meta or {}).get("TransactionResult") == "tesSUCCESS"
    ttype = tx.get("TransactionType")
    dx = xrp_delta(meta, amm)
    ds, fin, prev = stable_line(meta, amm, currency, issuer)
    kind = "fail" if not ok else (ttype if ttype in AMM_TX else ("swap" if dx != 0 and ds > 0 else "other"))
    return {"hash": tx.get("hash"), "date": int(tx.get("date", 0)), "kind": kind, "account": tx.get("Account"),
            "xrp_delta": dx, "usd": ds if kind == "swap" else 0.0, "stable_final": fin, "stable_prev": prev,
            "amm": amm_state(meta) if ok else None}


def min_slot_price(lp_tokens: float, trading_fee: int) -> float:
    return lp_tokens * (trading_fee / 100000.0) / 25.0


def union_coverage(intervals, start: int, end: int) -> float:
    """Fraction of [start, end) covered by union of [a, b) intervals."""
    clipped = sorted((max(a, start), min(b, end)) for a, b in intervals if b > start and a < end)
    total, cur_a, cur_b = 0, None, None
    for a, b in clipped:
        if b <= a:
            continue
        if cur_b is None or a > cur_b:
            if cur_b is not None:
                total += cur_b - cur_a
            cur_a, cur_b = a, b
        else:
            cur_b = max(cur_b, b)
    if cur_b is not None:
        total += cur_b - cur_a
    return total / (end - start)


def day_index(ripple_ts: int) -> int:
    return (ripple_ts - WIN_START) // 86400


def daily_ratio_median(rows: list[dict], tvl_now: float, start_balance: float | None) -> dict:
    """rows chronological (window only). Zero-volume days count. TVL per day = 2 x end-of-day stable balance."""
    vol = [0.0] * DAYS
    bal_end = [None] * DAYS
    for r in rows:
        d = day_index(r["date"])
        if 0 <= d < DAYS:
            vol[d] += r["usd"]
            if r["stable_final"] is not None:
                bal_end[d] = r["stable_final"]
    cur = start_balance if start_balance is not None else (tvl_now / 2 if tvl_now else None)
    ratios, tvls = [], []
    for d in range(DAYS):
        if bal_end[d] is not None:
            tvl_d = 2 * (cur if cur is not None else bal_end[d])  # start-of-day TVL as denominator
            cur = bal_end[d]
        else:
            tvl_d = 2 * cur if cur is not None else None
        tvls.append(tvl_d)
        ratios.append(vol[d] / tvl_d if tvl_d else None)
    valid = [x for x in ratios if x is not None]
    return {"daily_volume_usd": [round(v, 2) for v in vol], "daily_tvl_usd": [round(t, 2) if t else None for t in tvls],
            "median_vol_tvl": statistics.median(valid) if len(valid) == DAYS else None,
            "days_with_swaps": sum(1 for v in vol if v > 0)}


def first_slot_state(rows: list[dict]) -> dict | None:
    """Fallback pre-window slot: AMM state of the earliest in-window non-bid AMM tx before any bid
    (its FinalFields.AuctionSlot is unchanged by that tx, i.e. the slot valid at that moment)."""
    for r in rows:
        if r["kind"] == "AMMBid":
            return None
        if r["amm"] is not None:
            return r["amm"]
    return None


def bid_stats(rows: list[dict], pre_state: dict | None) -> dict:
    bids, intervals = [], []
    if pre_state is None:
        pre_state = first_slot_state(rows)
    holder_time: dict[str, int] = {}
    if pre_state and pre_state.get("AuctionSlot", {}).get("Account"):
        s = pre_state["AuctionSlot"]
        intervals.append((WIN_START, int(s.get("Expiration", 0)), s["Account"]))
    for r in rows:
        if r["kind"] != "AMMBid" or not r["amm"]:
            continue
        a = r["amm"]
        slot = a.get("AuctionSlot") or {}
        lp = float(a.get("_prev_lp") or (a.get("LPTokenBalance") or {}).get("value", 0))
        fee = int(a.get("TradingFee", 0))
        price = float((slot.get("Price") or {}).get("value", 0))
        mn = min_slot_price(lp, fee)
        bids.append({"date": r["date"], "bidder": slot.get("Account") or r["account"], "price_lp": price,
                     "min_lp": mn, "ratio": price / mn if mn > 0 else None, "lp_total": lp, "fee": fee})
        intervals.append((r["date"], int(slot.get("Expiration", r["date"] + 86400)), slot.get("Account") or r["account"]))
    # holder share: each interval truncated by the next interval's start (a new bid replaces the slot)
    iv = sorted(intervals)
    for i, (a, b, who) in enumerate(iv):
        nb = min(b, iv[i + 1][0]) if i + 1 < len(iv) else b
        lo, hi = max(a, WIN_START), min(nb, WIN_END)
        if hi > lo:
            holder_time[who] = holder_time.get(who, 0) + hi - lo
    top = max(holder_time.items(), key=lambda kv: kv[1]) if holder_time else (None, 0)
    ratios = [b["ratio"] for b in bids if b["ratio"] is not None]
    return {"n_bids": len(bids), "n_bidders": len({b["bidder"] for b in bids}),
            "occupied_frac": round(union_coverage([(a, b) for a, b, _ in intervals], WIN_START, WIN_END), 4),
            "top_holder": top[0], "top_holder_time_frac": round(top[1] / (WIN_END - WIN_START), 4),
            "median_paid_over_min": statistics.median(ratios) if ratios else None, "bids": bids[:200]}


def gate(pools: list[dict], hist_amm_ok: bool | None, cex_spot_ok: bool | None) -> dict:
    a_pass = [p["id"] for p in pools if p.get("issuer_verified") and p.get("complete")
              and p.get("median_vol_tvl") is not None and p["median_vol_tvl"] >= GATE_RATIO]
    a_decidable = all(p.get("issuer_verified") and p.get("complete") for p in pools if p.get("found"))
    a = True if a_pass else (False if a_decidable else None)
    b, c = hist_amm_ok, cex_spot_ok
    if a is True and b is True and c is True:
        verdict = "GO"
    elif a is False:
        verdict = "NO-GO"
    else:
        verdict = "INCONCLUSIVE"
    return {"A": a, "A_pools": a_pass, "B": b, "C": c, "verdict": verdict}


def decode_domain(hexstr: str | None) -> str:
    try:
        return bytes.fromhex(hexstr or "").decode("ascii", "replace").lower()
    except ValueError:
        return ""


# ---------------------------------------------------------------- network (Actions only)
def rpc(method: str, params: dict, endpoint: str = ENDPOINTS[0]) -> dict:
    body = json.dumps({"method": method, "params": [{**params, "api_version": 1}]}).encode()
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(endpoint, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())["result"]
        except Exception as e:  # noqa: BLE001 - bounded retries, recorded
            last = e
            time.sleep(2 * (attempt + 1))
    return {"status": "error", "error": f"transport: {last!r}"[:200]}


def rpc_any(method: str, params: dict) -> tuple[dict, str]:
    res = {}
    for ep in ENDPOINTS:
        res = rpc(method, params, ep)
        if res.get("status") == "success":
            return res, ep
    return res, "none"


def http_get(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url), timeout=60) as r:
        return r.read().decode()


def fetch_pool(p: dict) -> dict:
    out = {"id": p["id"], "issuer": p["issuer"], "found": False, "complete": False, "issuer_verified": False}
    ai, _ = rpc_any("account_info", {"account": p["issuer"], "ledger_index": "validated"})
    dom = decode_domain((ai.get("account_data") or {}).get("Domain"))
    out.update(issuer_domain=dom, issuer_verified=p["domain"] in dom)
    asset2 = {"currency": p["currency"], "issuer": p["issuer"]}
    info, ep = rpc_any("amm_info", {"asset": {"currency": "XRP"}, "asset2": asset2, "ledger_index": "validated"})
    amm = info.get("amm")
    if not amm:
        out["amm_info_error"] = info.get("error")
        return out
    acct = amm["account"]
    tvl = 2 * float(amm["amount2"]["value"]) if isinstance(amm.get("amount2"), dict) else 0.0
    out.update(found=True, amm_account=acct, trading_fee=amm.get("trading_fee"), tvl_usd_now=round(tvl, 2),
               xrp_reserve=int(amm["amount"]) / 1e6 if isinstance(amm.get("amount"), str) else None,
               lp_tokens=(amm.get("lp_token") or {}).get("value"), auction_slot_now=amm.get("auction_slot"),
               amm_info_endpoint=ep, ledger_now=info.get("ledger_index"))
    rows, pre_state, pre_bal, marker, pages, done = [], None, None, None, 0, False
    oldest_ledger = None
    while pages < MAX_PAGES and not done:
        params = {"account": acct, "ledger_index_min": -1, "ledger_index_max": -1, "forward": False,
                  "limit": PAGE_LIMIT}
        if marker:
            params["marker"] = marker
        res, _ = rpc_any("account_tx", params)
        pages += 1
        if res.get("status") != "success":
            out["account_tx_error"] = res.get("error")
            break
        for t in res.get("transactions", []):
            tx, meta = t.get("tx") or {}, t.get("meta") or {}
            d = int(tx.get("date", 0))
            if d >= WIN_END:
                continue
            r = classify(tx, meta, acct, p["currency"], p["issuer"])
            if d < WIN_START:  # finish this page for pre-window state, then stop paging
                pre_state = pre_state or r["amm"]
                if pre_bal is None and r["stable_final"] is not None:
                    pre_bal = r["stable_final"]
                done = True
                continue
            rows.append(r)
            oldest_ledger = tx.get("ledger_index", oldest_ledger)
        marker = res.get("marker")
        if not marker:
            done = True
        time.sleep(0.25)
    out["complete"] = bool(done) and "account_tx_error" not in out
    out["pages"] = pages
    rows.sort(key=lambda r: r["date"])
    if rows and pre_bal is None:  # balance before first in-window change
        pre_bal = next((r["stable_prev"] for r in rows if r["stable_prev"] is not None), None)
    hashes = sorted(r["hash"] for r in rows if r["hash"])
    out["tx_in_window"] = len(rows)
    out["tx_hashes_sha256"] = hashlib.sha256("\n".join(hashes).encode()).hexdigest()
    out["first_tx_date"] = rows[0]["date"] if rows else None
    out["oldest_ledger_in_window"] = oldest_ledger
    kinds: dict[str, int] = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    out["kinds"] = kinds
    swaps = [r for r in rows if r["kind"] == "swap"]
    by_acc: dict[str, float] = {}
    for r in swaps:
        by_acc[r["account"]] = by_acc.get(r["account"], 0.0) + r["usd"]
    tot = sum(by_acc.values())
    out.update(n_swaps=len(swaps), n_swap_senders=len(by_acc), swap_volume_usd=round(tot, 2),
               top_sender_share=round(max(by_acc.values()) / tot, 4) if tot else None)
    out.update(daily_ratio_median(rows, tvl, pre_bal))
    out.update(bid_stats(rows, pre_state))
    out["min_slot_usd_now"] = round(tvl * (amm.get("trading_fee", 0) / 100000) / 25, 2)
    return out


def availability(pools: list[dict]) -> dict:
    av = {}
    for ep in ENDPOINTS:
        si = rpc("server_info", {}, ep)
        av[ep] = (si.get("info") or {}).get("complete_ledgers") or si.get("error")
    ref = next((p for p in pools if p.get("found") and p.get("oldest_ledger_in_window")), None)
    hist_ok = None
    if ref:
        spec = next(x for x in POOLS if x["id"] == ref["id"])
        a2 = {"currency": spec["currency"], "issuer": spec["issuer"]}
        h = rpc("amm_info", {"asset": {"currency": "XRP"}, "asset2": a2, "ledger_index": ref["oldest_ledger_in_window"]})
        hist_ok = h.get("status") == "success" and bool(h.get("amm"))
        av["hist_amm_info"] = {"pool": ref["id"], "ledger": ref["oldest_ledger_in_window"], "ok": hist_ok,
                               "error": h.get("error"), "tvl_usd_then": 2 * float(h["amm"]["amount2"]["value"])
                               if hist_ok and isinstance(h["amm"].get("amount2"), dict) else None}
        b = rpc("book_offers", {"taker_gets": {"currency": "XRP"}, "taker_pays": a2,
                                "ledger_index": ref["oldest_ledger_in_window"], "limit": 5})
        av["hist_book_offers"] = {"ok": b.get("status") == "success", "n": len(b.get("offers", [])),
                                  "error": b.get("error")}
    cex_ok = None
    try:
        syms = re.findall(r"<Prefix>data/spot/daily/bookTicker/([^<]*)</Prefix>",
                          http_get(f"{S3}?delimiter=/&prefix=data/spot/daily/bookTicker/"))
        av["spot_bookticker_symbols_n"] = len(syms)
        av["spot_bookticker_xrp_symbols"] = [s for s in syms if "XRP" in s][:20]
        keys = re.findall(r"<Key>([^<]*)</Key>", http_get(f"{S3}?prefix=data/spot/daily/bookTicker/XRPUSDT/"))
        dates = sorted(set(re.findall(r"(\d{4}-\d{2}-\d{2})", " ".join(keys))))
        av["spot_xrpusdt_files"] = len(keys)
        av["spot_xrpusdt_last_date"] = dates[-1] if dates else None
        cex_ok = any("2026-11-09" <= d < "2026-12-09" for d in dates)
    except Exception as e:  # noqa: BLE001
        av["spot_error"] = repr(e)[:200]
    try:
        k = re.findall(r"<Key>([^<]*)</Key>", http_get(f"{S3}?prefix=data/futures/um/daily/bookTicker/XRPUSDT/"))
        d = sorted(set(re.findall(r"(\d{4}-\d{2}-\d{2})", " ".join(k))))
        av["um_bookticker_xrpusdt"] = {"files": len(k), "first": d[0] if d else None, "last": d[-1] if d else None,
                                       "truncated_listing": len(k) >= 1000}
    except Exception as e:  # noqa: BLE001
        av["um_error"] = repr(e)[:200]
    return av, hist_ok, cex_ok


def main(outdir: str = "run") -> None:
    Path(outdir).mkdir(exist_ok=True)
    pools = []
    for p in POOLS:
        r = fetch_pool(p)
        pools.append(r)
        slim = {k: v for k, v in r.items() if k not in ("bids",)}
        print("H_AUCTION_JSON pool " + json.dumps(slim, separators=(",", ":")), flush=True)
        print("H_AUCTION_JSON bids " + json.dumps({"id": r["id"], "bids": r.get("bids", [])}, separators=(",", ":")),
              flush=True)
    av, hist_ok, cex_ok = availability(pools)
    g = gate(pools, hist_ok, cex_ok)
    print("H_AUCTION_JSON availability " + json.dumps(av, separators=(",", ":")), flush=True)
    print("H_AUCTION_JSON gate " + json.dumps(g, separators=(",", ":")), flush=True)
    stamp = datetime.now(timezone.utc).isoformat()
    Path(outdir, "step0.json").write_text(json.dumps({"run_at": stamp, "pools": pools, "availability": av, "gate": g},
                                                     indent=1))


if __name__ == "__main__":
    main(*(sys.argv[1:2]))
