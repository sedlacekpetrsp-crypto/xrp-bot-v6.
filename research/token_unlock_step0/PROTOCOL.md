# H-B TOKEN_UNLOCK_PRE_DRIFT — krok 0: datová brána (FROZEN 2026-12-14, před stažením dat; ne pokus, N +0)

Výhradně PAPER výzkum. Hlavní stopa (3) dle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“ (STATE.md) — oponentura
ChatGPT/Dot (původně Q40, dialog 0468) je asynchronní a tento krok neblokuje. Krok 0 počítá **jen dostupnost a
point-in-time (PIT) kvalitu událostí, žádné výnosy, žádné PnL** ⇒ nemůže „najít hranu“ ani ovlivnit volbu parametrů.

## Hypotéza (pro kontext, zmrazeno z dialogu 0468)
Plánované odemčení (vesting cliff) ≥ 2 % oběžné zásoby ⇒ příjemci zajišťují/prodávají předem ⇒ záporný drift.
Budoucí test (krok 1, samostatný protokol): short USDT-M perp za open D−7, výstup open D+1, funding a náklady ×1/×2/×3.

## Zdroje (veřejné, bez klíčů; stahuje jen GitHub Actions)
- S1 **DefiLlama emissions** (`api.llama.fi/emissions`, `/emission/{protocol}`): plány odemčení z vestingových smluv
  a dokumentace; obsahuje i historické události. Riziko: zpětné revize plánu (není PIT).
- S2 **Wayback Machine** (`web.archive.org` CDX API) snímky veřejných trackerů odemčení (token.unlocks.app /
  tokenomist.ai, cryptorank.io/token-unlock) — PIT důkaz, že termín a velikost byly veřejně známy **před D−7**.
- S3 **Binance Vision** USDT-M futures `exchangeInfo`-ekvivalent: existence měsíčních 1d klines perpu `{SYM}USDT`
  pokrývajících D−8 … D+2 (seznam S3 bucketu, bez cen ⇒ bez PnL).

## Definice události
Jednorázový nebo cliff unlock (ne lineární denní vesting) s velikostí ≥ 2 % oběžné zásoby dle S1 k datu D,
D v intervalu 2021-01-01 … 2026-11-30, token má Binance USDT-M perp s daty D−8 … D+2 (S3).
Více událostí téhož tokenu do 30 dnů ⇒ jen první.

## Brána kroku 0 (fail closed; všechny musí platit)
- B1 počet: ≥ 60 událostí celkem a ≥ 20 s D ≥ 2025-01-01 (po filtru S3).
- B2 PIT: náhodný vzorek 30 událostí (seed 20261214; všechny, je-li jich < 30) — u ≥ 80 % existuje snímek S2
  s časem ≤ D−7, který uvádí stejné datum (± 1 den) a velikost v rozmezí ± 25 % od S1.
- B3 úplnost: ≥ 95 % událostí z B1 má v S3 všechny potřebné měsíční soubory (CHECKSUM ověřen).
- GO ⇔ B1 ∧ B2 ∧ B3 ⇒ teprve pak protokol kroku 1 (výnosy) zmrazit samostatně před výpočtem.
  B1 nebo B3 selže ⇒ **NO-GO (data)**; B2 < 80 % ⇒ **INCONCLUSIVE (PIT)** a H-B se uzavře bez výnosového testu.

## Výstupy
`run/events.csv` (token, D, velikost % oběžné, zdroj S1), `run/pit_sample.csv` (URL snímku, timestamp, shoda),
`run/s3_coverage.csv`, `run/source.json` (SHA-256 všech stažených odpovědí), `RESULTS.md`. Žádné ceny se nečtou.

## Hygiena
Kód (`fetch_step0.py`) a workflow vzniknou v dalším commitu; hash kódu se zapíše sem jako DODATEK před `RUN_REQUEST`.
Změna brány po stažení dat = zakázána (jen DODATEK s novým během a zdůvodněním).
