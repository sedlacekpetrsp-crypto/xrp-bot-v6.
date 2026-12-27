# PERP_LAUNCH_SHORT_RELIEF_1D — krok 0: výsledek = **POWER_NO-GO** (2026-12-25 ~23:10Z, autopilot běh #297)

Protokol FROZEN `ecbaf08e` (před daty) → RUN_REQUEST `1b098372` → Actions **51861955541** (success; 7 offline testů PASS)
→ výstup `441ca483` (`run/step0.json`, `run/events.csv`, `run/data_source.json.gz`). Bez cen k výnosům, bez PnL. **N +0.**

| Položka | Hodnota |
|---|---|
| Perpy v okně 2020-02 … 2026-09 (`reused_ticker = False`) | 879 |
| se spotovým symbolem na Binance | 463 (416 bez spotu: indexy, mince jen na futures) |
| D1 načtené S | 462/463 = 99,78 % ✔ (≥ 98 %) |
| Checksumy spot archivů | 0 neshod, 0 chybějících |
| Události (spot ≥ 30 d před perpem a aktivní den před) | **vývoj 192 / holdout 13** (2020 41, 2021 40, 2022 14, 2023 59, 2024 38, 2025 13) |
| **N_eff (různé dny spuštění)** | **vývoj 179 / holdout 11** vs brána 300 / 75 ⇒ **P1 ✘** |

Nevyhovující se spotem: spot do 30 dní před perpem 180 (z toho 158 do 9 dní — Binance spouští spot a perp téměř souběžně),
spot až po perpu 78 (rodina A5).

**Verdikt: POWER_NO-GO** — STOP bez variant. Závěr je robustní vůči definici N_eff: i prostý počet událostí (192 / 13)
je hluboko pod bránou, takže konzervativní volba „různé dny“ výsledek nerozhodla. Od 2025 Binance spouští perp na
existující minci jen výjimečně (13 za 21 měsíců) ⇒ ani forward sběr nedá holdout 75 v rozumném čase.
Nemění se okno 30 d, split ani definice; žádný krok 1. Bez merge/deploy/LIVE.
