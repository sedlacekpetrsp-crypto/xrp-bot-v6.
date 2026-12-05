# G1 one-shot (Top Risk Radar V1, pokles XRP ≥ 20 % do 14 d) — výsledek

**Verdikt: INCONCLUSIVE** (zmrazený protokol `G1_FREEZE_MANIFEST_V4_20261205.md`, LOCKED `f87ee9b`, CI 47581362194;
start `1fe0bca` = `G1_LOCK.json`; běh Actions **47581612443** 2026-12-05 23:17–23:26 UTC; marker `62cc36e` + tag
`g1-oneshot-consumed-20261205`; výsledek `34208a7`). **Spotřebováno — žádné opakování bez nového protokolu.**

| fold | ref | n | epizody | hodnotitelný | BSS kandidát vs ref |
|---|---|---|---|---|---|
| 2022 | B1 | 365 | 7 | ano | −0,0193 |
| 2023 | M0 | 351 | 2 | ne | +0,1345 |
| 2024 | B2 | 366 | 7 | ano | +0,1512 |
| 2025 | B1 | 365 | 4 | ano | −0,0046 |
| 2026 | B1 | 290 | 2 | ne | +0,0262 |

- Pooled BSS **+0,0437**; CI95 (14 d) [−0,0104; +0,0923], (28 d) [−0,0136; +0,0969], GO-only 91 d [−0,0061; +0,0982]
  ⇒ interval obsahuje 0. Kladné hodnotitelné foldy **1/3** (požadováno ≥ 2) ⇒ GO vyloučeno nezávisle na CI.
- Sekundární (neovlivňují verdikt): alarm p90 — 6 alarmových epizod, 3 pravdivé, recall epizod 3/22; kalibrační sklon 0,69.
- Nezávislý přepočet BSS: automatický (`independent_bss_recount` MATCH) + ruční přepočet jiným kódem z `predictions.csv`
  (autopilot #178): pooled 0,043681, všech 5 foldů shodně. `SHA256SUMS` OK.
- **Otevřeno (m5):** `ci_recount: PENDING_MANUAL` — nezávislý přepočet CI jiným kódem (předáno ChatGPT). Nemůže změnit
  GO (podmínka foldů), mohl by jen INCONCLUSIVE ↔ NO_GO; horní mez +0,09 to činí nepravděpodobným.
- Flag `EPISODE_COUNT_BASIS_DIFFERS:fold_sum_22_pooled_21` je očekávaný (báze LOW_N = pooled 21 dle D2).
- Poznámka: `G1_LOCK.json` uvádí `locked_utc` 23:55Z a 1. řádek manifestu 23:50 UTC; skutečný čas zamčení byl ~23:12–23:15 UTC
  (Actions/commit časy jsou rozhodující). Neopravuje se — soubory jsou zmrazené.

**Interpretace:** zmrazený historický test **neprokázal** spolehlivou predikční schopnost radaru pro pokles ≥ 20 %/14 d nad
jednoduchými referencemi. Nejde o obchodní strategii ani o P/L. Radar zůstává jen technicky funkční; žádné použití pro
obchodní rozhodnutí. Nové varianty jen s novým ekonomickým zdůvodněním a novým zmrazeným protokolem (multiple testing).
