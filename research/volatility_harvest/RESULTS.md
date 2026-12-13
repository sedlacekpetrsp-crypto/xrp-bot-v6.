# XRP_VOLATILITY_HARVEST_V1 (#112) — VÝSLEDEK: **NO-GO** (PAPER výzkum, 2026-12-14)

- Protokol FROZEN `eae41a3` (před daty), RUN_REQUEST `4b90b27`, GitHub Actions run **49176694170** (success; offline testy
  20 passed, `sha256sum -c FROZEN.sha256` OK, všech 304 zipů ověřeno proti Binance `.CHECKSUM`).
- Artefakt `volatility-harvest-run` id 16701569265, 361 587 B, digest `sha256:51521b6e69a0…4bc4747`
  (obsahuje `data_source.json` s SHA-256 všech zipů, `results.json`, `trades.csv`). Shell autopilota artefakty
  stáhnout nemůže (blob úložiště mimo allowlist) ⇒ níže je doslovný výpis z logu běhu; artefakt na GitHubu 90 dní.
- Data: XRP/BTC/HBAR 2 313 dní 2020-08-01…2026-11-30, SOL 2 303 dní od 2020-08-11 ⇒ G1 OK (0 mezer/duplicit).
- Nezávislý přepočet z ledgeru obchodů vs jádro: max chyba 1,8e-16 (bod 11 OK).

## Tabulka (náklady ×2 = fee 0,19 % + skluz 0,04 % na nohu, pokud neuvedeno ×3; Δlog = ln(likv. strategie / likv. B&H koše))

Verdikt: **NO-GO**; G1 OK; společný start 2020-08-11; replay max chyba 1.82e-16; α 0.00313; N(DSR) 466
| pár | pravidlo | Δlog val | Δlog hold | Δlog val ×3 | Δlog hold ×3 | Δ USDT v+h | náklad rebal | boot dolní | DSR | roky>0 | G2 G3 G4 G5 G6 G7 |
| XRP/BTC | daily | +0.0361 | +0.0247 | +0.0308 | +0.0186 | +1158.6 | 286.6 | -1.25e-04 | 0.023 | 5/6 | ✔ ✔ ✘ ✘ ✔ ✘ |
| XRP/BTC | band3 | +0.0557 | +0.0463 | +0.0537 | +0.0443 | +1852.0 | 114.5 | -8.46e-05 | 0.036 | 6/6 | ✔ ✔ ✘ ✔ ✔ ✘ |
| XRP/BTC | band5 | +0.0543 | +0.0314 | +0.0528 | +0.0304 | +1728.4 | 80.0 | -9.23e-05 | 0.039 | 5/6 | ✔ ✔ ✘ ✘ ✔ ✘ |
| XRP/BTC | band10 | +0.0573 | +0.0081 | +0.0565 | +0.0078 | +1687.0 | 39.4 | -9.44e-05 | 0.045 | 4/6 | ✔ ✔ ✘ ✘ ✔ ✘ |
| XRP/SOL | daily | +0.0407 | +0.0362 | +0.0341 | +0.0294 | +1239.0 | 329.1 | -1.55e-04 | 0.022 | 3/6 | ✔ ✔ ✘ ✔ ✘ ✘ |
| XRP/SOL | band3 | +0.0516 | +0.0375 | +0.0490 | +0.0360 | +1540.6 | 123.7 | -1.49e-04 | 0.028 | 3/6 | ✔ ✔ ✘ ✔ ✘ ✘ |
| XRP/SOL | band5 | +0.0581 | +0.0352 | +0.0562 | +0.0344 | +1710.9 | 94.8 | -1.35e-04 | 0.033 | 2/6 | ✔ ✔ ✘ ✔ ✘ ✘ |
| XRP/SOL | band10 | +0.0389 | +0.0264 | +0.0381 | +0.0262 | +1147.3 | 42.9 | -1.47e-04 | 0.025 | 2/6 | ✔ ✔ ✘ ✔ ✘ ✘ |
| XRP/HBAR | daily | +0.1332 | -0.0299 | +0.1264 | -0.0371 | +4524.6 | 314.7 | -1.72e-04 | 0.156 | 4/6 | ✘ ✔ ✘ ✘ ✔ ✘ |
| XRP/HBAR | band3 | +0.1151 | -0.0179 | +0.1126 | -0.0199 | +3898.6 | 127.9 | -1.76e-04 | 0.110 | 4/6 | ✘ ✔ ✘ ✘ ✔ ✘ |
| XRP/HBAR | band5 | +0.1404 | -0.0000 | +0.1383 | -0.0018 | +4884.4 | 87.5 | -1.37e-04 | 0.185 | 4/6 | ✘ ✔ ✘ ✔ ✔ ✘ |
| XRP/HBAR | band10 | +0.0938 | -0.0460 | +0.0928 | -0.0465 | +3041.6 | 31.6 | -2.14e-04 | 0.089 | 3/6 | ✘ ✔ ✘ ✘ ✘ ✘ |
| XRP/USDT | daily | -0.0970 | +0.0446 | -0.0993 | +0.0391 | -1688.5 | 175.6 | -5.94e-04 | 0.001 | 3/6 | ✘ ✘ ✘ ✔ ✘ ✘ |
| XRP/USDT | band3 | -0.0874 | +0.0442 | -0.0878 | +0.0421 | -1499.8 | 63.7 | -5.56e-04 | 0.001 | 3/6 | ✘ ✘ ✘ ✔ ✘ ✘ |
| XRP/USDT | band5 | -0.0822 | +0.0544 | -0.0823 | +0.0527 | -1318.9 | 47.6 | -5.49e-04 | 0.001 | 3/6 | ✘ ✘ ✘ ✔ ✘ ✘ |
| XRP/USDT | band10 | -0.0728 | +0.0474 | -0.0727 | +0.0463 | -1182.4 | 28.4 | -4.31e-04 | 0.001 | 4/6 | ✘ ✘ ✘ ✔ ✔ ✘ |

## Závěr
- **Žádný z 16 kandidátů nesplnil G1–G7 ⇒ NO-GO, STOP, žádná integrace, žádné další varianty** (N +16).
- Rozhodly statistické brány: G4 (bootstrap dolní mez α = 0,05/16) záporná u všech 16; G7 DSR ≤ 0,185 (práh 0,95).
- Popisně (ne důkaz): XRP/BTC a XRP/SOL mají kladný přírůstek ve validaci i holdoutu i při ×3 a překonávají
  3× náklady rebalance (G2+G3 ✔); XRP/BTC band3 navíc G5 a G6 (6/6 let). Velikost ≈ +2,5…+5,6 % log za segment
  je ale v šumu denního rozdílu (bootstrap) — konzistentní s apriorní prémií ½·w(1−w)·Var(r_A−r_B), ne s
  využitelnou hranou. XRP/HBAR: holdout ≤ 0; XRP/USDT: validace 2024 výrazně záporná (trend XRP).
- Shoda s předchůdcem PR #18 (REBALANCE_BAND_5PP_BTC_ETH, ZAMÍTNUTO): rebalance přidává jen jednotky % k B&H.
- Holdout 2025–26 byl REUSED; i kdyby G4/G7 prošly, cesta by byla jen forward PAPER ≥ 60 dní.
- Oponentura (Q108a ChatGPT, Q108b Dot) asynchronně: kontrola implementace bran a výpočtu; připomínka měnící
  metodiku ⇒ DODATEK + nový běh, ne úprava tohoto verdiktu.
