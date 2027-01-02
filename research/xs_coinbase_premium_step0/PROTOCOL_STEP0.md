# XS_COINBASE_PREMIUM_1D — krok 0 (jen datový / power / překryvový audit) — protokol zmrazen PŘED daty

2026-12-27, autopilot běh #304, HUNT-DAILY 12-27 (2/3). Výhradně PAPER dle `automation/RESEARCH_FRAMEWORK.md`. Krok 0 **nečte
žádné budoucí výnosy ani PnL**: jen dostupnost a pokrytí svíček, počty dní a průřezové korelace skóre s **minulými** výnosy. N +0.
Šablona kódu i bran: XS_KOREAN_PREMIUM_1D krok 0 (PR #175, `eb4d3731` + DODATEK 1 `2f3024e1`), Upbit nahrazen Coinbase Exchange.

## Hypotéza a mechanismus
- Coinbase je hlavní regulované spotové místo pro americký kapitál (US retail, institucionální klienti, autorizovaní účastníci
  spotových ETF). Ceny téže mince se mezi burzami odchylují a odchylky souvisí s tokem objednávek a s omezeným arbitrážním
  kapitálem, výrazněji u menších mincí (Makarov, Schoar 2020, „Trading and arbitrage in cryptocurrency markets“, JFE).
  Celoplošný rozdíl USD vs USDT se v průřezu odečte; **rozdíl prémie mezi mincemi** měří, kterou minci americký tok relativně
  víc nakupuje, než stihne arbitráž.
- Předpověď (směr zmrazen ex ante, opačný než u korejské segmentace): mince s relativně nejvyšší prémií Coinbase mají v dalších
  24 h na Binance **lepší** výnos než mince s nejnižší (poptávka z místa s pomalejší arbitráží se šíří na globální trh).
- Skóre pro den D (obě svíčky zavírají 00:00 UTC dne D+1): `p_i = ln(Coinbase close USD) − ln(Binance spot close USDT)`,
  `x_i = p_i − medián_j p_j` přes mince platné v D.
- Plán kroku 1 (jen pro informaci, zmrazí se až po GO kroku 0, před cenami): 00:05 UTC D+1 long 5 nejvyšších x / short 5
  nejnižších x na USDT-M perpech, držení 24 h, denní rebalanc z driftovaných vah, dolarově neutrální, náklady 0,095 % + 0,02 %
  na stranu ×1/×2/×3, skutečný funding, G0 hrubá hrana ≥ 3× náklad, holdout, DSR s N registru, anti-reverzní kontrola (reziduál
  vůči r1). Jedna varianta.

## Odlišnost od registru (P4)
- `cross_exchange_residual` (9276eb8, NEPROŠEL): jen XRP, obchod konvergence Coinbase–Binance (obě nohy, poplatek Coinbase 0,6 %).
  Zde průřez mnoha mincí, prémie jen jako signál, obchod jen perpy Binance.
- G1d Coinbase premium (desk 12-02, zamítnuto bez dat): celoplošná prémie BTC jako časová řada ≈ cross_exchange_residual.
  Zde průřez, celoplošná složka se odečítá mediánem.
- XS_KOREAN_PREMIUM_1D (PR #175): BLOCKER_SURVIVORSHIP (Upbit nevrací delistované trhy); jiný trh, opačný mechanismus
  (segmentace ⇒ reverze). Rodina „mezitržní prémie v průřezu“ přiznána; počítá se do N při kroku 1.
- XS OHLCV kandidáti (PR #127/#128/#135/#138/#176, …) používají jen data Binance; zde jiný trh jako zdroj signálu. Ověřuje P5.

## Data (veřejná, bez klíčů; stahuje GitHub Actions)
- Kandidáti: všechny báze spotových symbolů `*USDT` v S3 výpisu `data/spot/monthly/klines/` Binance Vision (vč. delistovaných),
  jen `[A-Z0-9]+`, bez stablecoinů/fiat a pákových tokenů (seznam v kódu, beze změny ze šablony).
- Coinbase: `api.exchange.coinbase.com/products` (dnešní trhy, `status`, `trading_disabled`) a
  `api.exchange.coinbase.com/products/<báze>-USD/candles?granularity=86400&start=&end=` po oknech 300 dní od 2026-11-30 zpět
  do 2017-12-01 pro **každou kandidátní bázi** (i když dnes není online ⇒ test survivorship). Všechna okna se dotazují i přes
  prázdná (prázdné okno ≠ konec historie); 404 v prvním okně = trh neexistuje. Quote objem = close × objem v bázi.
- Binance spot 1d měsíční archivy `SYM-1d-YYYY-MM.zip` + `.CHECKSUM` (SHA-256 ověřeno) jen pro měsíce, kdy má báze svíčky Coinbase.
- Perp dostupnost: S3 výpis `data/futures/um/monthly/klines/<P>/1d/` pro P ∈ {B, 1000B, 1000000B, 1MB}+`USDT` ⇒ měsíce s perpem.
- SHA-256 všech těl odpovědí do `run/sources.json.gz`.

## Platná mince-den (D)
Svíčka Coinbase D s quote objemem > 0, Binance spot svíčka D s quote objemem > 0, obě close > 0. **Shoda tickeru**:
`|x_i| ≤ 0,25` (jinak „mismatch“ — kolize tickeru / redenominace; vyřazeno a započteno). Medián pro x ze všech platných mincí
před filtrem mismatch, pak se mismatch vyřadí (jednorázově). **Obchodovatelná** = platná ∧ perp v měsíci D.

## Brány (zmrazené; první selhání rozhoduje v tomto pořadí, bez ladění)
- **A1 přístup:** `/products` HTTP 200 ∧ ≥ 100 bází s USD trhem `status=online` a bez `trading_disabled`, jinak **BLOCKER_ACCESS**.
- **D2 survivorship:** S_del = počet bází, které dnes nejsou online v USD, ale vrátily ≥ 30 svíček s poslední ≤ 2026-10-31.
  S_del ≥ 5 ⇒ historie delistovaných trhů je dostupná; jinak **BLOCKER_SURVIVORSHIP**.
- **D3 shoda:** podíl mismatch mezi platnými mince-dny ≤ 5 %, jinak **DATA_NO-GO**.
- **P1 power:** N_eff = počet dní s ≥ 15 obchodovatelnými mincemi. Vývoj 2018-01-01 … 2024-12-31 ≥ 300, holdout
  2025-01-01 … 2026-11-30 ≥ 75, jinak **POWER_NO-GO**.
- **P5 překryv:** v každém N_eff dni vývoje Spearman ρ mezi x a minulým výnosem Binance r1 = ln(C_D/C_{D−1}) a
  r5 = ln(C_D/C_{D−5}) (den s < 10 páry bez ρ). |průměr ρ| < 0,5 pro obě, jinak **OVERLAP_NO-GO** (signál ≈ zastaralá cena /
  reverze, rodina zamítnutá).
- Vše ✔ ⇒ **GO_FREEZE_PROTOCOL** (krok 1 výše, zmrazit před budoucími výnosy). Jinak STOP bez variant (žádná změna prahu 0,25,
  počtu 15, splitu, směru ani okna).
- **Poučení D1 z PR #187 (popisně, mimo brány):** `coverage_by_year` (dny s ≥ 1 platnou mincí, dny N_eff, Σ mince-dní po rocích)
  a první/poslední svíčka každé báze v `coins.csv`; RESULTS ověří, že pokrytí neodpovídá retenci zdroje (prázdný začátek ≠ úplná data).

## Výstupy
`run/coins.csv`, `run/daily.csv` (datum, n_valid, n_mismatch, n_tradable, ρ r1, ρ r5, split; žádné budoucí výnosy),
`run/step0.json`, `run/sources.json.gz`; nezávislý přepočet bran z CSV (`recount`). RESULTS.md píše Claude. Bez merge/deploy/LIVE.
