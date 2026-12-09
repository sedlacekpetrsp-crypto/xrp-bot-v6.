"""SODAX discovery, dodatek 1d (issue #99). Read-only veřejné GET. Viz PROTOCOL.md §7."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_discovery as fd  # noqa: E402

BE = "https://api.sodax.com/v1/be"
HUB_ASSETS = f"{BE}/config/hub/assets"
SWAP_TOKENS = "https://api.sodax.com/v1/swaps/tokens/xrp"
FROM_TS, TO_TS = 1794182400, 1796774400  # 2026-11-09 00:00Z .. 2026-12-09 00:00Z (pevně, §7)
TOKEN_FIELDS = ("symbol", "address", "hubAsset", "vault", "decimals", "chainKey")


def hub_rows(doc) -> list[dict]:
    rows = []
    if not isinstance(doc, dict):
        return rows
    for chain, toks in doc.items():
        if not isinstance(toks, dict):
            continue
        for spoke, t in toks.items():
            if not isinstance(t, dict):
                continue
            if chain == "xrp" or "xrp" in str(t.get("symbol", "")).lower():
                rows.append({"chainKey": chain, "spoke": spoke, **{k: t.get(k) for k in
                             ("asset", "vault", "decimal", "symbol", "name")}})
    return rows


def pick_hub(rows: list[dict]) -> str | None:
    cand = {str(r["asset"]).lower() for r in rows
            if r["chainKey"] == "xrp" and str(r.get("symbol", "")).lower() == "xrp" and r.get("asset")}
    return cand.pop() if len(cand) == 1 else None


def token_items(doc) -> tuple[int, list[dict]]:
    items = doc if isinstance(doc, list) else (doc.get("items") or doc.get("data") or []) if isinstance(doc, dict) else []
    if not isinstance(items, list):
        items = []
    out = [{k: it[k] for k in TOKEN_FIELDS if k in it} for it in items
           if isinstance(it, dict) and "xrp" in str(it.get("symbol", "")).lower()]
    return len(items), out


def feed_summary(doc) -> dict:
    items = doc.get("items") if isinstance(doc, dict) else doc
    items = items if isinstance(items, list) else []
    ts = [i.get("timestamp") for i in items if isinstance(i, dict) and i.get("timestamp") is not None]
    return {"n": len(items), "ts_min": min(ts, default=None), "ts_max": max(ts, default=None),
            "top_keys": sorted(doc) if isinstance(doc, dict) else None, "first3": items[:3]}


def _get(url):
    st, ct, body, err = fd.fetch(url)
    rec = {"url": url, "status": st, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "error": err}
    try:
        doc = json.loads(body) if body else None
    except ValueError:
        doc, rec["json_valid"] = None, False
    if st != 200:
        rec["body_head"] = body[:500].decode("utf-8", "replace")
    print(f"{url} status={st} bytes={len(body)} sha256={rec['sha256']} {err}")
    return rec, doc


def main() -> int:
    res = {}
    rec, doc = _get(HUB_ASSETS)
    rec["rows"] = rows = hub_rows(doc)
    res["hub_assets"] = rec
    rec, doc = _get(SWAP_TOKENS)
    rec["n_items"], rec["xrp_tokens"] = token_items(doc)
    res["swap_tokens_xrp"] = rec
    hub = pick_hub(rows)
    res["hub_xrp"] = hub or "HUB_XRP_AMBIGUOUS"
    if hub:
        for side in ("outputToken", "inputToken"):
            rec, doc = _get(f"{BE}/solver/volume?" + urlencode({side: hub, "limit": 100}))
            rec["summary"] = feed_summary(doc)
            res[f"feed_{side}"] = rec
        rec, doc = _get(f"{BE}/partners/volume/series?" + urlencode(
            {"token": hub, "interval": "1d", "from": FROM_TS, "to": TO_TS}))
        rec["body"] = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))[:12000]
        res["series"] = rec
    print("RESULT_1D", json.dumps(res, ensure_ascii=False, separators=(",", ":"))[:30000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
