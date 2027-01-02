# XS_TAKER_FLOW_IMBALANCE_1D — výsledek (**NO-GO**, 2026-12-18 15:23Z)

Výhradně PAPER. Protokol FROZEN `6a3070f` (před daty) → kód + 9 testů `2092350` → RUN_REQUEST `cbdbf7f` → GitHub Actions
**50322733190** (success; offline testy 43 passed, `sha256sum -c` protokolu i kódu OK, fetch 929 symbolů z listingu s ověřeným
`.CHECKSUM`, 934 souborů v panelu). Artefakt `xs-taker-flow-run` id 17239268312 (digest `sha256:efd206bd…4f9524`; results.json,
trades.csv, data_source.json se SHA-256 zipů) — jen na GitHubu (shell ho nestáhne, blob mimo allowlist). Čísla níže = `RESULTS_auto.md`
z logu jobu. Nezávislý přepočet z ledgeru: max rel. odchylka 5,5e-16. Nucená uzavření 0,03 % noh.

## Brány
| Brána | Výsledek | Hodnoty |
|---|---|---|
| G0 ladění ×1 | **PASS** | hrubě **27,7 bp/den** vs náklad 8,2 bp/den (poměr 3,37 ≥ 3), NW t 3,96 — první XS kandidát z OHLCV, který G0 prošel |
| G1 data | PASS | nucená uzavření 0,03 %, přepočet 5,5e-16 |
| G2 validace ×2 | **FAIL** | čistý log −0,382, PF 0,94 (×3 −1,051) |
| G3 holdout ×2 | **FAIL** | čistý log −1,069 (hrubě +9,2 bp/den, stejné znaménko) |
| G4 DSR (N 478) | FAIL | 0,00005 |
| G5 roky ×2 | FAIL | 2021 +0,80 · 2022 −0,49 · 2023 −0,21 · 2024 −0,17 (1/4) |
| G6 sousedé LEG 4/8 ×2 | FAIL | −0,583 / −0,362 |
| G7 DD | FAIL | validace 0,480 > 0,6 × 0,627 = 0,376; holdout 0,683 > 0,6 × 0,922 = 0,553 |
| G8 alfa | FAIL | validace α −3,9 bp/den (NW t −0,65), holdout α −7,6 bp/den |

## Klíčový řádek (LEG 6)
| segment | hrubě/den | NW t | náklad ×1/den | čistý log ×1 | ×2 | ×3 |
|---|---|---|---|---|---|---|
| ladění 2020-07…2022 | +27,7 bp | 3,96 | 8,2 bp | +1,580 | +0,828 | — |
| validace 2023–2024 | +14,4 bp | 2,40 | 9,1 bp | +0,286 | −0,382 | −1,051 |
| holdout 2025–2026-11 | +9,2 bp | 0,73 | 9,6 bp | −0,399 | −1,069 | −1,740 |
Benchmark rovnovážný top-30 ×1: validace +0,288, holdout −2,222 (max DD 0,92).

## Interpretace
Hrubá hrana existovala, ale **monotónně slábne** (27,7 → 14,4 → 9,2 bp/den) a od 2023 je pod nákladem ×2; v holdoutu ani ×1 nepokryje
náklad a statisticky mizí (t 0,73). Kladný výsledek ladění táhne hlavně 2020–2021 (překrývá se s obdobím vysokého altového momenta —
korelace TF s 5d výnosem je v `results.json` artefaktu, `info_tf_ret5_spearman_tuning`). Alfa vůči trhu ve validaci i holdoutu záporná.
Závěr: **NO-GO**. Žádné varianty (jiné okno, 4–8 h, spot, β-neutralizace, podmínění výnosem) — zakázáno protokolem §6. N +3 → **478**.
Bez merge, deploy, Renderu.
