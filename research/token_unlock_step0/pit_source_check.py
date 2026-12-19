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
import subprocess
import sys
import tempfile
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


C2_GIT = "https://github.com/" + C2_REPO + ".git"


def license_spdx_from_text(text):
    """Hrubé určení SPDX z textu LICENSE (fallback bez GitHub API). Neznámé ⇒ NOASSERTION ⇒ fail closed."""
    t = " ".join((text or "").split()).lower()
    if not t:
        return None
    if "apache license" in t and "version 2.0" in t:
        return "Apache-2.0"
    if "permission is hereby granted, free of charge" in t and "mit" in t[:200]:
        return "MIT"
    if "this is free and unencumbered software released into the public domain" in t:
        return "Unlicense"
    if "cc0 1.0 universal" in t:
        return "CC0-1.0"
    if "permission to use, copy, modify, and/or distribute this software for any purpose" in t:
        return "ISC"
    if "redistribution and use in source and binary forms" in t:
        return "BSD-3-Clause" if "neither the name" in t else "BSD-2-Clause"
    return "NOASSERTION"


def _sh(args, cwd=None, timeout=300):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"{args[:3]} rc={r.returncode}: {r.stderr[-300:]}")
    return r.stdout


def c2_via_git(url=C2_GIT):
    """Fallback 2026-12-19 (běh #260): anonymní git clone bez blobů (nejde přes REST API ⇒ bez jeho limitu sdílené IP).
    Vrací (meta ve tvaru GitHub API, počet souborů v protocols/, počet podadresářů, chyba|None)."""
    try:
        with tempfile.TemporaryDirectory() as d:
            _sh(["git", "clone", "-q", "--bare", "--filter=blob:none", url, d + "/r"], timeout=600)
            g = d + "/r"
            roots = _sh(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=g).split()
            created = min(_sh(["git", "log", "-1", "--format=%cI", r], cwd=g).strip() for r in roots)
            pushed = _sh(["git", "log", "-1", "--format=%cI", "HEAD"], cwd=g).strip()
            tree = _sh(["git", "ls-tree", "HEAD", "protocols/"], cwd=g).splitlines()
            files = sum(1 for ln in tree if ln.split()[1] == "blob")
            dirs = sum(1 for ln in tree if ln.split()[1] == "tree")
            names = _sh(["git", "ls-tree", "--name-only", "HEAD"], cwd=g).split()
            lic_name = next((n for n in names if n.upper().startswith(("LICENSE", "LICENCE", "COPYING"))), None)
            spdx = license_spdx_from_text(_sh(["git", "show", "HEAD:" + lic_name], cwd=g)) if lic_name else None
            meta = {"license": {"spdx_id": spdx} if spdx else None, "created_at": created, "pushed_at": pushed,
                    "archived": False, "_source": "git_clone", "_license_file": lic_name}
            return meta, files, dirs, None
    except Exception as e:  # noqa: BLE001
        return None, None, None, f"{type(e).__name__}: {str(e)[:300]}"


def classify_not_public(res, api_status, git_err):
    """Běh #260 (Actions 50502536094): API 404 s tokenem + anonymní git clone žádá přihlášení ⇒ repo pod tímto jménem
    veřejně neexistuje (smazané/soukromé). To je změřený stav, ne výpadek ⇒ C2 není kandidát (fail closed)."""
    if (res.get("verdict") == "C2_UNMEASURED" and api_status == 404 and git_err
            and "could not read Username" in git_err):
        res["c2"] = {"candidate": False, "reasons": [f"{C2_REPO} veřejně nedostupné (API 404, git clone vyžaduje přihlášení)"]}
        res["verdict"] = "NO_FREE_SOURCE"
    return res


def run():
    c1, _ = _get(C1_URL)
    st, blob = _gh(C2_API)
    meta = json.loads(blob) if st == 200 and blob else None
    files = None
    st2 = None
    git_err = None
    dirs = None
    if meta is not None:
        st2, blob2 = _gh(C2_API + "/contents/protocols")
        if st2 == 200 and blob2:
            files = sum(1 for x in json.loads(blob2) if x.get("type") == "file")
    if meta is None or files is None:
        gmeta, gfiles, dirs, git_err = c2_via_git()
        if gmeta is not None:
            meta, files = gmeta, gfiles
    st3, blob3 = _get(C3_CDX)
    pages = None
    if st3 == 200 and blob3:
        try:
            pages = int(blob3.decode().strip())
        except ValueError:
            pages = None
    res = evaluate(c1, meta, files, pages)
    res = classify_not_public(res, st, git_err)
    res["checked_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    res["c2_api_status"] = st
    res["c2_contents_status"] = st2
    res["c2_source"] = (meta or {}).get("_source", "github_api" if meta else None)
    res["c2_protocol_dirs"] = dirs
    res["c2_git_error"] = git_err
    os.makedirs("run", exist_ok=True)
    with open("run/pit_check.json", "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return res


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("použití: pit_source_check.py run")
    run()
