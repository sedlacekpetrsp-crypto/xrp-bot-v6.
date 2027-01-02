# NEW3 A CADENCE — krok 0 (datový / power audit) — VÝSLEDEK

**Verdikt brány (PROTOCOL_STEP0 §6): GO_FREEZE_PROTOCOL** — jen „lze zmrazit protokol backtestu“, **ne** důkaz hrany.
Bez cen po vstupu, bez výnosů/PnL. N +0 (478). Protokol + kód FROZEN `d95d116` (FROZEN.sha256 ověřen v Actions),
RUN_REQUEST `8a0fba1`, Actions **50830251308** (15:09–15:20Z, success), výstup `ab333d5` (`run/step0.json`, `run/panel.csv.gz`,
`run/sources.json.gz` = SHA-256 všech 25 117 zipů, CHECKSUM ověřen; `run/recount.json`).

## Brána
| Kontrola | Hodnota | Práh | |
|---|---|---|---|
| N_eff vývoj (2020-01-01 … 2025-07-13) | 1 173 (platné dny 1 173 / 2 021) | ≥ 300 | PASS |
| N_eff holdout (2025-07-14 … 2026-11-30) | 144 (platné 144 / 505) | ≥ 75 | PASS |
| ρ̄(cadence, Σx posl. hodiny) | +0,012 | \|ρ\| < 0,5 | PASS |
| ρ̄(cadence, čistý tok nf) | +0,011 | \|ρ\| < 0,5 | PASS |
| ρ̄(cadence, TF5 ≈ XS_TAKER_FLOW) | +0,002 | \|ρ\| < 0,5 | PASS |
Nezávislý přepočet (čistý Python) z `panel.csv.gz`: **MATCH** (rozdíl ≤ 1e−15).

## Popisně (bez ladění)
- Univerzum: 254 symbolů kdykoli v PIT top-20 (spot USDT s perpem, vč. zaniklých), 2 219 měsíčních 1m zipů.
- Autokorelace pořadí skóre k = 1…10 ≈ 0 (|ρ̄_k| ≤ 0,04) ⇒ N_eff = N platných dní. Jaccard noh den→den 0,155 / 0,154
  (náhodný výběr 5 z 20 ≈ 0,14) ⇒ skóre nemá denní perzistenci po symbolech (informace pro protokol: signál, je-li, je ryze denní).
- Skóre: medián ≈ 0, kvantily 1 %/99 % −0,062/+0,064, přesné nuly 0 %, remízy na hranici 0.
- Posun fáze 1–4 min: ρ̄ 0,94/0,91/0,88/0,87, překryv noh 0,85/0,80/0,77/0,76 (okna se překrývají 56–59 z 60 min).
- **Omezení — neúplné dny:** pravidlo „všech 20 platných“ vyřadí 805/2 021 dní vývoje a 361/505 holdoutu (univerzum < 20: 43 dní 2020).
  Příčina = minuty s nulovým objemem / chybějící minuty: podíl neplatných členů 2020 33 %, 2023 14,5 %, 2026-04 a 2026-08 ≈ 29 %;
  nejčastěji ZEC, LINK, AVAX, ONT, ADA. Výběr platných dní tedy **není náhodný** (vyřazuje režimy nízké spot likvidity) —
  musí to řešit protokol backtestu ex ante (pravidlo pro neplatného člena), ne úprava této brány.
- large_trade_followthrough z klines nezměřitelné ⇒ otevřený bod P4 pro protokol. ZIP ≠ důkaz tehdejší dostupnosti (živě REST v 00:00).

## Další krok
Zmrazit PROTOCOL.md backtestu A (PAPER, izolovaná větev) dle specifikace ChatGPT R1: perp ×1 vstup ≥ 00:05, držení 24 h,
top-5/bottom-5 stejné váhy, 9,5 + 2 bp/stranu + skutečný funding, ×1/×2/×3, B&H a tržně neutrální benchmark, DSR (N 478 + 1),
chronologický holdout = výše uvedený; ex ante rozhodnout pravidlo neúplného dne (viz omezení). Bez merge/deploy/LIVE.
