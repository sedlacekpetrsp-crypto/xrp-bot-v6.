# XS_SMART_RETAIL_DIVERGENCE_1D — krok 0: VÝSLEDEK = **POWER_NO-GO** (STOP bez variant, N +0)

Výhradně PAPER. Protokol `PROTOCOL_STEP0.md` FROZEN `647eac49` před daty (+ DODATEK A/A-r2 `c75978cf`/`d5550bdd`, rovněž před daty).
RUN_REQUEST `24e96d96` → GitHub Actions **52185377117** success (exact head `24e96d96`, offline testy, `FROZEN.sha256` OK) →
výstup `d57596f3` (`run/step0.json`, `run/panel.csv.gz`, `run/sources.json.gz`, `run/recount.json`). Žádné ceny od D 00:00 UTC,
žádné výnosy ani PnL. Nezávislý přepočet (čistý Python) **MATCH** ve všech 10 položkách (tolerance 1e−9).

## Brány (pořadí podle §5, první selhání rozhoduje)
| Brána | Výsledek | Práh | |
|---|---|---|---|
| D2 survivorship S_del | 41 (254 symbolů kdy v top-20; 1 518 / 3 814 platných členo-dnů ukončených) | ≥ 5 | ✔ |
| **P1 N_eff vývoj** | **278,8** (981 způsobilých dní od 2021-12-09; ρ̄₁…₄ = 0,68 / 0,39 / 0,18 / 0,02) | ≥ 300 | **✘** |
| P1 N_eff holdout | 134,0 (505 dní 2025-07-14 … 2026-11-30) | ≥ 75 | ✔ |
| P5 ρ̄ ret1d / ret7d / av / size / tf5 / doi | +0,13 / +0,12 / +0,09 / +0,00 / +0,07 / +0,13 | |ρ̄| < 0,5 | ✔ (nerozhoduje) |

⇒ **POWER_NO-GO.** Vývojový úsek má jen 981 způsobilých dní (metrics začínají 2021-12-01; 996 dní `incomplete` před nimi, 43 `univ_lt20`)
a šok pozicování je perzistentní 2–3 dny, takže N_eff vývoje nedosáhl 300.

## Popisně (nerozhoduje)
- Průměr |ρ| ve vývoji 0,21–0,32 u všech kontrol; ρ̄(sig, lvl) = +0,25; N_eff úrovně `lvl` jen 58,9 / 26,8 (úroveň by P1 nesplnila vůbec).
- Obrat plánu long top-5 / short bottom-5 (gross 1): 0,78 / den vývoj, 0,75 holdout. Členů ve způsobilém dni Ø 19,9 / 20,0.
- Staženo 40 926 metrics zipů + spot/perp 1d, vše ověřeno `.CHECKSUM` (SHA-256 v `run/sources.json.gz`).

## Rozhodnutí
STOP bez variant (jiné okno, úroveň místo šoku, kratší vyhlazení, jiný poměr ani delší historie z jiného zdroje se nezkouší — §5).
**DODATEK A se nespouští**: verdikt kroku 0 ≠ GO je konečný (ADDENDUM_A.md; `guard` by běh odmítl). N +0 (zůstává 496).
Omezení beze změny: revize metrics archivu neprokazatelné (PR #42), D2 UNVERIFIED. Bez merge/deploy/LIVE. Další HUNT-DAILY kandidát.
