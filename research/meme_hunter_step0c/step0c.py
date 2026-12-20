"""MEME_HUNTER_V1 krok 0c — rezervy AMM po přechodu z bonding curve (PROTOCOL_STEP0C.md, FROZEN b0ef685).

Jen veřejné Solana RPC bez klíče. Žádné výnosy, žádné P&L, žádná peněženka, žádné placené API.
Znovu používá otestovanou logiku kroku 0 (výběr launchů z bloku) a 0b (TradeEvent, záložní cena, RPC).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import random
import statistics
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, _ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s0 = _load("step0", "research/meme_hunter_step0/step0.py")
s0b = _load("step0b", "research/meme_hunter_step0b/step0b.py")

PUMPSWAP = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
WSOL = s0b.WSOL
SEED = 20261219
WIN_FROM_D, WIN_TO_D = 40, 32
MAX_SLOTS = 1200
TARGET_A = 100
MIN_LAUNCH_A = 80
MIN_COMPLETE, MIN_RESERVE, MIN_POST, MIN_POST_DEN, MIN_PER_6H = 0.80, 0.80, 0.80, 20, 300
SANITY_MAX, SANITY_MIN_N = 0.10, 10
WIN, BUCKET, MAX_PAGES, MAX_TX_PER_BUCKET = s0b.WIN, s0b.BUCKET, s0b.MAX_PAGES, s0b.MAX_TX_PER_BUCKET


# ---------------------------------------------------------------- čistá logika (testovaná offline)
def _keys(tx: dict) -> list[str]:
    msg = (tx.get("transaction") or {}).get("message") or {}
    ks = [k if isinstance(k, str) else (k or {}).get("pubkey") for k in msg.get("accountKeys") or []]
    la = (tx.get("meta") or {}).get("loadedAddresses") or {}
    return ks + list(la.get("writable") or []) + list(la.get("readonly") or [])


def _raw(b: dict) -> int:
    try:
        return int((b.get("uiTokenAmount") or {}).get("amount") or 0)
    except (TypeError, ValueError):
        return 0


def amm_reserves(tx: dict, mint: str) -> dict | None:
    """§3.4 (a2): vlastník O ≠ plátce s účty mint i WSOL (oba > 0) po tx a změnou některého z nich; max zůstatek tokenu."""
    meta = tx.get("meta") or {}
    keys = _keys(tx)
    payer = keys[0] if keys else None
    pre = {b.get("accountIndex"): _raw(b) for b in meta.get("preTokenBalances") or []}
    by_owner: dict[str, dict] = {}
    for b in meta.get("postTokenBalances") or []:
        o, m = b.get("owner"), b.get("mint")
        if not o or o == payer or m not in (mint, WSOL):
            continue
        amt = _raw(b)
        d = by_owner.setdefault(o, {"tok": 0, "wsol": 0, "dec": None, "changed": False})
        if m == mint:
            d["tok"] += amt
            d["dec"] = (b.get("uiTokenAmount") or {}).get("decimals")
        else:
            d["wsol"] += amt
        if pre.get(b.get("accountIndex"), 0) != amt:
            d["changed"] = True
    cands = [(o, d) for o, d in by_owner.items() if d["tok"] > 0 and d["wsol"] > 0 and d["changed"] and d["dec"] is not None]
    if not cands:
        return None
    o, d = max(cands, key=lambda x: x[1]["tok"])
    price = (d["wsol"] / 1e9) / (d["tok"] / 10 ** int(d["dec"]))
    return {"owner": o, "wsol": d["wsol"], "tok": d["tok"], "price": price, "pumpswap": PUMPSWAP in keys}


def price_tx(tx: dict, mint: str) -> tuple[str, dict | None]:
    """Pořadí §3.4: (a) EVENT, (a2) AMM, (b) FALLBACK; jinak NONE. Druhá složka: detail pro AMM (+ sanity)."""
    if s0b.event_price(tx, mint):
        return "EVENT", None
    amm = amm_reserves(tx, mint)
    if amm:
        fb = s0b.fallback_price(tx, mint)
        amm["sanity"] = abs(math.log(amm["price"] / fb)) if fb and amm["price"] > 0 else None
        return "AMM", amm
    if s0b.fallback_price(tx, mint):
        return "FALLBACK", None
    return "NONE", None


def classify_bucket(lst: list[dict], mint: str, fetch) -> tuple[str, dict | None]:
    for i, sg in enumerate(lst):
        if i >= MAX_TX_PER_BUCKET:
            return "UNRESOLVED", None
        tx = fetch(sg["signature"])
        if tx is None:
            return "UNRESOLVED", None
        kind, det = price_tx(tx, mint)
        if kind != "NONE":
            return kind, det
    return "NO_TRADE", None


def summarize(rows_a: list[dict], rows_b: list[dict], n_launch_a: int, launch_per_6h_a: float | None,
              access_ok: bool, sanity: list[float]) -> dict:
    comp = [r for r in rows_a if r["complete"]]
    complete_frac = len(comp) / n_launch_a if n_launch_a else 0.0
    sp = sum(r["n_priced"] for r in comp)
    reserve_frac = (sum(r["n_event"] + r["n_amm"] for r in comp) / sp) if sp else None
    allr = rows_a + rows_b
    post_den = sum(r["n_amm"] + r["n_fallback"] for r in allr)
    post_frac = (sum(r["n_amm"] for r in allr) / post_den) if post_den else None
    mean_sec = statistics.mean(r["sec"] for r in rows_a) if rows_a else None
    per_6h = (21600 / (mean_sec + 21600 / launch_per_6h_a)) if (mean_sec is not None and launch_per_6h_a) else None
    sanity_med = statistics.median(sanity) if sanity else None
    out = {"n_launch_A": n_launch_a, "complete_n_A": len(comp), "complete_frac_A": round(complete_frac, 4),
           "reserve_frac_A": None if reserve_frac is None else round(reserve_frac, 4),
           "post_den": post_den, "post_frac": None if post_frac is None else round(post_frac, 4),
           "mean_sec_per_token_A": None if mean_sec is None else round(mean_sec, 2),
           "tokens_per_6h_A": None if per_6h is None else round(per_6h, 1),
           "sanity_n": len(sanity), "sanity_med": None if sanity_med is None else round(sanity_med, 4)}
    out["verdict"] = verdict(access_ok, out)
    return out


def verdict(access_ok: bool, m: dict) -> str:
    if not access_ok:
        return "BLOCKER_ACCESS"
    base = (m["n_launch_A"] >= MIN_LAUNCH_A and m["complete_frac_A"] >= MIN_COMPLETE
            and (m["reserve_frac_A"] or 0) >= MIN_RESERVE and (m["tokens_per_6h_A"] or 0) >= MIN_PER_6H
            and (m["sanity_n"] < SANITY_MIN_N or (m["sanity_med"] or 0) <= SANITY_MAX))
    if base and m["post_den"] < MIN_POST_DEN:
        return "INCONCLUSIVE_0C"
    if base and (m["post_frac"] or 0) >= MIN_POST:
        return "PASS_0C"
    return "BLOCKER_HISTORY_0C"


# ---------------------------------------------------------------- síť
def rpc(method, params):
    return s0b.rpc(method, params)


def fetch_tx(sig: str):
    return rpc("getTransaction", [sig, {"encoding": "json", "maxSupportedTransactionVersion": 1, "commitment": "finalized"}])[0]


def find_slot(t_target: int, s_now: int, t_now: int) -> int | None:
    s0_, t0_ = s_now, t_now
    s1 = s_now - int((t_now - t_target) / 0.4)
    for _ in range(12):
        t1, k = rpc("getBlockTime", [s1])[0], 0
        while t1 is None and k < 20:
            s1 += 1
            k += 1
            t1 = rpc("getBlockTime", [s1])[0]
        if t1 is None:
            return None
        if abs(t1 - t_target) <= 60:
            return s1
        s0_, t0_, s1 = s1, t1, s0.secant_slot(t_target, s0_, t0_, s1, t1)
    return s1


def sample_a(exclude: set[str]) -> tuple[list[dict], dict]:
    info: dict = {}
    s_now = rpc("getSlot", [])[0]
    if s_now is None:
        info["error"] = "getSlot failed"
        return [], info
    t_now = int(time.time())
    t_slot = rpc("getBlockTime", [s_now])[0] or t_now
    s_a = find_slot(t_now - WIN_FROM_D * 86400, s_now, t_slot)
    s_b = find_slot(t_now - WIN_TO_D * 86400, s_now, t_slot)
    info["window_slots"] = [s_a, s_b]
    if not s_a or not s_b or s_b <= s_a:
        info["error"] = "slot window not found"
        return [], info
    slots = sorted(random.Random(SEED).sample(range(s_a, s_b), MAX_SLOTS))
    out, read, skipped, excluded, t0 = [], 0, 0, 0, time.time()
    for sl in slots:
        if len(out) >= TARGET_A:
            break
        blk = rpc("getBlock", [sl, {"encoding": "json", "transactionDetails": "full", "rewards": False,
                                    "maxSupportedTransactionVersion": 1}])[0]
        if blk is None:
            skipped += 1
            continue
        read += 1
        for m in s0.launches_in_block(blk):
            if len(out) >= TARGET_A:
                break
            if m in exclude:
                excluded += 1
                continue
            if m not in {x["mint"] for x in out}:
                out.append({"slot": sl, "block_time": blk.get("blockTime"), "mint": m})
    dur = time.time() - t0
    info.update({"blocks_read": read, "blocks_skipped": skipped, "excluded_0b": excluded, "sec_total": round(dur, 1),
                 "n_launch": len(out)})
    if read and dur > 0:
        lpb, spb = len(out) / read, dur / max(read + skipped, 1)
        info["launch_per_6h"] = round(lpb * 21600 / spb, 1) if lpb > 0 else None
    return out, info


def process_token(mint: str, t_create: int, sanity: list[float]) -> dict:
    t0, c0 = time.time(), s0b.CALLS["n"]
    row = {"mint": mint, "t_create": t_create, "covered": False, "pages": 0, "hit_cap": False, "rpc_err": False, "n_sig_W": 0,
           "n_bucket": 0, "n_priced": 0, "n_event": 0, "n_amm": 0, "n_amm_pumpswap": 0, "n_fallback": 0, "n_no_trade": 0,
           "n_unresolved": 0}
    sigs, before = [], None
    for _ in range(MAX_PAGES):
        opts = {"limit": 1000, "commitment": "finalized"}
        if before:
            opts["before"] = before
        res = rpc("getSignaturesForAddress", [mint, opts])[0]
        if res is None:
            row["rpc_err"] = True
            break
        row["pages"] += 1
        sigs.extend(res)
        if len(res) < 1000:
            row["covered"] = True
            break
        before = res[-1]["signature"]
        bt = res[-1].get("blockTime")
        if bt is not None and bt <= t_create:
            row["covered"] = True
            break
    else:
        row["hit_cap"] = True
    by_bucket: dict[int, list[dict]] = {}
    for sg in sigs:
        bt = sg.get("blockTime")
        if sg.get("err") is None and bt is not None and t_create <= bt < t_create + WIN:
            row["n_sig_W"] += 1
            by_bucket.setdefault((bt - t_create) // BUCKET, []).append(sg)
    for _b, lst in sorted(by_bucket.items()):
        kind, det = classify_bucket(lst, mint, fetch_tx)
        if kind == "EVENT":
            row["n_event"] += 1
        elif kind == "AMM":
            row["n_amm"] += 1
            row["n_amm_pumpswap"] += int(bool(det and det.get("pumpswap")))
            if det and det.get("sanity") is not None:
                sanity.append(det["sanity"])
        elif kind == "FALLBACK":
            row["n_fallback"] += 1
        elif kind == "NO_TRADE":
            row["n_no_trade"] += 1
        else:
            row["n_unresolved"] += 1
    row["n_priced"] = row["n_event"] + row["n_amm"] + row["n_fallback"]
    row["n_bucket"] = row["n_priced"] + row["n_unresolved"]
    row["complete"] = s0b.is_complete(row["covered"], row["n_bucket"], row["n_priced"])
    row["calls"] = s0b.CALLS["n"] - c0
    row["sec"] = round(time.time() - t0, 1)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="research/meme_hunter_step0c/run")
    ap.add_argument("--launches0b", default="research/meme_hunter_step0/run/launches.csv")
    ap.add_argument("--tokens0b", default="research/meme_hunter_step0b/run/tokens.csv")
    a = ap.parse_args()
    out_dir = Path(a.outdir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(a.launches0b, newline="") as f:
        excl = {r["mint"] for r in csv.DictReader(f)}
    with open(a.tokens0b, newline="") as f:
        layer_b = [(r["mint"], int(r["t_create"])) for r in csv.DictReader(f) if int(r["n_fallback"]) > 0]
    launches, info = sample_a(excl)
    with open(out_dir / "launches_A.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["slot", "block_time", "mint"])
        w.writeheader()
        w.writerows(launches)
    sanity: list[float] = []
    rows_a, rows_b = [], []
    for i, L in enumerate(launches):
        if L["block_time"] is None:
            continue
        r = process_token(L["mint"], int(L["block_time"]), sanity)
        r["layer"] = "A"
        rows_a.append(r)
        print("A", i, json.dumps(r), flush=True)
    for mint, tc in layer_b:
        r = process_token(mint, tc, sanity)
        r["layer"] = "B"
        rows_b.append(r)
        print("B", json.dumps(r), flush=True)
    n_a = len(launches)
    rpc_err_a = sum(r["rpc_err"] for r in rows_a)
    access_ok = n_a > 0 and "error" not in info and rpc_err_a < 0.5 * n_a
    m = summarize(rows_a, rows_b, n_a, info.get("launch_per_6h"), access_ok, sanity)
    res = {
        "protocol": "research/meme_hunter_step0c/PROTOCOL_STEP0C.md @ b0ef685",
        "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seed": SEED,
        "launches0b_sha256": hashlib.sha256(Path(a.launches0b).read_bytes()).hexdigest(),
        "tokens0b_sha256": hashlib.sha256(Path(a.tokens0b).read_bytes()).hexdigest(),
        "sample_A": info, "layer_B": [x[0] for x in layer_b], "access_ok": access_ok, "rpc_err_tokens_A": rpc_err_a,
        **m,
        "caveats": {
            "A_tokens_with_post_buckets": sum(1 for r in rows_a if r["n_amm"] + r["n_fallback"] > 0),
            "amm_buckets_pumpswap": sum(r["n_amm_pumpswap"] for r in rows_a + rows_b),
            "amm_buckets_total": sum(r["n_amm"] for r in rows_a + rows_b),
            "B": {r["mint"]: {k: r[k] for k in ("n_event", "n_amm", "n_amm_pumpswap", "n_fallback", "n_unresolved", "complete")}
                  for r in rows_b},
            "median_n_sig_W_A": statistics.median(r["n_sig_W"] for r in rows_a) if rows_a else None,
            "hit_page_cap": sum(r["hit_cap"] for r in rows_a + rows_b),
            "zero_bucket_tokens_A": sum(1 for r in rows_a if r["n_bucket"] == 0),
            "unresolved_buckets": sum(r["n_unresolved"] for r in rows_a + rows_b),
        },
        "errors_n": len(s0b.ERRORS), "errors_head": s0b.ERRORS[:20],
    }
    (out_dir / "step0c.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    rows = rows_a + rows_b
    with open(out_dir / "tokens.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["mint"])
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
