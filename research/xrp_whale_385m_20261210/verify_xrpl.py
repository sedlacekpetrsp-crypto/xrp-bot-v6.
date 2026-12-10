"""Issue #109 — jednorázové read-only ověření převodu 385 M XRP na XRPL (PAPER, veřejný JSON-RPC).

Bez tajemství, bez transakcí, bez Render. Výstup = kompaktní JSON řádky do stdout (log Actions) + run/verify.json.
Protokol: research/xrp_whale_385m_20261210/PROTOCOL.md
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

TX_HASH = "F62106341A94991A16880840BC6579E037810E76F0F7E153C7D8A1A77D867139"
ENDPOINTS = ("https://s2.ripple.com:51234/", "https://xrplcluster.com/")
RIPPLE_EPOCH = 946684800
DROPS = 1_000_000


def rpc(method: str, params: dict, endpoint: str) -> dict:
    body = json.dumps({"method": method, "params": [params]}).encode()
    req = urllib.request.Request(endpoint, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["result"]


def rpc_any(method: str, params: dict) -> tuple[dict, str]:
    last = None
    for ep in ENDPOINTS:
        try:
            res = rpc(method, params, ep)
            if res.get("status") == "success" or "error" in res:
                return res, ep
        except Exception as e:  # noqa: BLE001 — zkusit další veřejný uzel
            last = e
    raise RuntimeError(f"{method}: všechny uzly selhaly: {last}")


def xrp_amount(a) -> float | None:
    """Částka v XRP, pokud je nativní (string v drops); IOU (dict) -> None."""
    if isinstance(a, str):
        return int(a) / DROPS
    return None


def iso(ripple_ts: int | None) -> str | None:
    if ripple_ts is None:
        return None
    import datetime as dt
    return dt.datetime.fromtimestamp(ripple_ts + RIPPLE_EPOCH, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def summarize_tx(res: dict) -> dict:
    tx = res.get("tx_json", res)
    meta = res.get("meta") or {}
    delivered = meta.get("delivered_amount", tx.get("Amount", tx.get("DeliverMax")))
    return {
        "hash": res.get("hash") or tx.get("hash"),
        "validated": res.get("validated"),
        "ledger_index": res.get("ledger_index") or tx.get("ledger_index"),
        "close_time": res.get("close_time_iso") or iso(tx.get("date") or res.get("date")),
        "type": tx.get("TransactionType"),
        "result": meta.get("TransactionResult"),
        "account": tx.get("Account"),
        "destination": tx.get("Destination"),
        "destination_tag": tx.get("DestinationTag"),
        "source_tag": tx.get("SourceTag"),
        "delivered_xrp": xrp_amount(delivered),
        "delivered_raw": None if xrp_amount(delivered) is not None else delivered,
        "fee_xrp": xrp_amount(tx.get("Fee", "0")),
    }


def summarize_account(res: dict) -> dict:
    d = res.get("account_data") or {}
    dom = d.get("Domain")
    try:
        dom = bytes.fromhex(dom).decode("utf-8", "replace") if dom else None
    except ValueError:
        pass
    return {
        "account": d.get("Account"),
        "error": res.get("error"),
        "ledger_index": res.get("ledger_index") or res.get("ledger_current_index"),
        "validated": res.get("validated"),
        "balance_xrp": xrp_amount(d.get("Balance")) if d else None,
        "sequence": d.get("Sequence"),
        "flags": d.get("Flags"),
        "domain": dom,
        "owner_count": d.get("OwnerCount"),
    }


def history(account: str, ledger_min: int, limit: int = 200) -> list[dict]:
    rows, marker = [], None
    while len(rows) < limit:
        p = {"account": account, "ledger_index_min": ledger_min, "ledger_index_max": -1,
             "forward": True, "limit": min(100, limit - len(rows))}
        if marker:
            p["marker"] = marker
        res, _ = rpc_any("account_tx", p)
        for t in res.get("transactions", []):
            tx = t.get("tx_json") or t.get("tx") or {}
            merged = {**t, "tx_json": tx, "hash": t.get("hash") or tx.get("hash"),
                      "ledger_index": t.get("ledger_index") or tx.get("ledger_index"),
                      "close_time_iso": t.get("close_time_iso")}
            rows.append(summarize_tx(merged))
        marker = res.get("marker")
        if not marker:
            break
    return rows


def main(outdir: str = "run") -> None:
    os.makedirs(outdir, exist_ok=True)
    tx_res, ep = rpc_any("tx", {"transaction": TX_HASH, "binary": False, "api_version": 2})
    out = {"endpoint": ep, "tx_error": tx_res.get("error"), "tx": summarize_tx(tx_res) if "error" not in tx_res else None}
    if out["tx"]:
        led = int(out["tx"]["ledger_index"])
        for role in ("account", "destination"):
            acct = out["tx"][role]
            ai, _ = rpc_any("account_info", {"account": acct, "ledger_index": "validated", "api_version": 2})
            out[f"{role}_info"] = summarize_account(ai)
            hist = history(acct, led)
            out[f"{role}_tx_after"] = [h for h in hist if h["hash"] != TX_HASH]
            out[f"{role}_tx_after_n"] = len(out[f"{role}_tx_after"])
            cps = {}
            for h in out[f"{role}_tx_after"]:
                for c in (h["account"], h["destination"]):
                    if c and c != acct:
                        cps[c] = cps.get(c, 0) + 1
            info = {}
            for c in list(cps)[:20]:
                r, _ = rpc_any("account_info", {"account": c, "ledger_index": "validated", "api_version": 2})
                info[c] = summarize_account(r)
            out[f"{role}_counterparties"] = info
    with open(os.path.join(outdir, "verify.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    for k, v in out.items():
        print("VERIFY", json.dumps({k: v}, sort_keys=True))


if __name__ == "__main__":
    main(*(sys.argv[2:3] if len(sys.argv) > 2 else []))
