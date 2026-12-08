"""SODAX discovery, dodatek 1c (issue #99). Read-only veřejné GET. Viz PROTOCOL.md §6."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_discovery as fd  # noqa: E402
from fetch_1b import xrp_items  # noqa: E402

URLS = ["https://api.sodax.com/v1/be/config/hub/assets", "https://api.sodax.com/v1/swaps/tokens/xrp"]


def main() -> int:
    res = {}
    for u in URLS:
        st, ct, body, err = fd.fetch(u)
        rec = {"status": st, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "error": err}
        try:
            rec["xrp"] = xrp_items(json.loads(body))
        except ValueError:
            rec["json_valid"] = False
        res[u] = rec
        print(f"{u} status={st} bytes={len(body)} sha256={rec['sha256'][:16]} n_xrp={len(rec.get('xrp', []))} {err}")
    print("RESULT_1C", json.dumps(res, ensure_ascii=False, separators=(",", ":"))[:30000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
