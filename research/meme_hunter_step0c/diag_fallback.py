"""MEME_HUNTER krok 0c — DIAGNOSTIKA záložních košů (verdikt kroku 0c NEMĚNÍ; PROTOCOL_STEP0C §5).

Pro tokeny s košem FALLBACK z run/tokens.csv (run 50457994278) najde transakce oceněné jen zálohou (nejvýš 5 na token)
a zapíše, které programy volají, diskriminátory řádků `Program data:` a vlastníky/minty post-zůstatků.
Cíl: zjistit, zda jde o AMM (předpoklad 0c) nebo o jinou příčinu — podklad pro případný prospektivní sběr. Bez výnosů.
"""
from __future__ import annotations

import base64
import csv
import importlib.util
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("step0c", _ROOT / "research/meme_hunter_step0c/step0c.py")
c = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c)

MAX_PER_TOKEN = 5
INVOKE = re.compile(r"^Program (\w+) invoke \[(\d+)\]")


def describe(tx: dict, mint: str) -> dict:
    meta = tx.get("meta") or {}
    progs, discs = [], []
    for line in meta.get("logMessages") or []:
        m = INVOKE.match(line)
        if m and m.group(1) not in progs:
            progs.append(m.group(1))
        if line.startswith("Program data: "):
            try:
                discs.append(base64.b64decode(line[14:])[:8].hex())
            except Exception:  # noqa: BLE001
                discs.append("bad")
    keys = c._keys(tx)
    post = [{"owner": b.get("owner"), "mint": "TOKEN" if b.get("mint") == mint else ("WSOL" if b.get("mint") == c.WSOL else b.get("mint")),
             "amount": (b.get("uiTokenAmount") or {}).get("amount"), "program": b.get("programId")}
            for b in meta.get("postTokenBalances") or []]
    ins = [line for line in (meta.get("logMessages") or []) if line.startswith("Program log: Instruction:")][:8]
    return {"payer": keys[0] if keys else None, "programs": progs, "program_data_disc": discs[:8], "instructions": ins,
            "post_balances": post[:12], "event_disc_expected": c.s0b.TRADE_DISC.hex()}


def main():
    rows = list(csv.DictReader(open(_ROOT / "research/meme_hunter_step0c/run/tokens.csv")))
    out = []
    for r in rows:
        if int(r["n_fallback"]) == 0:
            continue
        mint, tc = r["mint"], int(r["t_create"])
        sigs, before = [], None
        for _ in range(c.MAX_PAGES):
            opts = {"limit": 1000, "commitment": "finalized"}
            if before:
                opts["before"] = before
            res = c.rpc("getSignaturesForAddress", [mint, opts])[0]
            if not res:
                break
            sigs.extend(res)
            if len(res) < 1000 or (res[-1].get("blockTime") or 0) <= tc:
                break
            before = res[-1]["signature"]
        found, checked = [], 0
        for sg in reversed(sigs):  # od nejstarších v okně
            bt = sg.get("blockTime")
            if sg.get("err") is not None or bt is None or not (tc <= bt < tc + c.WIN):
                continue
            if checked >= 60 or len(found) >= MAX_PER_TOKEN:
                break
            checked += 1
            tx = c.fetch_tx(sg["signature"])
            if tx and c.price_tx(tx, mint)[0] == "FALLBACK":
                d = describe(tx, mint)
                d["signature"] = sg["signature"]
                d["t_rel"] = bt - tc
                found.append(d)
        out.append({"layer": r["layer"], "mint": mint, "checked": checked, "fallback_tx": found})
        print(json.dumps(out[-1])[:2000], flush=True)
    Path(sys.argv[1] if len(sys.argv) > 1 else "research/meme_hunter_step0c/diag").mkdir(parents=True, exist_ok=True)
    (Path(sys.argv[1] if len(sys.argv) > 1 else "research/meme_hunter_step0c/diag") / "fallback_diag.json").write_text(
        json.dumps({"errors_n": len(c.s0b.ERRORS), "tokens": out}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
