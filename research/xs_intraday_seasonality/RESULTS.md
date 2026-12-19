# XS_INTRADAY_SEASONALITY_4H — VÝSLEDEK: **NO-GO (G0, náklady)**

Výhradně PAPER. Protokol FROZEN `b12bf8e` (před daty) · kód FROZEN `1a0df04` (`FROZEN.sha256`) · `RUN_REQUEST` `db99814` ·
GitHub Actions run **49832761767** (success, 2026-12-16 ~15:40Z). Artefakt `xs-intraday-seasonality-run` (results.json, trades.csv,
data_source.json se SHA-256 všech zipů) je na GitHubu u runu; čísla níže přepsána z logu kroku „Evaluate“.

Předchozí pokus run 49828973181 (kód `9a556de`) spadl **ve stahování** na symbolu `哈基米USDT` (ne-ASCII URL); evaluate neběžel,
žádný výsledek nebyl spatřen. Oprava `1a0df04` jen URL-encode cesty; protokol, engine a evaluate beze změny.

## Data (G1)
- S3 listing `data/futures/um/monthly/klines/` → **934 symbolů** po vyloučení (§2), 1h 2020-01…2026-11, každý zip ověřen `.CHECKSUM`.
- Duplicitní open_time 0, svíčky mimo mřížku 0; nezávislý přepočet z ledgeru max. rel. odchylka **2,2e-16** (≤ 1e-6).
- Podíl nucených uzavření ≤ 1 % (jinak by verdikt byl INCONCLUSIVE).

## G0 předbrána (jen ladění 2020-07-01…2022-12-31, L = 20, ×1)
| metrika | hodnota | práh |
|---|---|---|
| průměrný hrubý výnos koše / 4h blok | **+0,0463 %** (4,6 bp) | ≥ 3 × náklad |
| průměrný all-in náklad / blok (×1) | **0,1845 %** (18,5 bp) | — |
| poměr hrubý / náklad | **0,25** | ≥ 3 |
| Newey–West t hrubého výnosu (lag 6) | **4,37** | ≥ 2 |

⇒ **G0 FAIL** (poměr 0,25 ≪ 3). Validace 2023–24 ani holdout 2025-01…2026-11 **nebyly otevřeny** (`opened_segments = [tuning]`).

| běh (ladění) | čistý log-výnos | hrubý/blok | náklad/blok | PF denní | max DD | bloky s pozicí |
|---|---|---|---|---|---|---|
| L20 ×1 | −7,76 | +0,000463 | 0,001845 | 0,31 | 100 % | 5484/5484 |
| L20 ×2 | −17,93 | +0,000463 | 0,003694 | 0,07 | 100 % | 5484/5484 |

Benchmark: hotovost (0) — strategie po nákladech výrazně horší; ×3 a EW long top-30 se podle protokolu na ladění nepočítají.

## Interpretace (popisně, bez nových variant)
- Průřezová intradenní sezónnost **existuje hrubě** (t 4,4 při ~5 500 blocích) — ve shodě s literaturou, ale je řádově 4–5 bp/4 h.
- Strategie rebalancovaná každé 4 h obrací ≈ celou knihu ⇒ náklad ≈ 18 bp/blok (fee 0,095 % × 2 strany + skluz + funding) je 4× větší než hrana.
  Apriorní očekávání protokolu („pravděpodobně padne na nákladech“) potvrzeno.
- Podle §6 **žádné další varianty** (jiné L, bloky, kvintily, frekvence, univerzum). Případné použití jen jako *filtr načasování* existujících
  obchodů by byla nová hypotéza s vlastním protokolem a novelty gate — nezakládá se automaticky.

## Evidence
N +3 (L 20 + sousedé 10/40 dle §6; ledger DSR 466 → 469). Verdikt **NO-GO**. Bez merge, deploy, Renderu; FRIDAY-BOT kandidát z 0566 neprošel.
