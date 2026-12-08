"""SODAX discovery, dodatek 1b (issue #99). Read-only veřejné GET. Viz PROTOCOL.md §5."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_discovery as fd  # noqa: E402

BASE = "https://api.sodax.com/v1/be"
OPENAPI_SHA_STEP1 = "614cacfa070dd82c"  # prefix z kroku 1 (run 48183199803)
OPS = ["/solver/volume", "/intent/{intentHash}", "/partners/volume/tokens",
       "/partners/volume/series", "/partners/volume/total"]
CONFIGS = ["/config/spoke/chains", "/v2/config/spoke/all-chains-configs", "/config/hub/assets",
           "/v2/config/swap/tokens", "/v2/config/relay/chain-id-map"]


def op_params(doc: dict, path: str) -> list:
    get = ((doc.get("paths") or {}).get(path) or {}).get("get") or {}
    return [{"name": p.get("name"), "in": p.get("in"), "required": p.get("required", False),
             "schema": p.get("schema"), "description": (p.get("description") or "")[:200]}
            for p in get.get("parameters") or []]


def xrp_items(doc, path="$") -> list:
    """Nejmenší objekty (dict), jejichž přímý klíč nebo skalární hodnota obsahuje 'xrp' — celé, bez odhadů."""
    out = []
    if isinstance(doc, dict):
        direct = any("xrp" in str(k).lower() or (not isinstance(v, (dict, list)) and "xrp" in str(v).lower())
                     for k, v in doc.items())
        if direct:
            return [{"path": path, "item": doc}]
        for k, v in doc.items():
            out += xrp_items(v, f"{path}.{k}")
    elif isinstance(doc, list):
        for i, v in enumerate(doc):
            out += xrp_items(v, f"{path}[{i}]")
    elif isinstance(doc, str) and "xrp" in doc.lower():
        out.append({"path": path, "item": doc})
    return out


def main(out_dir: str) -> int:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res = {}
    st, ct, body, err = fd.fetch(f"{BASE}/docs-json")
    sha = hashlib.sha256(body).hexdigest()
    doc = json.loads(body) if st == 200 else {}
    res["openapi"] = {"status": st, "sha256": sha, "same_as_step1": sha.startswith(OPENAPI_SHA_STEP1),
                      "params": {p: op_params(doc, p) for p in OPS}, "error": err}
    for p in CONFIGS:
        st, ct, body, err = fd.fetch(BASE + p)
        (out / (p.strip("/").replace("/", "_") + ".body")).write_bytes(body)
        rec = {"status": st, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "error": err}
        try:
            d = json.loads(body)
            rec["top_keys"] = sorted(d)[:50] if isinstance(d, dict) else f"array[{len(d)}]"
            rec["xrp"] = xrp_items(d)[:40]
        except ValueError:
            rec["json_valid"] = False
        res[p] = rec
        print(f"{p} status={st} bytes={len(body)} sha256={rec['sha256'][:16]} {err}")
    (out / "result_1b.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print("RESULT_1B", json.dumps(res, ensure_ascii=False, separators=(",", ":"))[:120000])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "run1b"))
