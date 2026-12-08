"""SODAX discovery, krok 1 (issue #99). Read-only veřejné GET, bez tajných hodnot.

Použití: python -I fetch_discovery.py <out_dir>
Protokol: research/sodax_discovery_20261208/PROTOCOL.md
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

TARGETS = [
    ("be_openapi", "https://api.sodax.com/v1/be/docs-json"),
    ("volume_stats", "https://api.sodax.com/v1/be/solver/volume/stats"),
    ("volume_page1", "https://api.sodax.com/v1/be/solver/volume"),
    ("swaps_openapi", "https://api.sodax.com/v1/swaps/docs-json"),
]
TIMEOUT_S = 20
MAX_BYTES = 8 * 1024 * 1024
UA = "xrp-bot-v6-research/sodax-discovery-20261208 (read-only)"


def fetch(url: str) -> tuple[int | None, str, bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            body = r.read(MAX_BYTES + 1)
            return r.status, r.headers.get("Content-Type", ""), body[:MAX_BYTES], ""
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", "") if e.headers else "", e.read(65536), ""
    except Exception as e:  # síťová chyba: zaznamenat, neopakovat
        return None, "", b"", f"{type(e).__name__}: {e}"[:300]


def _type(v) -> str:
    return {dict: "object", list: "array", str: "string", bool: "bool", type(None): "null"}.get(
        type(v), "number" if isinstance(v, (int, float)) else type(v).__name__)


def summarize_openapi(doc) -> dict:
    if not isinstance(doc, dict) or "paths" not in doc:
        return {"valid_openapi": False}
    paths = {p: sorted(k for k in (ops or {}) if k in {"get", "post", "put", "delete", "patch"})
             for p, ops in doc["paths"].items()}
    schemas = (doc.get("components") or {}).get("schemas") or {}
    return {
        "valid_openapi": True,
        "openapi": doc.get("openapi") or doc.get("swagger"),
        "paths": paths,
        "schema_names": sorted(schemas),
        "schema_props": {n: sorted(((s or {}).get("properties") or {})) for n, s in schemas.items()},
    }


def summarize_items(doc) -> dict:
    if isinstance(doc, dict):
        items = doc.get("items")
        out = {"top_keys": sorted(doc)}
        if isinstance(items, list):
            out["n_items"] = len(items)
            if items and isinstance(items[0], dict):
                out["first_item_types"] = {k: _type(v) for k, v in sorted(items[0].items())}
                nested = {k: sorted(v) for k, v in items[0].items() if isinstance(v, dict)}
                if nested:
                    out["first_item_nested_keys"] = nested
        return out
    if isinstance(doc, list):
        return {"top_type": "array", "n_items": len(doc),
                "first_item_types": {k: _type(v) for k, v in sorted(doc[0].items())}
                if doc and isinstance(doc[0], dict) else None}
    return {"top_type": _type(doc)}


def classify(results: dict) -> str:
    ok = [results.get(k, {}).get("status") == 200 and results[k].get("json_valid")
          for k in ("be_openapi", "volume_page1")]
    return "OK" if all(ok) else ("PARTIAL" if any(ok) else "FAILED")


def main(out_dir: str) -> int:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    results, summary = {}, {}
    for name, url in TARGETS:
        t = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        status, ctype, body, err = fetch(url)
        (out / f"{name}.body").write_bytes(body)
        rec = {"url": url, "fetched_utc": t, "status": status, "content_type": ctype,
               "bytes": len(body), "truncated": len(body) >= MAX_BYTES,
               "sha256": hashlib.sha256(body).hexdigest(), "error": err, "json_valid": False}
        try:
            doc = json.loads(body) if body else None
            rec["json_valid"] = doc is not None
        except ValueError:
            doc = None
        if doc is not None and status == 200:
            summary[name] = summarize_openapi(doc) if name.endswith("openapi") else summarize_items(doc)
        results[name] = rec
        print(f"{name} status={status} bytes={len(body)} sha256={rec['sha256'][:16]} json={rec['json_valid']} {err}")
    verdict = classify(results)
    (out / "meta.json").write_text(json.dumps({"verdict": verdict, "targets": results}, indent=2, ensure_ascii=False))
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print("VERDICT", verdict)
    print("SUMMARY_JSON", json.dumps(summary, ensure_ascii=False, separators=(",", ":"))[:60000])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "run"))
