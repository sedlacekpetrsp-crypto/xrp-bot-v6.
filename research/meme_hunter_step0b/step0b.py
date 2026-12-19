"""MEME_HUNTER_V1 krok 0b — rekonstrukce ceny a rezerv z transakcí (PROTOCOL_STEP0B.md, FROZEN e008797).

Jen veřejné Solana RPC bez klíče. Žádné výnosy, žádné P&L, žádná peněženka, žádné placené API.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import statistics
import struct
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = "xrp-bot-v6-research/1.0 (PAPER research step0b; https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6.)"
RPC = "https://api.mainnet-beta.solana.com"
PUMP = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
WSOL = "So11111111111111111111111111111111111111112"
RPC_GAP = 0.25
MAX_PAGES = 40
WIN = 86400
BUCKET = 900
MAX_TX_PER_BUCKET = 20  # DODATEK 1
N_SAMPLE = 50
LAUNCH_PER_6H_STEP0 = 1252.1
MIN_COMPLETE, MIN_RESERVE, MIN_PER_6H, MIN_PRICED = 0.80, 0.80, 300, 0.95

TRADE_DISC = hashlib.sha256(b"event:TradeEvent").digest()[:8]
EMIT_CPI = hashlib.sha256(b"anchor:event").digest()[:8]
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


# ---------------------------------------------------------------- čistá logika (testovaná offline)
def b58decode(s: str) -> bytes:
    n = 0
    for ch in s:
        n = n * 58 + B58.index(ch)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + raw


def b58encode(b: bytes) -> str:
    n = int.from_bytes(b, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = B58[r] + out
    pad = len(b) - len(b.lstrip(b"\x00"))
    return "1" * pad + out


def parse_trade_event(payload: bytes) -> dict | None:
    """payload začíná diskriminátorem TradeEvent."""
    if len(payload) < 8 + 32 + 8 + 8 + 1 + 32 + 8 + 8 + 8 or payload[:8] != TRADE_DISC:
        return None
    p = payload[8:]
    mint = b58encode(p[0:32])
    sol_amount, token_amount = struct.unpack_from("<QQ", p, 32)
    is_buy = p[48]
    ts, vsol, vtok = struct.unpack_from("<qQQ", p, 49 + 32)
    return {"mint": mint, "sol_amount": sol_amount, "token_amount": token_amount, "is_buy": bool(is_buy),
            "timestamp": ts, "vsol": vsol, "vtok": vtok}


def trade_events(tx: dict) -> list[dict]:
    meta = tx.get("meta") or {}
    evs = []
    for line in meta.get("logMessages") or []:
        if line.startswith("Program data: "):
            try:
                ev = parse_trade_event(base64.b64decode(line[len("Program data: "):]))
            except Exception:  # noqa: BLE001
                ev = None
            if ev:
                evs.append(ev)
    for grp in meta.get("innerInstructions") or []:
        for ix in grp.get("instructions") or []:
            d = ix.get("data")
            if not d:
                continue
            try:
                raw = b58decode(d)
            except ValueError:
                continue
            if raw[:8] == EMIT_CPI:
                ev = parse_trade_event(raw[8:])
                if ev:
                    evs.append(ev)
    return evs


def event_price(tx: dict, mint: str) -> tuple[float, int, int] | None:
    evs = [e for e in trade_events(tx) if e["mint"] == mint and e["vtok"] > 0]
    if not evs:
        return None
    e = evs[-1]
    return (e["vsol"] / 1e9) / (e["vtok"] / 1e6), e["vsol"], e["vtok"]


def _owner_amount(balances: list, owner: str, mint: str) -> float:
    s = 0.0
    for b in balances or []:
        if b.get("owner") == owner and b.get("mint") == mint:
            s += float((b.get("uiTokenAmount") or {}).get("uiAmount") or 0.0)
    return s


def fallback_price(tx: dict, mint: str) -> float | None:
    meta = tx.get("meta") or {}
    msg = (tx.get("transaction") or {}).get("message") or {}
    keys = msg.get("accountKeys") or []
    if not keys or not meta.get("preBalances") or not meta.get("postBalances"):
        return None
    payer = keys[0] if isinstance(keys[0], str) else keys[0].get("pubkey")
    d_sol = (meta["postBalances"][0] - meta["preBalances"][0] + (meta.get("fee") or 0)) / 1e9
    d_sol += _owner_amount(meta.get("postTokenBalances"), payer, WSOL) - _owner_amount(meta.get("preTokenBalances"), payer, WSOL)
    d_tok = _owner_amount(meta.get("postTokenBalances"), payer, mint) - _owner_amount(meta.get("preTokenBalances"), payer, mint)
    if d_sol == 0 or d_tok == 0 or (d_sol > 0) == (d_tok > 0):
        return None
    return abs(d_sol) / abs(d_tok)


def select_sigs(sigs: list[dict], t_create: int) -> list[str]:
    """sigs v pořadí RPC (nejnovější první), jen err=None. Poslední podpis každého 15min koše W + nejstarší v W."""
    in_w = [s for s in sigs if s.get("blockTime") is not None and t_create <= s["blockTime"] < t_create + WIN]
    chosen: dict[int, dict] = {}
    for s in in_w:  # nejnovější první ⇒ první výskyt v koši s nejvyšším blockTime
        b = (s["blockTime"] - t_create) // BUCKET
        cur = chosen.get(b)
        if cur is None or s["blockTime"] > cur["blockTime"]:
            chosen[b] = s
    out = [chosen[b]["signature"] for b in sorted(chosen)]
    if in_w:
        oldest = in_w[-1]["signature"]
        if oldest not in out:
            out.insert(0, oldest)
    return out


def n_buckets(sigs: list[dict], t_create: int) -> int:
    return len({(s["blockTime"] - t_create) // BUCKET for s in sigs
                if s.get("blockTime") is not None and t_create <= s["blockTime"] < t_create + WIN})


def is_complete(covered: bool, n_bucket: int, n_priced_buckets: int) -> bool:
    return covered and (n_bucket == 0 or n_priced_buckets / n_bucket >= MIN_PRICED)


def verdict(access_ok: bool, complete_frac: float, reserve_frac: float | None, per_6h: float | None) -> str:
    if not access_ok:
        return "BLOCKER_ACCESS"
    if complete_frac >= MIN_COMPLETE and (reserve_frac or 0) >= MIN_RESERVE and (per_6h or 0) >= MIN_PER_6H:
        return "PASS_0B"
    return "BLOCKER_HISTORY_0B"


# ---------------------------------------------------------------- síť
_last = {"rpc": 0.0}
ERRORS: list[dict] = []
CALLS = {"n": 0}


def rpc(method: str, params: list, tries: int = 3):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    for attempt in range(tries):
        wait = _last["rpc"] + RPC_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last["rpc"] = time.time()
        CALLS["n"] += 1
        req = urllib.request.Request(RPC, data=body, headers={"User-Agent": UA, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                js = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < tries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            ERRORS.append({"rpc": method, "http": e.code})
            return None, {"http": e.code}
        except Exception as e:  # noqa: BLE001
            if attempt < tries - 1:
                time.sleep(3)
                continue
            ERRORS.append({"rpc": method, "exc": type(e).__name__})
            return None, {"exc": type(e).__name__}
        if "error" in js:
            ERRORS.append({"rpc": method, "code": (js["error"] or {}).get("code")})
            return None, js["error"]
        return js.get("result"), None
    return None, {"exc": "retries"}


def classify_bucket(lst: list[dict], mint: str, fetch=None) -> str:
    """DODATEK 1: podpisy koše od nejnovějšího, první oceněná tx; ≤ MAX_TX_PER_BUCKET getTransaction."""
    fetch = fetch or (lambda sig: rpc("getTransaction", [sig, {"encoding": "json", "maxSupportedTransactionVersion": 1,
                                                              "commitment": "finalized"}])[0])
    for i, sg in enumerate(lst):
        if i >= MAX_TX_PER_BUCKET:
            return "UNRESOLVED"
        tx = fetch(sg["signature"])
        if tx is None:
            return "UNRESOLVED"
        if event_price(tx, mint):
            return "PRICED_EVENT"
        if fallback_price(tx, mint):
            return "PRICED_FALLBACK"
    return "NO_TRADE"


def process_token(mint: str, t_create: int) -> dict:
    t0, c0 = time.time(), CALLS["n"]
    row = {"mint": mint, "t_create": t_create, "covered": False, "pages": 0, "hit_cap": False, "rpc_err": False,
           "n_sig_W": 0, "n_bucket": 0, "n_priced": 0, "n_event": 0, "n_fallback": 0}
    sigs: list[dict] = []
    before = None
    for _ in range(MAX_PAGES):
        opts = {"limit": 1000, "commitment": "finalized"}
        if before:
            opts["before"] = before
        res, err = rpc("getSignaturesForAddress", [mint, opts])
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
    ok = [s for s in sigs if s.get("err") is None]
    row["n_sig_W"] = sum(1 for s in ok if s.get("blockTime") is not None and t_create <= s["blockTime"] < t_create + WIN)
    priced_buckets: set[int] = set()
    by_bucket: dict[int, list[dict]] = {}
    for sg in ok:  # nejnovější první
        bt = sg.get("blockTime")
        if bt is not None and t_create <= bt < t_create + WIN:
            by_bucket.setdefault((bt - t_create) // BUCKET, []).append(sg)
    row["n_no_trade"] = row["n_unresolved"] = 0
    for b, lst in sorted(by_bucket.items()):
        status = classify_bucket(lst, mint)
        if status == "PRICED_EVENT":
            row["n_event"] += 1
            priced_buckets.add(b)
        elif status == "PRICED_FALLBACK":
            row["n_fallback"] += 1
            priced_buckets.add(b)
        elif status == "NO_TRADE":
            row["n_no_trade"] += 1
        else:
            row["n_unresolved"] += 1
    row["n_bucket"] = len(priced_buckets) + row["n_unresolved"]
    row["n_priced"] = len(priced_buckets)
    row["complete"] = is_complete(row["covered"], row["n_bucket"], row["n_priced"])
    row["calls"] = CALLS["n"] - c0
    row["sec"] = round(time.time() - t0, 1)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--launches", default="research/meme_hunter_step0/run/launches.csv")
    ap.add_argument("--outdir", default="research/meme_hunter_step0b/run")
    a = ap.parse_args()
    out_dir = Path(a.outdir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(a.launches, newline="") as f:
        launches = list(csv.DictReader(f))[:N_SAMPLE]
    launches_sha = hashlib.sha256(Path(a.launches).read_bytes()).hexdigest()
    rows = []
    for i, L in enumerate(launches):
        r = process_token(L["mint"], int(L["block_time"]))
        rows.append(r)
        print(i, json.dumps(r), flush=True)
    n = len(launches)
    rpc_err_n = sum(r["rpc_err"] for r in rows)
    access_ok = rpc_err_n < 0.5 * max(n, 1)
    comp = [r for r in rows if r["complete"]]
    complete_frac = len(comp) / N_SAMPLE
    sp = sum(r["n_priced"] for r in comp)
    reserve_frac = (sum(r["n_event"] for r in comp) / sp) if sp else None
    mean_sec = statistics.mean(r["sec"] for r in rows) if rows else None
    per_6h = 21600 / (mean_sec + 21600 / LAUNCH_PER_6H_STEP0) if mean_sec is not None else None
    res = {
        "protocol": "research/meme_hunter_step0b/PROTOCOL_STEP0B.md @ e008797 + DODATEK 1 ab8057f",
        "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "launches_csv_sha256": launches_sha,
        "n": n, "rpc_err_tokens": rpc_err_n, "access_ok": access_ok,
        "complete_n": len(comp), "complete_frac": round(complete_frac, 4),
        "reserve_frac": None if reserve_frac is None else round(reserve_frac, 4),
        "mean_sec_per_token": None if mean_sec is None else round(mean_sec, 2),
        "mean_calls_per_token": round(statistics.mean(r["calls"] for r in rows), 1) if rows else None,
        "tokens_per_6h": None if per_6h is None else round(per_6h, 1),
        "caveats": {
            "complete_with_fallback": sum(1 for r in comp if r["n_fallback"] > 0),
            "median_n_sig_W": statistics.median(r["n_sig_W"] for r in rows) if rows else None,
            "hit_page_cap": sum(r["hit_cap"] for r in rows),
            "covered_n": sum(r["covered"] for r in rows),
            "zero_bucket_tokens": sum(1 for r in rows if r["n_bucket"] == 0),
            "no_trade_buckets": sum(r["n_no_trade"] for r in rows),
            "unresolved_buckets": sum(r["n_unresolved"] for r in rows),
        },
        "verdict": verdict(access_ok, complete_frac, reserve_frac, per_6h),
        "errors_n": len(ERRORS), "errors_head": ERRORS[:20],
    }
    (out_dir / "step0b.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    with open(out_dir / "tokens.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["mint"])
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
