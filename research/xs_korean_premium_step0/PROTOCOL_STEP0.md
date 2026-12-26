# XS_KOREAN_PREMIUM_1D — krok 0 (jen datový / power / překryvový audit) — protokol zmrazen PŘED daty

2026-12-26, autopilot běh #298, HUNT-DAILY 12-26 (2/3). Výhradně PAPER dle `automation/RESEARCH_FRAMEWORK.md`. Krok 0 **nečte
žádné budoucí výnosy ani PnL**: jen dostupnost a pokrytí svíček, počty dní a průřezové korelace skóre s **minulými** výnosy. N +0.

## Hypotéza a mechanismus
- Korejský spotový trh (Upbit KRW) je od globálního trhu oddělen kapitálovými kontrolami (Choi, Lehar, Stauffer: „Bitcoin
  Microstructure and the Kimchi Premium“). Celoplošná prémie je dána kurzem a omezením arbitráže; **rozdíl prémie mezi mincemi**
  v témže okamžiku ale kurz neobsahuje (USD/KRW i USDT/KRW se v průřezu odečtou) a měří, o kterou minci je místní retail
  relativně přeplněný. Předpověď: mince s relativně nejvyšší prémií mají v dalších dnech na globálním trhu (Binance) horší
  výnos než mince s nejnižší (návrat přeplněné poptávky, omezená arbitráž se postupně uvolní). Směr zmrazen ex ante.
- Skóre pro den D (obě svíčky zavírají 00:00 UTC dne D+1): `p_i = ln(Upbit close KRW) − ln(Binance spot close USDT)`,
  `x_i = p_i − medián_j p_j` přes mince platné v D.
- Plán kroku 1 (jen pro informaci, zmrazí se až po GO kroku 0, před cenami): 00:05 UTC D+1 short 5 nejvyšších x / long 5
  nejnižších x na USDT-M perpech, držení 7 dní v 7 překrývajících se podílech (snížení obratu), dolarově neutrální, náklady
  0,095 % + 0,02 % na stranu ×1/×2/×3, skutečný funding, G0 hrubá hrana ≥ 3× náklad, holdout, DSR s N registru. Jedna varianta.

## Odlišnost od registru (P4)
- G3d XRP_KOREAN_PREMIUM_EUPHORIA (PR #120): časová řada jen XRP, celoplošná prémie s kurzem; POWER_NO-GO (238 epizod).
  Zde průřez mnoha mincí, kurz se ruší, denní pozorování. Rodina „korejská segmentace“ přiznána.
- UPBIT_KRW_LISTING_SHOCK (PR #155): událost listingu, BLOCKER_ACCESS oznámení; zde žádné oznámení, jen svíčky.
- XS OHLCV kandidáti (PR #127/#128/#135/#138, …) používají jen data Binance; zde jiný trh jako zdroj signálu. Ověřuje P5.

## Data (veřejná, bez klíčů; stahuje GitHub Actions)
- Kandidáti: všechny báze spotových symbolů `*USDT` v S3 výpisu `data/spot/monthly/klines/` Binance Vision (vč. delistovaných),
  bez stablecoinů/fiat (`USDC BUSD TUSD USDP PAX FDUSD DAI EUR GBP AUD TRY BRL USDE EURI AEUR UST USTC`… viz kód) a pákových
  tokenů (`UP`/`DOWN`/`BULL`/`BEAR` sufix).
- Upbit: `api.upbit.com/v1/market/all` (dnešní trhy) a `api.upbit.com/v1/candles/days?market=KRW-<báze>` stránkovaně
  (`count=200`, `to=`) zpět do 2017-10-01 pro **každou kandidátní bázi** (i když dnes na Upbitu není ⇒ test survivorship).
- Binance spot 1d měsíční archivy `SYM-1d-YYYY-MM.zip` + `.CHECKSUM` (SHA-256 ověřeno) jen pro měsíce, kdy má báze Upbit svíčky.
- Perp dostupnost: S3 výpis `data/futures/um/monthly/klines/<P>/1d/` pro P ∈ {B, 1000B, 1000000B, 1MB}+`USDT` ⇒ měsíce s perpem.
- SHA-256 všech těl odpovědí do `run/sources.json.gz`.

## Platná mince-den (D)
Upbit svíčka D s `candle_acc_trade_price > 0`, Binance spot svíčka D s quote objemem > 0, obě close > 0. **Shoda tickeru**:
`|x_i| ≤ 0,25` (jinak „mismatch“ — kolize tickeru / redenominace; vyřazeno a započteno). Medián pro x se počítá ze všech
platných mincí před filtrem mismatch, pak se mismatch vyřadí (jednorázově, bez iterace). **Obchodovatelná** = platná ∧ perp
v měsíci D.

## Brány (zmrazené; první selhání rozhoduje v tomto pořadí, bez ladění)
- **A1 přístup:** `market/all` HTTP 200 ∧ ≥ 100 trhů KRW, jinak **BLOCKER_ACCESS**.
- **D2 survivorship:** S_del = počet bází, které dnes nejsou v `market/all`, ale vrátily ≥ 30 svíček s poslední ≤ 2026-10-31.
  S_del ≥ 5 ⇒ historie delistovaných trhů je dostupná; jinak **BLOCKER_SURVIVORSHIP** (výčet z dnešních trhů = survivorship).
- **D3 shoda:** podíl mismatch mezi platnými mince-dny ≤ 5 %, jinak **DATA_NO-GO**.
- **P1 power:** N_eff = počet dní s ≥ 15 obchodovatelnými mincemi. Vývoj 2018-01-01 … 2024-12-31 ≥ 300, holdout
  2025-01-01 … 2026-11-30 ≥ 75, jinak **POWER_NO-GO**.
- **P5 překryv:** v každém N_eff dni vývoje Spearman ρ mezi x a minulým výnosem Binance r1 = ln(C_D/C_{D−1}) a
  r5 = ln(C_D/C_{D−5}) (mince bez minulé svíčky z ρ vypadnou; den s < 10 páry bez ρ). |průměr ρ| < 0,5 pro obě, jinak
  **OVERLAP_NO-GO** (signál ≈ reverze, rodina zamítnutá).
- Vše ✔ ⇒ **GO_FREEZE_PROTOCOL** (krok 1 výše, zmrazit před budoucími výnosy). Jinak STOP bez variant (žádná změna prahu
  0,25, počtu 15, splitu ani směru).

## Výstupy
`run/coins.csv`, `run/daily.csv` (datum, n_valid, n_mismatch, n_tradable, ρ r1, ρ r5, split; žádné budoucí výnosy),
`run/step0.json`, `run/sources.json.gz`; nezávislý přepočet bran z CSV (`recount`). RESULTS.md píše Claude. Bez merge/deploy/LIVE.

## DODATEK 1 (2026-12-26 ~03:40Z, po technickém selhání runu 51888274200 — INVALID_RUN, žádný výstup bran)
Run 51888274200 spadl v kroku stahování Upbitu na `UnicodeEncodeError`: S3 výpis Binance obsahuje spotový symbol s ne-ASCII
bází, kterou nelze vložit do URL. Oprava čistě technická: kandidátní báze musí odpovídat `[A-Z0-9]+` (kódy trhů Upbitu jsou
ASCII, takže taková báze nemůže mít KRW protějšek — výčet ani brány se tím nemění). Výstup runu 51888274200 neexistuje (spadl
před výpočtem bran); viděny jen průběžné počty stažených bází, žádné počty dní, ρ ani ceny. Prahy, split, směr beze změny.
