# SNAPSHOT_GOVERNANCE_VALUE_ACCRUAL — krok 0 (datový/power audit) — FROZEN 2026-12-25 před stažením dat

Stav: **FROZEN** (tento soubor + `step0.py` se zmrazují commitem PŘED prvním RUN_REQUEST; hash commitu je v `RUN_REQUEST`).
Zadání převzato beze změny z `reports/hunt-desk-20261224b.md` (běh #290, `1e5165bf`), zde jen upřesněno do strojové podoby.
Krok 0 = **jen počty událostí a pokrytí polí**. Žádné ceny po události, žádné výnosy, žádné PnL. N +0 (nejde o test hrany).

## Hypotéza (pro kontext, netestuje se zde)
Schválený off-chain návrh DAO, který mění tok hodnoty k tokenu (buyback / burn / fee switch / revenue share / snížení emisí),
se do ceny tokenu promítá pomalu (omezená pozornost) ⇒ kladný drift 24 h po `end`. Výsledek hlasování je veřejný přesně v `end`.

## Zdroj
- `https://hub.snapshot.org/graphql` (bezplatné, bez klíče). Návrhy `state = "closed"`, `end` ∈ [2021-01-01 00:00Z, 2026-12-01 00:00Z).
- Skenování: `orderBy: "end", orderDirection: asc`, kurzor `end_gte`, stránka 1000, deduplikace podle `id`.
- Binance Vision: existence `https://data.binance.vision/data/spot/daily/klines/{SYM}USDT/1d/{SYM}USDT-1d-{YYYY-MM-DD}.zip`
  (HTTP HEAD 200 = pár existoval a obchodoval v den `end`). Nic se nestahuje kromě hlaviček.

## Definice události (ex ante, nemění se)
1. Regex na `title`, case-insensitive (Python `re.I`):
   `buyback|buy-back|burn|fee switch|revenue shar|fee shar|emission(s)? (cut|reduc)|reduce emission`
2. `type` ∈ {`single-choice`, `basic`} a `scores_total > 0` a `scores[0] / scores_total > 0.5`
   (vítězí první volba s nadpoloviční většinou celkové hlasovací síly; u `basic` je první volba „For“).
3. Mapování prostor → symbol: **jediný** neprázdný `strategies[].params.symbol` návrhu po normalizaci
   (velká písmena, odstranění prefixů/sufixů `v`, `x`, `s`, `ve` se **NEPROVÁDÍ**; jen `strip()` + `upper()`). Více různých
   symbolů nebo žádný ⇒ `UNKNOWN` (nedoplňuje se ručně). Symboly `USDT`, `USDC`, `DAI`, `BUSD`, `ETH`, `WETH`, `BTC`, `WBTC`
   ⇒ `UNKNOWN` (neodpovídají tokenu prostoru).
4. Univerzum PIT: `{SYM}USDT` má denní klines v Binance Vision v UTC den `end` (HEAD 200). Jinak mimo univerzum.
5. Deduplikace: 1 událost na symbol za 7 dní (první podle `end`; okno od poslední ponechané události).
6. Split: vývoj = `end` < 2025-01-01 00:00Z, holdout = zbytek.

## Metriky a brány
- `N_eff` = počet událostí po kroku 5 (vývoj / holdout). Popisně navíc: počet různých UTC dní, podíl `space.verified`,
  top-10 symbolů dle počtu, rozpad podle klíčového slova.
- **Brána síly:** `N_eff ≥ 300` vývoj **a** `≥ 75` holdout.
- **Brána PIT polí:** ≥ 95 % událostí (po kroku 5) má neprázdné `created`, `end` a `ipfs` (CID) a `created < end`.
- Verdikt: obě brány ✔ ⇒ `GO_FREEZE_PROTOCOL` (další krok = zmrazit výkonnostní protokol, teprve pak ceny);
  síla ✘ ⇒ `POWER_NO-GO`; PIT pole ✘ ⇒ `DATA_NO-GO`; sken nedokončen / hub nedostupný ⇒ `BLOCKER_ACCESS`.
- **Bez ladění:** regex, pravidlo většiny, mapování ani okno se po zobrazení počtů nemění. Žádná druhá varianta.

## Omezení (známá předem)
- Spam prostory mohou nést symbol skutečného tokenu ⇒ počty jsou horní odhad; podíl `space.verified` se jen hlásí.
- `scores` u starých návrhů mohou být přepočtené (`scores_state`); hlásí se podíl `final`.
- `strategies[].params.symbol` je deklarace autora prostoru, ne ověřené mapování kontraktu.
