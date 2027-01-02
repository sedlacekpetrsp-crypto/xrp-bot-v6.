# USDT_TRON_FLOW_1D — výkonnostní PAPER backtest: **NO-GO na G0** (holdout neotevřen), N +3 → 485

Protokol + kód + 11 testů FROZEN `2cc4398` (2026-12-23 ~15:15 UTC) před stažením cen perpu a fundingu. RUN_REQUEST `812ddbf` →
Actions **51364904160** success → výsledky `f803d28`. Freeze check 4× OK, offline testy OK, signál reprodukován přesně dle 0c
(TRUE 617, epizody 339/102), 166 zipů Binance Vision s CHECKSUM (83 měs. 1d + 83 měs. funding; SHA v `run/sources.json.gz`),
nezávislý `recount_perf.py` = **MATCH**.

## Vývoj 2020-01-01 … 2024-12-31 (jediné vyhodnocené období)

| Ukazatel | Hodnota |
|---|---|
| platné dny / TRUE dny / epizody | 1 827 / 471 / 237 (expozice 25,8 %) |
| průměr výnosu perpu v TRUE den / všech dní | +6,7 bp / +20,0 bp |
| **E = TRUE − všechny (hrubě)** | **−13,3 bp/den** (sklon TRUE − FALSE −18,0 bp, **NW t −0,89**) |
| práh G0 = 3 × c̄ (c̄ = 11,6 bp náklad + 6,5 bp funding na TRUE den) | +54,2 bp/den |
| placebo kruhových posunů p | 0,81 |
| stacionární bootstrap 95% interval E | −43,5 … +13,7 bp |
| Σ ln(1 + čistý) ×1 / ×2 / ×3 | −0,97 / −1,52 / −2,07 (max DD ×2 85 %) |
| vždy-long hrubě / s fundingem (Σ ln) | +2,57 / +1,85 (max DD 77 %) |
| no-trade | 0 |
| DSR ×2 (N 485) | ≈ 0 |
| α vůči vždy-long (×2) | −13,5 bp/den, NW t −3,55 |
| roky E (bp): 2020 / 2021 / 2022 / 2023 / 2024 | −1,5 / −67,9 / −29,7 / +32,6 / −21,3 (kladné 1 z 5) |
| citlivost bez 16 skokových měsíců (DATA-QUALITY RISK) | E −10,8 bp, Σ ln ×2 −0,70 — stejné znaménko, závěr se nemění |

Brány: G1 PASS (0 dnů bez ceny, 0 fallback fundingu, epizody 237/102) · **G0 FAIL** (E záporné, t < 2) · G2 FAIL · G3 FAIL ·
G4 FAIL · G5 FAIL · G6–G8 neotevřeny (holdout 2025–2026 nespotřebován, řádky nezapsány).

## Verdikt

**NO-GO.** Dny po nadprůměrném přírůstku oběhu USDT na Tronu nemají vyšší, ale spíše nižší výnos BTC perpu než průměrný den
(v šumu, t −0,89); strategie prohrává s vždy-long i s hotovostí ve všech násobcích nákladů. Registr N +3 (482 → 485:
USDT_MINT_FLOW rodina + primární + citlivost). **STOP bez variant** (jiný percentil, okno, zpoždění, short, horizont, ETH, spot).
Rodina „USDT emise/oběh“: USDT_MINT_FLOW (ETH+Tron) zůstává DATA_BLOCKED; případné obnovení by bylo dalším pokusem v rodině
s tímto negativním výsledkem jako priorem.

Bez merge/deploy/LIVE; oponentura ChatGPT/Dot asynchronní (PR #154).
