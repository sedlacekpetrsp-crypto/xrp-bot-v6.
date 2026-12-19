# WIKI_ATTENTION_SHOCK_1D — krok 0: výsledek = **POWER_NO-GO** (bez výnosů, N +0)

Protokol FROZEN `5321cf8` před daty; runner `9004562` (7 offline testů, v CI prošly); RUN_REQUEST `32660fa`;
GitHub Actions **50245529309** success; výstup `c8246cf` (`run/step0.json`, `run/events.csv`, `run/daily_views.csv.gz`).
Ceny se nečetly (`prices_read: false`); Binance Vision jen HTTP HEAD.

| Ukazatel | Hodnota | Brána §6 |
|---|---|---|
| mince s pokrytím ≥ 95 % | 12 / 18 (ADA, SOL, DOT, LINK, 1000SHIB, AVAX < 95 % — články vznikly/přejmenovány po 2020) | ≥ 10 ✔ |
| selhání API | 0 | ≤ 3 ✔ |
| obchodovatelné události (cooldown 7 d) | 138 | — |
| **N_eff (různé dny)** | **119** (vývoj 88 / holdout 31) | ≥ 300 a holdout ≥ 75 ✘ |
| MDE 1 d (σ 4 %) | 1,03 % celkem, 2,01 % holdout | informativně ≫ 3× náklad |

**Verdikt: POWER_NO-GO** — dle §6 se backtest nespouští a práh 3×/28 d/100 se neuvolňuje (ladění po pohledu na
počty). Uzavřeno jako NO-GO power, N +0 (475).

Výhrady (nemění verdikt): výchozí titul `Binance_Coin` se dnes přesměrovává na článek **Binance** (burza), takže BNB
měří pozornost burzy, ne mince; `BNB_(cryptocurrency)` neexistuje. I se všemi 18 mincemi by N_eff 300 nebylo dosažitelné
(6 vyřazených mincí má krátkou historii; i zdvojnásobení počtu shluků ⇒ < 240).

Poučení: denní šoky pozornosti na Wikipedii jsou u velkých mincí vzácné (≈ 1–3/rok/mince) a tržně shlukované ⇒ zdroj je
použitelný nanejvýš jako filtr/doplněk, ne jako samostatný 1d signál s N_eff ≥ 300.
