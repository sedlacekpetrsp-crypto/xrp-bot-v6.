"""PM-FEE-VERIFY krok 0, část B (PROTOCOL.md §4). Jen veřejné GET na Gamma API, bez klíčů a objednávek.

Použití: python fetch_fees.py slugs_window.txt run/
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

GAMMA = "https://gamma-api.polymarket.com/events?slug={slug}"
TF = {"5m": 300, "15m": 900}


def current_slugs(now: float) -> list[str]:
    out = []
    for a in ("btc", "eth", "sol", "xrp"):
        for tf, sec in TF.items():
            out.append(f"{a}-updown-{tf}-{int(now) // sec * sec}")
    return out


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "paper-research/1.0 (fee audit)"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()


def extract(raw: bytes) -> dict:
    evs = json.loads(raw)
    if not evs or not evs[0].get("markets"):
        return {"found": False}
    m = evs[0]["markets"][0]
    feeish = {k: v for k, v in m.items() if "fee" in k.lower()}
    return {"found": True, "slug": m.get("slug"), "closed": m.get("closed"),
            "feesEnabled": m.get("feesEnabled"), "feeSchedule": m.get("feeSchedule"), "fee_fields": feeish}


def main(slug_file: str, out_dir: str) -> int:
    out = Path(out_dir)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    window = Path(slug_file).read_text().split()
    groups = {"window": window, "current": current_slugs(time.time())}
    res, sums = {"fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "markets": []}, []
    for group, slugs in groups.items():
        for slug in slugs:
            rec = {"group": group, "slug_req": slug}
            for attempt in range(2):
                try:
                    raw = get(GAMMA.format(slug=slug))
                    p = out / "raw" / f"{slug}.json"
                    p.write_bytes(raw)
                    h = hashlib.sha256(raw).hexdigest()
                    sums.append(f"{h}  raw/{slug}.json")
                    rec.update(extract(raw), sha256=h)
                    break
                except Exception as e:  # noqa: BLE001
                    rec["error"] = repr(e)[:200]
                    time.sleep(0.5)
            res["markets"].append(rec)
            time.sleep(0.5)
    (out / "fees.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    ok = sum(1 for r in res["markets"] if r.get("found"))
    print(f"markets {len(res['markets'])} found {ok}")
    for r in res["markets"]:
        print(r["group"], r["slug_req"], r.get("feesEnabled"), json.dumps(r.get("feeSchedule")), r.get("error", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
