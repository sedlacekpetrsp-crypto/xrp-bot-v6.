# XS_ABNORMAL_VOLUME_1D — VÝSLEDEK: **NO-GO (G0: hrana pod náklady a statisticky nulová)**

Výhradně PAPER. Protokol FROZEN `58e9e06` (před daty) · kód FROZEN `a25bbaf` (`FROZEN.sha256`, ověřeno v Actions) · `RUN_REQUEST` `eea751f` ·
GitHub Actions run **50179832366** (success, 2026-12-17 23:07–23:25Z). Artefakt `xs-abnormal-volume-run` (id 17177010497, SHA-256 zipu
`2d6d5592…8f4e9c`; results.json, trades.csv, data_source.json se SHA-256 všech zipů) je u runu; čísla níže přepsána z logu kroku „Evaluate“.

## Data (G1)
- S3 listing `data/futures/um/monthly/klines/` → **934 symbolů** po vyloučení, 1h 2020-01…2026-11, každý zip ověřen `.CHECKSUM` (fetch `1a0df04`).
- G1 bez nálezu; nezávislý přepočet z ledgeru max. rel. odchylka **2,2e-16**.

## G0 předbrána (jen ladění 2020-07-01…2022-12-31, LEG 6, K 7, ×1)
| metrika | hodnota | práh |
|---|---|---|
| průměrný hrubý denní výnos koše | **+0,034 %** (3,4 bp) | ≥ 3 × náklad |
| průměrný all-in denní náklad (×1) | **0,052 %** (5,2 bp) | — |
| poměr hrubý / náklad | **0,66** | ≥ 3 |
| Newey–West t hrubého výnosu (lag 7) | **0,57** | ≥ 2 |

⇒ **G0 FAIL na obou podmínkách.** Validace 2023–24 ani holdout **nebyly otevřeny**.

| běh (ladění) | čistý log | PF denní | max DD | obrat/den | roky (čistý log) |
|---|---|---|---|---|---|
| LEG6 ×1 | −0,351 | 0,97 | 48,5 % | 19,3 % | 2020 +0,228 · 2021 −0,215 · 2022 −0,363 |
| LEG6 ×2 | −0,824 | 0,89 | 64,2 % | 15,5 % | 2020 +0,126 · 2021 −0,407 · 2022 −0,543 |

## Interpretace (popisně, bez nových variant)
- Znaménko hrubé hrany odpovídá hypotéze (+3,4 bp/den), ale t 0,57 ⇒ v šumu; ani bez nákladů by to G0 neprošlo.
- Kladný byl jen rok 2020 (krátký kus vzorku od 07/2020); 2021 i 2022 ztrátové i ×1.
- Obrat 19 %/den odpovídá konstrukci (≤ 2/7); náklad 5,2 bp/den byl očekávaný — problém je hrana, ne náklady.
- Informační Spearman AV↔výnos D−1 je jen v `results.json` artefaktu (shell ho nestáhne, blob mimo allowlist); na verdikt nemá vliv.
- Podle §6 **žádné další varianty** (jiné K, okno průměru, znaménko, nohy, univerzum, β-neutralizace, podmínění výnosem).

## Evidence
N +3 (LEG 6 + sousedé 4/8 dle §6; ledger DSR 472 → **475**). Verdikt **NO-GO**. Bez merge, deploy, Renderu.
