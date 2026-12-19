"""H-B TOKEN_UNLOCK_PRE_DRIFT — týdenní kontrola dostupnosti BEZPLATNÝCH PIT zdrojů (rozhodnutí vlastníka 2026-12-14).

Není to pokus (N +0) ani krok 0: nečte žádné ceny, žádné události, žádné velikosti odemčení. Zjišťuje jen, zda
existuje bezplatný a veřejně licencovaný zdroj historických plánů odemčení, který by šel použít v DODATKU 2
k PROTOCOL.md (FROZEN 4fb90de). Spouští se jen v GitHub Actions (push `CHECK_REQUEST`), ≈ 1× týdně, poprvé ≥ 2026-12-21.

Zdroje (pevné, zvolené před kontrolou):
  C1 DefiLlama `api.llama.fi/emissions` — HTTP stav (12-14: 402 Payment Required).
  C2 GitHub `DefiLlama/emissions-adapters` — veřejný open-source repozitář definic vestingu: licence, datum
     vzniku, počet souborů v `protocols/`. Git historie by mohla sloužit jako PIT důkaz (definice existovala před D−7).
  C3 Wayback CDX `token.unlocks.app` — počet snímků 2021–2026 (jen počet, obsah se nečte).
Pravidlo (fail closed): kandidát = C2 dostupný ∧ licence v ALLOWED_LICENSES ∧ ≥ MIN_PROTOCOL_FILES souborů ∧
repo vzniklo ≤ 2023-12-31 (aby git historie pokryla aspoň část okna 2021–2026). Kandidát NEZNAMENÁ GO: další krok je
DODATEK 2 (nový protokol před daty), oponentura asynchronně. C1 = 200 ⇒ zdroj S1 opět zdarma ⇒ stačí nový RUN_REQUEST.

Použití: python -I research/token_unlock_step0/pit_source_check.py run   → run/pit_check.json
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = {"User-Agent": "xrp-bot-v6-research-pit-check (PAPER, public metadata only)"}
C1_URL = "https://api.llama.fi/emissions"
C2_REPO = "DefiLlama/emissions-adapters"
C2_API = "https://api.github.com/repos/" + C2_REPO
C3_CDX = ("https://web.archive.org/cdx/search/cdx?url=token.unlocks.app&matchType=domain"
          "&from=2021&to=2026&filter=statuscode:200&showNumPages=true")
ALLOWED_LICENSES = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Unlicense", "CC0-1.0", "CC-BY-4.0"}
MIN_PROTOCOL_FILES = 60          # = B1_TOTAL kroku 0 (jinak by B1 nemohla projít ani teoreticky)
MAX_CREATED = "2023-12-31"


def _get(url, timeout=60, auth=True):
    """Vrátí (http_status, bytes|None). Žádná výjimka ven — kontrola dostupnosti nesmí padat na síti."""
    hdr = dict(UA)
    tok = os.environ.get("GITHUB_TOKEN")
    if auth and tok and url.startswith("https://api.github.com/"):
        hdr["Authorization"] = "Bearer " + tok
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:  # noqa: BLE001
        return f"ERR {type(e).__name__}", None


def evaluate(c1_status, repo_meta, protocol_files, cdx_pages):
    """Čisté rozhodnutí z naměřených metadat (testováno offline)."""
    out = {"c1_status": c1_status, "c1_free": c1_status == 200, "c2": None, "c3_cdx_pages": cdx_pages}
    if repo_meta is not None:
        lic = ((repo_meta.get("license") or {}).get("spdx_id")) or "NONE"
        created = (repo_meta.get("created_at") or "9999")[:10]
        reasons = []
        if lic not in ALLOWED_LICENSES:
            reasons.append(f"licence {lic} mimo povolené")
        if protocol_files is None or protocol_files < MIN_PROTOCOL_FILES:
            reasons.append(f"souborů protocols/ {protocol_files} < {MIN_PROTOCOL_FILES}")
        if created > MAX_CREATED:
            reasons.append(f"repo vzniklo {created} > {MAX_CREATED}")
        out["c2"] = {"license": lic, "created": created, "pushed": (repo_meta.get("pushed_at") or "")[:10],
                     "archived": bool(repo_meta.get("archived")), "protocol_files": protocol_files,
                     "candidate": not reasons, "reasons": reasons}
    if out["c1_free"]:
        out["verdict"] = "S1_FREE_AGAIN"          # stačí nový RUN_REQUEST se zmrazeným kódem
    elif out["c2"] and out["c2"]["candidate"]:
        out["verdict"] = "CANDIDATE_C2"           # další krok: DODATEK 2 před daty
    elif repo_meta is None or protocol_files is None:
        # Oprava 2026-12-19 (běh #259): 1. kontrola dostala od GitHub API 404 s tokenem Actions ⇒ C2 nebylo
        # změřeno. Nezměřené C2 se nesmí vydávat za „žádný zdroj“; H-B zůstává POZASTAVENO (fail closed).
        out["verdict"] = "C2_UNMEASURED"
    else:
        out["verdict"] = "NO_FREE_SOURCE"         # H-B zůstává POZASTAVENO, další kontrola za týden
    return out


def _gh(url):
    """GitHub API: nejdřív s tokenem Actions, při ne-200 znovu anonymně (veřejné repo; token instalace může mít 404)."""
    st, blob = _get(url)
    if st != 200:
        st, blob = _get(url, auth=False)
    return st, blob


def run():
    c1, _ = _get(C1_URL)
    st, blob = _gh(C2_API)
    meta = json.loads(blob) if st == 200 and blob else None
    files = None
    st2 = None
    if meta is not None:
        st2, blob2 = _gh(C2_API + "/contents/protocols")
        if st2 == 200 and blob2:
            files = sum(1 for x in json.loads(blob2) if x.get("type") == "file")
    st3, blob3 = _get(C3_CDX)
    pages = None
    if st3 == 200 and blob3:
        try:
            pages = int(blob3.decode().strip())
        except ValueError:
            pages = None
    res = evaluate(c1, meta, files, pages)
    res["checked_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    res["c2_api_status"] = st
    res["c2_contents_status"] = st2
    os.makedirs("run", exist_ok=True)
    with open("run/pit_check.json", "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return res


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("použití: pit_source_check.py run")
    run()
