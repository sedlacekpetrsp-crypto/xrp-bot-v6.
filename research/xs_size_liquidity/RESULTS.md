# XS_SIZE_LIQUIDITY_1D — VÝSLEDEK: **NO-GO (G0: hrana ≈ 0 a pod náklady)**

Výhradně PAPER. Protokol FROZEN `89ca955` (před daty) · kód FROZEN `63dea03` (`FROZEN.sha256`, ověřeno v Actions) · `RUN_REQUEST` `f84c710` ·
GitHub Actions run **49880475600** (success, 2026-12-16 19:07–19:24Z). Artefakt `xs-size-liquidity-run` (results.json, trades.csv,
data_source.json se SHA-256 všech zipů) je u runu; čísla níže přepsána z logu kroku „Evaluate“.

## Data (G1)
- S3 listing `data/futures/um/monthly/klines/` → **934 symbolů** po vyloučení, 1h 2020-01…2026-11, každý zip ověřen `.CHECKSUM` (fetch `1a0df04`).
- G1 bez nálezu (jinak by verdikt byl INCONCLUSIVE); nezávislý přepočet z ledgeru max. rel. odchylka **2,2e-16**.

## G0 předbrána (jen ladění 2020-07-01…2022-12-31, LEG 6, ×1)
| metrika | hodnota | práh |
|---|---|---|
| průměrný hrubý denní výnos koše | **+0,0078 %** (0,8 bp) | ≥ 3 × náklad |
| průměrný all-in denní náklad (×1) | **0,0531 %** (5,3 bp) | — |
| poměr hrubý / náklad | **0,15** | ≥ 3 |
| Newey–West t hrubého výnosu (lag 5) | **0,14** | ≥ 2 |

⇒ **G0 FAIL na obou podmínkách** (hrana statisticky nulová a zároveň pod náklady). Validace 2023–24 ani holdout **nebyly otevřeny**.

| běh (ladění) | čistý log | PF denní | max DD | obrat/den | roky (čistý log) |
|---|---|---|---|---|---|
| LEG6 ×1 | −0,536 | 0,92 | 62,5 % | 15,3 % | 2020 +0,011 · 2021 −0,623 · 2022 +0,076 |
| LEG6 ×2 | −1,023 | 0,84 | 70,3 % | 12,5 % | 2020 −0,088 · 2021 −0,814 · 2022 −0,120 |

## Interpretace (popisně, bez nových variant)
- V PIT top-30 USDT-M perpů **prémie za nelikviditu/velikost hrubě neexistuje** (0,8 bp/den, t 0,14). Literatura (LTW 2022) ji nachází hlavně
  v širokém univerzu s mikro-capy, které na perpech s rozumnou likviditou nejsou obchodovatelné.
- Rok 2021 (alt-season) byl pro long méně likvidní / short nejlikvidnější **ztrátový** (−0,62 log) — nejlikvidnější kontrakty v top-30 v 2021
  rostly víc (rotace objemu do právě rostoucích coinů: objemové pořadí je zpětně korelované s výnosem).
- Obrat 15 %/den (ne „jednotky %“): churn na hranici top-30 a přeskupování pořadí; i bez něj by hrana 0,8 bp nestačila.
- Podle §6 **žádné další varianty** (jiné okno objemu, nohy, univerzum, váhy, β-neutralizace). G8 se nepočítala (segmenty neotevřeny).

## Evidence
N +3 (LEG 6 + sousedé 4/8 dle §6; ledger DSR 469 → **472**). Verdikt **NO-GO**. Bez merge, deploy, Renderu.
