# USDT_PEG_PRESSURE_1D — krok 0: VÝSLEDEK = **POWER_NO-GO** (uzavřeno, N +0)

Protokol FROZEN `c3af20f8` (před daty), kód `4bd639c2` (7 testů), RUN_REQUEST `e3b64645`, GitHub Actions run
**51775486411** (success, freeze check OK, testy 7/7), výstupy `b838aab0` v `run/`. Výhradně PAPER; žádný výnos ani P&L
se nepočítal.

| Položka | Hodnota | Brána (§4) |
|---|---|---|
| Data | 365 měsíčních zipů Vision 1m (USDC 91, TUSD 91, USDP 56, BUSD 52, FDUSD 41, PAX 34), **CHECKSUM 365/365 OK**, SHA-256 v `run/sources.json` | — |
| Pokrytí platných stavů | 2519 / 2526 dní = 99,72 % | ≥ 90 % ✔ |
| Podíl s(D−1) = 0 | 1,63 % | < 20 % ✔ |
| TRUE dny / Ø délka úseku | 447 / 2,63 dne | popisně |
| **Epizody (P80)** | **170 celkem — vývoj 120, holdout 50** | **≥ 300 a ≥ 75 ✘** |
| ρ_s(s, r1) / ρ_s(s, r7) | 0,064 / 0,133 (n 2519) | < 0,5 (nevyhodnocováno, ukončeno na bodu 3) |
| Nezávislý přepočet `recount.py` | **MATCH** (počty přesně, ρ ≤ 1e-9; exaktní Fraction) | INVALID_RUN ne |

Popisně (bez vlivu na verdikt): P70 234 epizod (70 v holdoutu), P90 83 (25); páry na den Ø 3,2–4,0, jediný pár
172 dní (2022–2023, přechod BUSD/USDC na Binance); medián |s| ≈ 1,86 bp.

**Verdikt dle §4 bod 3: POWER_NO-GO.** Prémie USDT nad ostatními USD stablecoiny je perzistentní (TRUE úseky ≈ 2,6 dne),
takže ani 80. percentil změny nedá dost nezávislých epizod; holdout 50 < 75. Podle protokolu se **neladí** percentil, okno
ani seznam párů (i popisný P70 by bránu nesplnil). Rodina „poptávka po USDT“ (MINT, TRON, PEG) je tímto bez otevřeného
kandidáta. N (DSR) +0 → 485. Bez merge/deploy/LIVE.
