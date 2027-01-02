# XS_COINBASE_PREMIUM_1D — krok 1 PAPER backtest: VÝSLEDEK = **NO-GO (G0 + G0R)**, N +3 → 496

2026-12-27, autopilot běh #305. Výhradně PAPER. Validace (2023–2024) a holdout (2025-01-01…2026-11-28) **neotevřeny**
(jejich 1m data ani funding se nestahovaly), dle PROTOCOL §3/§6.

## Dohledatelnost
- Protokol + `bt.py` + testy FROZEN `fcdb3911` (před cenami perpů), RUN_REQUEST `f940bd5f` ⇒ GitHub Actions **52073192058**
  (success, 07:09–07:29Z): offline testy 25/25, `sha256sum -c FROZEN.sha256` OK, backtest, nezávislý přepočet z `trades.csv.gz`
  **MATCH** (2 736 dní × variant, max_err 0,0); výstup `fd9b2781` (`run/results.json`, `signal.csv.gz`, `trades.csv.gz`,
  `daily.csv`, `recount.json`, `sources.json.gz`).
- Coinbase 6h: 258 bází, 4 789 oken, **0 % oken s chybou**. Binance Vision: 23 076 zipů (spot 1d, UM 1d, UM 1m ladění,
  fundingRate), **0 neshod CHECKSUM**.

## Ladění 2020-01-01 … 2022-12-31 (914 obchodovaných dní primary; 175 dní `few`, 12 `tie`)
| | hrubě bp/den | NW t | čistý ×1 | čistý ×2 | čistý ×3 | obrat/den | funding bp/den | max DD ×2 |
|---|---|---|---|---|---|---|---|---|
| **primary** (long top-5 x / short bottom-5) | **+12,3** | 2,11 | −5,4 | −23,1 | −40,8 | 1,54 | −0,08 | 90 % |
| resid (β jen z minulosti, β̄ −0,015) | +11,2 | 1,89 | −6,4 | −24,1 | — | 1,54 | +0,06 | 91 % |
| base_r1 (reverze) | −9,0 | −1,16 | −28,8 | −47,9 | — | 1,66 | −0,79 | 99 % |
Benchmark (b) EW long perpů +15,7 bp/den hrubě (2020–2022). Popisně `net2_full_rt` primary −33,7 bp/den.

## Brány
| Brána | Výsledek | Práh | |
|---|---|---|---|
| G0 | hrubě 12,3 bp/den, c̄ 17,8 bp/den ⇒ potřeba ≥ 53,3; NW t 2,11 | ≥ 3·c̄ ∧ t ≥ 2 | ✖ |
| G0R | resid hrubě +11,2 bp, t 1,89; primary − base_r1 (×1) +23,4 bp | > 0 ∧ t ≥ 2 ∧ ≥ 5 bp | ✖ (t) |
| G1 data | CHECKSUM vše, CB chyby 0 %, NO_FILL 10/9 140 = 0,11 %, forced/unresolved 9 = 0,10 %, fallback fundingu 33 = 0,36 %, recount 0,0, dní 914 ≥ 150 | | ✔ |

## Rozhodnutí
**NO-GO** — hrubá hrana existuje popisně (≈ +12 bp/den, t ≈ 2,1, nezávislá na reverzi: β̄ ≈ 0, resid ≈ primary), ale je
≈ 4× menší, než požaduje brána 3× náklad; po nákladech ×1 je záporná. Registr **N +3 (493 → 496)**. STOP bez variant
(žádná nižší frekvence, delší horizont, maker exekuce ani jiný počet noh — vše by bylo post-hoc ladění po pohledu na ladění).
Případné obnovení jen jako nová, předem zdůvodněná hypotéza s jiným nákladovým modelem (např. nižší obrat ex ante) přes P1–P5.

## Popisně (mimo brány)
- Medián p (celoplošná USD vs USDT složka) po rocích: 2020 +7,2 bp, 2021 +5,8, 2022 −0,9, 2023 +2,8, 2024 −0,5, 2025 +0,5,
  2026 −5,9 bp. Stale (bez 6h svíčky 18:00) mince-dny: 2020–2022 jen 1, 2023–2026 144; mismatch 0,2–0,4 %.
- Omezení dle PROTOCOL §8 (23 bp RT předpoklad, univerzum z dnešního API, benchmark o 5 min posunutý).
