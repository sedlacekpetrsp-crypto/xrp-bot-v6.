#!/usr/bin/env python3
"""Akceptační kontrola FINAL výsledku průběžné kontroly forward RSI(2) (2026-12-16).

Připraveno autopilot během #238 PŘED výpočtem FINAL (nic nepočítá, jen čte výstupy workflow
`rsi2-interim-review` a ověřuje je proti zmrazenému protokolu `INTERIM_REVIEW_PROTOCOL.md`
+ DODATEK 1). Nemění protokol ani prahy; jen mechanicky převádí výsledek na akci podle
sekce „Rozhodnutí“ protokolu, aby zápis do registru nešel ručně.

Použití (výstup workflow je ve větvi research/rsi2-interim-review-20261215):
    git worktree add /tmp/iw origin/research/rsi2-interim-review-20261215
    python3 tools/autopilot/check_rsi2_interim_final.py /tmp/iw
Návratový kód: 0 = FINAL přijat (akce v JSON), 2 = ještě není FINAL (čekat),
3 = FINAL nepřijat (rozpor/hash/NESHODA ⇒ výsledek NEPOUŽÍT).
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

D = "research/forward/rsi2_pullback"
START, CUTOFF = "2026-11-07", "2026-12-15"
HASH_FILES = (f"{D}/INTERIM_FROZEN.sha256", f"{D}/INTERIM_DODATEK1.sha256")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_hashes(root: Path) -> list[str]:
    errs = []
    for hf in HASH_FILES:
        f = root / hf
        if not f.exists():
            errs.append(f"chybí {hf}")
            continue
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            want, name = line.split(None, 1)
            p = root / name.strip().lstrip("*")
            if not p.exists():
                errs.append(f"chybí zmrazený soubor {name}")
            elif _sha(p) != want:
                errs.append(f"hash nesouhlasí: {name}")
    return errs


def evaluate(review: dict, verify: dict) -> dict:
    """Vrátí {'state': WAIT|REJECT|ACCEPT, 'errors': [...], 'action': ...}."""
    errs: list[str] = []
    if review.get("status") != "FINAL" or (review.get("forward_updated_for") or "") < CUTOFF:
        return {"state": "WAIT", "errors": [f"status={review.get('status')}, "
                f"forward_updated_for={review.get('forward_updated_for')} (< {CUTOFF} nebo ne FINAL)"],
                "action": None}
    if review.get("window") != [START, CUTOFF]:
        errs.append(f"okno review {review.get('window')} ≠ {[START, CUTOFF]}")
    if verify.get("verifies_status") != "FINAL" or verify.get("window") != [START, CUTOFF]:
        errs.append(f"přepočet není pro FINAL okno ({verify.get('verifies_status')}, {verify.get('window')})")
    if verify.get("verdict") != "SHODA" or verify.get("differences"):
        errs.append(f"nezávislý přepočet: {verify.get('verdict')} {verify.get('differences')}")
    k1 = review.get("K1", {})
    for key, vk in (("mu", "mu"), ("S", "S"), ("p_two_sided", "p_two_sided")):
        a, b = k1.get(key), verify.get(vk)
        if a is None or b is None or not math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-12):
            errs.append(f"K1.{key} review={a} ≠ přepočet={b}")
    for sym, r in (review.get("per_symbol") or {}).items():
        v = (verify.get("per_symbol") or {}).get(sym)
        if v is None:
            errs.append(f"{sym} chybí v přepočtu")
            continue
        for f in ("bt_eligible_days", "bt_signal_days", "fwd_eligible_days", "fwd_signal_days", "fwd_signal_dates"):
            if r.get(f) != v.get(f):
                errs.append(f"{sym}.{f} review={r.get(f)} ≠ přepočet={v.get(f)}")
    k5 = review.get("K5", {})
    for a, b, n in ((k5.get("x2_return_pct"), verify.get("x2_return_pct_from_equity"), "×2 výnos"),
                    (k5.get("x2_loss_streak"), verify.get("x2_loss_streak"), "ztráty po sobě")):
        if a is None or b is None or not math.isclose(float(a), float(b), abs_tol=1e-6):
            errs.append(f"K5 {n} review={a} ≠ přepočet={b}")
    if errs:
        return {"state": "REJECT", "errors": errs, "action": "výsledek NEPOUŽÍT; zapsat NESHODA a opravit ve výzkumné větvi"}

    # Mapování na sekci „Rozhodnutí“ zmrazeného protokolu (pořadí = závažnost).
    k1v, k2v = k1.get("verdict", ""), review.get("K2", {}).get("verdict", "")
    k3v, k5v = review.get("K3", {}).get("verdict", ""), k5.get("verdict", "")
    actions, notify = [], False
    if "CHYBA" in k1v or "CHYBA" in k2v:
        actions.append("CHYBA MECHANIKY ⇒ oprava runneru ve výzkumné větvi + oponentura; forward výsledky do opravy NEPLATNÉ")
        notify = True
    if k1v.startswith("NESOULAD") or k3v.startswith("NESOULAD"):
        actions.append("NESOULAD ⇒ zápis do registru + zpráva vlastníkovi; nic neladit, forward běží dál")
        notify = True
    if k5v.startswith("spuštěno"):
        actions.append("K5 stop-loss spuštěno ⇒ zpráva vlastníkovi (zadání 2026-11-06); nic se nevypíná automaticky")
        notify = True
    if not actions:
        actions.append("pokračovat beze změny do hlavního vyhodnocení (≥ 30 obchodů, nejdřív 2027-01-05)")
    line = (f"RSI(2) forward průběžná kontrola FINAL {START}…{CUTOFF}: K1 {k1v} (μ={float(k1['mu']):.2f}, "
            f"S={k1['S']}, p={float(k1['p_two_sided']):.3f}); K2 {k2v}; K3 {k3v}; K5 {k5v}; přepočet SHODA; "
            f"N +0; nehodnotí ziskovost (post-hoc, B6 nesplněno)")
    return {"state": "ACCEPT", "errors": [], "action": actions, "notify_owner": True,
            "notify_reason": "milník hlavní stopy (FINAL)" + (" + protokolem vyžadované hlášení" if notify else ""),
            "registry_line": line}


def main(argv: list[str]) -> int:
    root = Path(argv[1] if len(argv) > 1 else ".")
    try:
        review = json.loads((root / D / "interim_review.json").read_text())
        verify = json.loads((root / D / "interim_verify.json").read_text())
    except (OSError, ValueError) as e:
        print(json.dumps({"state": "REJECT", "errors": [f"nelze načíst výstupy: {e}"]}, ensure_ascii=False))
        return 3
    res = evaluate(review, verify)
    if res["state"] == "ACCEPT":
        herr = check_hashes(root)
        if herr:
            res = {"state": "REJECT", "errors": herr, "action": "výsledek NEPOUŽÍT (zmrazené soubory změněny)"}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return {"ACCEPT": 0, "WAIT": 2}.get(res["state"], 3)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
