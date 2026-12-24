# NÁHLED (průběžně, ne verdikt) stropu 2027-01-01 — stav k 2026-12-24

**Průběžně: CAP_FAIL** — řádků 45 (CHECK 4, GATE 25, INFRA 5, TEST 11); TEST 11: FAIL 1, INCONCLUSIVE 2, INVALID_RUN 1, NO-GO 7

## Výkonnostní testy (jen třída TEST se počítá)

| ID | Datum | Položka | Verdikt | Commity |
|---|---|---|---|---|
| C02 | 2026-12-05 | G1 ONE-SHOT Top Risk Radar V1 (pokles XRP ≥ 20 %/14 d), BSS +0,044, CI95 obsahuje 0 | INCONCLUSIVE | f87ee9b 34208a7 |
| C04 | 2026-12-06 | RSI2_PULLBACK_NO_SMA200 (×2 −5,2 %) | FAIL | d88dd1c |
| C06 | 2026-12-09 | COMBINED_BEST_SIGNALS_V1 replay do 2026-12-01 (2 legy, −209,89 ×1) | INCONCLUSIVE | f1994d8 |
| C10 | 2026-12-14 | #112 XRP_VOLATILITY_HARVEST_V1, 0/16 variant (G4, G7 DSR ≤ 0,185) | NO-GO | eae41a3 18973f0 |
| C16 | 2026-12-15 | PM-UPDOWN-PAIR DODATEK 2 okno E — integrita verze | INVALID_RUN | 95ac572 5cf8f55 |
| C18 | 2026-12-16 | XS_INTRADAY_SEASONALITY_4H — G0 hrubě/náklad 0,25 | NO-GO | b12bf8e c9e0a99 |
| C19 | 2026-12-16 | XS_SIZE_LIQUIDITY_1D — G0 hrubě/náklad 0,15 | NO-GO | 89ca955 6f8b004 |
| C22 | 2026-12-18 | XS_ABNORMAL_VOLUME_1D — G0 hrubě 3,4 bp/den | NO-GO | 58e9e06 dddf394 |
| C25 | 2026-12-18 | XS_TAKER_FLOW_IMBALANCE_1D — G0 PASS, validace/holdout ×2 záporné | NO-GO | 6a3070f c022bb2 |
| C32 | 2026-12-21 | NEW3 A CADENCE_5M_1D backtest — G0 hrubě +14,7 bp/den, t 1,13; čistý ×1 −8,6 bp/den | NO-GO | 6955aeb 4088212 |
| C41 | 2026-12-23 | USDT_TRON_FLOW_1D backtest — G0 E −13,3 bp/den (t −0,89) vs práh +54 bp | NO-GO | 2cc4398 8815aea |

## Další krok (§3 listu, beze změny)

- Navrhnout útlum dle §4 listu (1 běh/den, read-only provoz, bez nového lovu); NIC neprovádět bez výslovného potvrzení vlastníka.

## NOTIFIKACE (text pro vlastníka) — před termínem NEODESÍLAT

Strop 2027-01-01: CAP_FAIL — žádná strategie neprošla zmrazeným OOS testem s hranou ≥ 3× náklad (11 výkonnostních testů, 0 PASS_3X). Navrhuji útlum na levný PAPER monitoring (1 běh/den, bez nového lovu); provedu jen po tvém výslovném ano. PAPER boti beze změny.

