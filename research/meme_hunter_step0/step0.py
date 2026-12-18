"""MEME_HUNTER_V1 krok 0 — jen datový audit proveditelnosti (PROTOCOL_STEP0.md, FROZEN 725b69c).

Čte jen veřejné bezplatné endpointy bez klíče (Solana public RPC, GeckoTerminal, DexScreener).
Žádné výnosy, žádné P&L, žádná peněženka, žádné placené API.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = "xrp-bot-v6-research/1.0 (PAPER research step0; https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6.)"
RPC = "https://api.mainnet-beta.solana.com"
GT = "https://api.geckoterminal.com/api/v2"
DS = "https://api.dexscreener.com"
PUMP = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
SEED = 20261218
WIN_FROM_D, WIN_TO_D = 40, 32
MAX_SLOTS = 600
TARGET_LAUNCH = 50
GT_GAP, RPC_GAP = 2.2, 0.25
MIN_LAUNCH, MIN_OHLCV_FRAC, MIN_PER_6H = 40, 0.80, 300


# ---------------------------------------------------------------- čistá logika (testovaná offline)
def is_create_tx(tx: dict) -> bool:
    meta = tx.get("meta") or {}
    if meta.get("err") is not None:
        return False
    logs = meta.get("logMessages") or []
    inside = False
    for line in logs:
        if line.startswith(f"Program {PUMP} invoke"):
            inside = True
        elif line.startswith(f"Program {PUMP} success") or line.startswith(f"Program {PUMP} failed"):
            inside = False
        elif inside and line.strip() in ("Program log: Instruction: Create", "Program log: Instruction: Create_v2",
                                          "Program log: Instruction: CreateV2"):
            return True
    return False


def new_mint(tx: dict) -> str | None:
    meta = tx.get("meta") or {}
    pre = {b.get("mint") for b in (meta.get("preTokenBalances") or [])}
    cands = []
    for b in meta.get("postTokenBalances") or []:
        m = b.get("mint")
        if m and m not in pre and m not in cands:
            cands.append(m)
    if not cands:
        return None
    for m in cands:
        if m.endswith("pump"):
            return m
    return cands[0]


def launches_in_block(block: dict) -> list[str]:
    out = []
    for tx in block.get("transactions") or []:
        if is_create_tx(tx):
            m = new_mint(tx)
            if m and m not in out:
                out.append(m)
    return out


def secant_slot(t_target: int, s0: int, t0: int, s1: int, t1: int) -> int:
    if t1 == t0:
        return s1
    return int(s1 + (t_target - t1) * (s1 - s0) / (t1 - t0))


def verdict(access_ok: bool, n_launch: int, ohlcv_frac: float | None, per_6h: float | None) -> str:
    if not access_ok:
        return "BLOCKER_ACCESS"
    if n_launch >= MIN_LAUNCH and (ohlcv_frac or 0) >= MIN_OHLCV_FRAC and (per_6h or 0) >= MIN_PER_6H:
        return "PASS"
    return "BLOCKER_HISTORY"


def covers_24h(candles: list, t_create: int) -> bool:
    return any(t_create <= int(c[0]) < t_create + 86400 for c in candles or [] if c)


# ---------------------------------------------------------------- síť
_last = {"gt": 0.0, "rpc": 0.0, "ds": 0.0}
ERRORS: list[dict] = []


def _http(url: str, data: bytes | None, kind: str, gap: float, tries: int = 3):
    for attempt in range(tries):
        wait = _last[kind] + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[kind] = time.time()
        req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "application/json",
                                                               **({"Content-Type": "application/json"} if data else {})})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            code = e.code
            if code == 429 and attempt < tries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            ERRORS.append({"url": url[:160], "http": code})
            return code, None
        except Exception as e:  # noqa: BLE001
            if attempt < tries - 1:
                time.sleep(3)
                continue
            ERRORS.append({"url": url[:160], "exc": type(e).__name__})
            return None, None
    return None, None


def rpc(method: str, params: list):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    st, js = _http(RPC, body, "rpc", RPC_GAP)
    if js is None:
        return st, None, None
    if "error" in js:
        if method == "getBlock":
            ERRORS.append({"rpc": method, "code": (js["error"] or {}).get("code")})
        return st, None, js["error"]
    return st, js.get("result"), None


def gt(path: str):
    return _http(GT + path, None, "gt", GT_GAP)


def ds(path: str):
    return _http(DS + path, None, "ds", 1.1)


# ---------------------------------------------------------------- kroky
def step_access(out: dict):
    acc = {}
    st, slot, err = rpc("getSlot", [])
    acc["rpc_getSlot"] = {"http": st, "ok": slot is not None, "err": err}
    st, js = gt("/networks/solana/new_pools?page=1")
    acc["gt_new_pools"] = {"http": st, "ok": bool(js and js.get("data"))}
    st, js2 = ds("/token-profiles/latest/v1")
    acc["ds_token_profiles"] = {"http": st, "ok": bool(js2)}
    out["access"] = acc
    out["access_ok"] = acc["rpc_getSlot"]["ok"] and acc["gt_new_pools"]["ok"]
    return slot


def find_slot(t_target: int, s_now: int, t_now: int) -> int | None:
    s0, t0 = s_now, t_now
    s1 = s_now - int((t_now - t_target) / 0.4)
    for _ in range(12):
        _, t1, _ = rpc("getBlockTime", [s1])
        k = 0
        while t1 is None and k < 20:
            s1 += 1
            k += 1
            _, t1, _ = rpc("getBlockTime", [s1])
        if t1 is None:
            return None
        if abs(t1 - t_target) <= 60:
            return s1
        s0, t0, s1 = s1, t1, secant_slot(t_target, s0, t0, s1, t1)
    return s1


def step_sample(out: dict, s_now: int, outdir: Path):
    t_now = int(time.time())
    _, t_slot_now, _ = rpc("getBlockTime", [s_now])
    t_slot_now = t_slot_now or t_now
    s_a = find_slot(t_now - WIN_FROM_D * 86400, s_now, t_slot_now)
    s_b = find_slot(t_now - WIN_TO_D * 86400, s_now, t_slot_now)
    smp = {"window_slots": [s_a, s_b]}
    out["sample"] = smp
    if not s_a or not s_b or s_b <= s_a:
        smp["error"] = "slot window not found"
        return []
    rnd = random.Random(SEED)
    slots = sorted(rnd.sample(range(s_a, s_b), MAX_SLOTS))
    launches, read, skipped, t0 = [], 0, 0, time.time()
    for s in slots:
        if len(launches) >= TARGET_LAUNCH:
            break
        _, blk, err = rpc("getBlock", [s, {"encoding": "json", "transactionDetails": "full", "rewards": False,
                                           "maxSupportedTransactionVersion": 1}])
        if blk is None:
            skipped += 1
            continue
        read += 1
        bt = blk.get("blockTime")
        for m in launches_in_block(blk):
            launches.append({"slot": s, "block_time": bt, "mint": m})
    dur = time.time() - t0
    smp.update({"slots_tried": read + skipped, "blocks_read": read, "blocks_skipped": skipped, "sec_total": round(dur, 1),
                "n_launch": len(launches)})
    if read:
        lpb = len(launches) / read
        spb = dur / max(read + skipped, 1)
        smp["launch_per_block"] = round(lpb, 4)
        smp["sec_per_block"] = round(spb, 3)
        smp["launch_per_6h"] = round(lpb * 6 * 3600 / spb, 1) if spb > 0 else None
    # GT + DS pokrytí
    for L in launches:
        st, js = gt(f"/networks/solana/tokens/{L['mint']}/pools?page=1")
        pools = (js or {}).get("data") or []
        L["gt_http"] = st
        L["gt_pools"] = len(pools)
        L["gt_dex"] = ((pools[0].get("relationships") or {}).get("dex") or {}).get("data", {}).get("id") if pools else None
        L["gt_ohlcv24"] = False
        L["gt_candles"] = 0
        if pools and L["block_time"]:
            pid = pools[0]["attributes"]["address"]
            st2, js2 = gt(f"/networks/solana/pools/{pid}/ohlcv/minute?aggregate=15&limit=100"
                          f"&before_timestamp={L['block_time'] + 86400}")
            cand = (((js2 or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
            L["gt_ohlcv_http"] = st2
            L["gt_candles"] = len(cand)
            L["gt_ohlcv24"] = covers_24h(cand, L["block_time"])
    for i in range(0, len(launches), 30):
        chunk = launches[i:i + 30]
        st, js = ds("/tokens/v1/solana/" + ",".join(x["mint"] for x in chunk))
        found = set()
        for p in js or []:
            found.add(((p or {}).get("baseToken") or {}).get("address"))
        for x in chunk:
            x["ds_found"] = x["mint"] in found
            x["ds_http"] = st
    n = len(launches)
    if n:
        smp["gt_pool_frac"] = round(sum(1 for x in launches if x.get("gt_pools")) / n, 3)
        smp["gt_ohlcv24_frac"] = round(sum(1 for x in launches if x.get("gt_ohlcv24")) / n, 3)
        smp["ds_frac"] = round(sum(1 for x in launches if x.get("ds_found")) / n, 3)
        dexes: dict = {}
        for x in launches:
            dexes[x.get("gt_dex") or "none"] = dexes.get(x.get("gt_dex") or "none", 0) + 1
        smp["gt_dex_counts"] = dexes
    with open(outdir / "launches.csv", "w", newline="") as f:
        cols = ["slot", "block_time", "mint", "gt_http", "gt_pools", "gt_dex", "gt_candles", "gt_ohlcv24", "ds_found"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(launches)
    return launches


def step_enum(out: dict, launches: list):
    en = {}
    oldest, n_pools = None, 0
    for p in range(1, 11):
        st, js = gt(f"/networks/solana/new_pools?page={p}")
        data = (js or {}).get("data") or []
        if not data:
            en["gt_new_pools_last_page"] = p - 1
            en["gt_new_pools_stop_http"] = st
            break
        n_pools += len(data)
        for d in data:
            c = (d.get("attributes") or {}).get("pool_created_at")
            if c and (oldest is None or c < oldest):
                oldest = c
    en["gt_new_pools_n"] = n_pools
    en["gt_new_pools_oldest"] = oldest
    before, spans, times = None, [], []
    for _ in range(10):
        opts = {"limit": 1000}
        if before:
            opts["before"] = before
        _, res, err = rpc("getSignaturesForAddress", [PUMP, opts])
        if not res:
            en["sig_err"] = err
            break
        bts = [r.get("blockTime") for r in res if r.get("blockTime")]
        if bts:
            spans.append(max(bts) - min(bts))
            times.extend([max(bts), min(bts)])
        before = res[-1]["signature"]
    if spans:
        sec = sum(spans) / len(spans)
        en["sig_pages"] = len(spans)
        en["sig_sec_per_page"] = round(sec, 2)
        en["sig_pages_per_30d"] = round(30 * 86400 / sec) if sec > 0 else None
        en["sig_oldest_reached_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(min(times)))
    out["enumeration"] = en


def diag(outdir: Path) -> int:
    """DODATEK 1: jen diagnostika chyby getBlock (kódy JSON-RPC); rozhodovací pravidlo beze změny."""
    res = {"protocol": "PROTOCOL_STEP0.md DODATEK 1 (diagnostika)", "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    _, s_now, err = rpc("getSlot", [])
    res["slot_now"] = s_now
    old = [467093343 + k * 1000003 for k in range(3)]
    probes = [("recent_minus_100", (s_now or 0) - 100), ("minus_1d", (s_now or 0) - 216000),
              ("minus_7d", (s_now or 0) - 1512000)] + [(f"window_{i}", s) for i, s in enumerate(old)]
    out = []
    for name, s in probes:
        for td in ("full", "signatures"):
            t0 = time.time()
            st, blk, err = rpc("getBlock", [s, {"encoding": "json", "transactionDetails": td, "rewards": False,
                                                "maxSupportedTransactionVersion": 1}])
            row = {"probe": name, "slot": s, "details": td, "http": st, "ok": blk is not None, "err": err,
                   "sec": round(time.time() - t0, 2)}
            if blk is not None:
                row["block_time"] = blk.get("blockTime")
                row["n_tx"] = len(blk.get("transactions") or blk.get("signatures") or [])
                if td == "full":
                    row["n_launch"] = len(launches_in_block(blk))
            out.append(row)
    res["probes"] = out
    res["errors_head"] = ERRORS[:20]
    (outdir / "diag.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, ensure_ascii=False)[:3000])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "diag"])
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args(argv)
    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    out = {"protocol": "research/meme_hunter_step0/PROTOCOL_STEP0.md @ 725b69c", "run_utc":
           time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seed": SEED}
    if a.cmd == "diag":
        return diag(outdir)
    launches = []
    try:
        s_now = step_access(out)
        if s_now:
            launches = step_sample(out, s_now, outdir)
        step_enum(out, launches)
    except Exception as e:  # noqa: BLE001
        out["fatal"] = f"{type(e).__name__}: {e}"[:300]
    smp = out.get("sample") or {}
    out["verdict"] = verdict(bool(out.get("access_ok")), smp.get("n_launch", 0), smp.get("gt_ohlcv24_frac"),
                             smp.get("launch_per_6h"))
    out["errors_n"] = len(ERRORS)
    out["errors_head"] = ERRORS[:40]
    (outdir / "step0.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps({k: out.get(k) for k in ("verdict", "access_ok", "errors_n")}, ensure_ascii=False))
    print(json.dumps(smp, ensure_ascii=False)[:2000])
    print(json.dumps(out.get("enumeration"), ensure_ascii=False)[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
