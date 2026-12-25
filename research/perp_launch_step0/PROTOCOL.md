# PERP_LAUNCH_SHORT_RELIEF_1D — krok 0 (jen datový/power audit) — protokol zmrazen PŘED daty (2026-12-26, autopilot běh #297)

Výhradně PAPER výzkum dle `automation/RESEARCH_FRAMEWORK.md`. Krok 0 nestahuje ceny k výnosům, nepočítá PnL ani signál;
čte jen data spotového listingu (první den s objemem > 0) a příznak objemu > 0 spotu den před spuštěním perpu. N +0.

## Hypotéza a mechanismus (HUNT-DAILY desk 12-26, P2)
- Spuštění USDT-M perpetual na Binance pro minci, která se už ≥ 30 dní obchoduje na Binance spotu, poprvé umožní levný
  short velkému okruhu účastníků. Miller (1977): při omezeném shortu a rozdílných názorech cena odráží optimisty; uvolnění
  omezení ⇒ pokles ceny. Doklad z kryptotrhu: zavedení BTC futures CME 12/2017 a následný obrat (Hale, Krishnamurthy,
  Kudlyak, Shultz 2018, FRBSF Economic Letter 2018-15). Testovatelná předpověď: perp i spot klesají v prvních ~24 h po
  spuštění perpu víc než trh (BTC) a víc, než odpovídá nákladům.
- Plánovaný obchod (jen pro informaci, zmrazí se až v kroku 1, pokud krok 0 projde): short nového perpu za open svíčky
  L + 60 min, výstup za open L + 25 h, náklady 0,095 % + 0,02 % na stranu ×1/×2/×3, skutečný funding, placebo short BTC
  se stejným rozvrhem, B&H BTC; jedna varianta, bez mřížky.

## Odlišnost od registru (P4)
- A1 NEW_LISTING_DRIFT_SHORT (PR #39, zamítnuto): short perpů za open L + 30/60 dní, držení 60–150 dní; mechanismus
  přecenění nových mincí. Zde: okno L + 1 h … L + 25 h (bez časového překryvu s A1), jen mince se spotem ≥ 30 d (ne nové
  mince), mechanismus uvolnění shortu. Příbuznost (listingová rodina) přiznána.
- A5 SPOT_LISTING_DRIFT_SHORT (PR #43, DATA NO-GO): opačné pořadí (spot po perpu). UPBIT_KRW_LISTING_SHOCK (PR #155):
  jiná burza a jiný mechanismus (poptávka). Ostatní registr: 0 shod pro „spuštění derivátu na existující minci“.

## Data (veřejná, bez klíčů; stahuje GitHub Actions)
- Perpy: `research/new_listing_inventory/listings.csv` z PR #38 (`1bba7928`, SHA-256 `c3489dbb…9f698c80`), řádky
  `reused_ticker = False`. Čas spuštění L = `first_trade_utc` (první 1m svíčka s objemem; Binance spuštění předem oznamuje,
  takže L samo není look-ahead). Okno: `2020-02-01 ≤ first_day ≤ 2026-09-30` (perpy spuštěné před začátkem archivu
  2020-01 vyřazeny).
- Spot: S3 výpis `data/spot/monthly/klines/` Binance Vision; mapování perp → spot jako A5 (`spot_symbol_for`: přesná shoda,
  jinak bez prefixu `1000000`, `1000`, `1M`). S = první den s objemem > 0 v nejstarších (max 3) měsíčních 1d archivech.
  Spot aktivní při spuštění: objem > 0 ve spot 1d svíčce dne L − 1 (měsíční archiv měsíce L − 1). SHA-256 + `.CHECKSUM`
  každého archivu do `data_source.json`.

## Událost
Perp P je událost, pokud: S ≤ first_day − 30 d (spot ≥ 30 dní před perpem) ∧ spot objem > 0 v den first_day − 1.
Indexy a mince bez spotu (BTCDOM, DEFI, …) nemají spotový symbol ⇒ nejsou událostí.

## Brány (zmrazené; bez ladění po zobrazení počtů)
- **N_eff = počet různých UTC dní spuštění** (události téhož dne sdílejí tržní šok ⇒ jedna nezávislá epizoda).
  Vývoj = first_day < 2025-01-01, holdout = 2025-01-01 … 2026-09-30.
- **P1:** N_eff vývoj ≥ 300 ∧ N_eff holdout ≥ 75.
- **D1:** ≥ 98 % kandidátů se spotovým symbolem má načtené S (jinak DATA_NO-GO / technický BLOCKER, ne verdikt).
- Verdikt: obojí ✔ ⇒ **GO_FREEZE_PROTOCOL** (krok 1 = výkonnostní protokol výše, zmrazit před cenami); P1 ✘ ⇒
  **POWER_NO-GO** (STOP bez variant, bez změny definice N_eff, okna 30 d ani splitu).

## Transparentnost (zapsáno před spuštěním)
Z metadat, která už jsou v repozitáři (`listings.csv`, bez cen): perpů ve vývojovém okně 376 na 308 různých dnech,
v holdoutu 503 na 252 dnech. Horní mez N_eff vývoje je tedy 308 — P1 projde jen tehdy, když spot ≥ 30 d předcházel
téměř všem perpům v různých dnech. Definice N_eff (různé dny) je konzervativní volba v souladu s pravidlem nezávislých
epizod; vědomě se nemění na počet událostí (376), aby šlo o bránu, ne o ladění.

## Výstupy
`run/events.csv` (symbol, spot, first_trade_utc, S, spot_active_prev_day, event, split), `run/step0.json` (počty, brány,
verdikt), `data_source.json`. RESULTS.md píše Claude z výstupu. Bez merge/deploy/LIVE.
