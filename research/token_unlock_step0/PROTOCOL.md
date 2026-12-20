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

## DODATEK 1 (2026-12-14 ~04:30Z, autopilot běh #227; před RUN_REQUEST, před jakýmkoli stažením dat; brány B1–B3 beze změny)
Kód a workflow zmrazeny hashi v `FROZEN.sha256` (ověřuje workflow `sha256sum -c` před během):
`fetch_step0.py` 7769d72c…1eee3d, `tests/test_token_unlock_step0.py` e8e414c2…bf814e, workflow f479a73b…c852998.
Upřesnění implementace (rozhodnuto před daty, ve sporných bodech přísnější/fail-closed varianta):
1. S1 = `api.llama.fi/emissions` (seznam) + `/emission/{slug(name)}`; události = `metadata.events` s `unlockType == cliff`
   (chybí-li pole, bodová událost = cliff); více cliffů téhož dne sečteno. Oběžná zásoba k D = Σ kumulativního `unlocked`
   sekcí `documentedData` (jinak `rawData`) k poslednímu bodu **< D 00:00Z** (proxy dle S1, ne CoinGecko).
   Ticker jen z DefiLlama `/protocols` a `/v2/chains` (název/slug/gecko_id) — žádné ceny se nečtou.
2. Filtr S3 pro B1 = existence adresáře `{SYM}USDT` nebo `1000{SYM}USDT` v `data/futures/um/monthly/klines/`;
   B3 = všechny měsíční 1d soubory pokrývající D−8 … D+2 jsou ve výpisu a SHA-256 zipu = `.CHECKSUM` (zip se nerozbaluje).
   Události s D+2 v 12/2026 (měsíc ještě nepublikován) počítá B3 jako neúplné.
3. B2 shoda snímku = (datum D ± 1 den v textové podobě nebo unix s/ms, s hranicí číslic) ∧ (počet tokenů ± 25 %,
   roky 1900–2100 se nepočítají, NEBO % oběžné ± 25 % jen s explicitním znakem %). Trackery v pořadí token.unlocks.app,
   tokenomist.ai, cryptorank.io/price/{s}/vesting, defillama.com/unlocks/{s}; slugy name/gecko_id/ticker; CDX posledních 3
   snímků HTTP 200 s časem ≤ D−7 23:59:59Z. Snímky renderované jen JS bez dat = neshoda (fail closed ⇒ spíš INCONCLUSIVE).
4. Technická chyba (neznámé schéma S1, 0 cliff událostí z parseru, prázdný S3 výpis) = výjimka, **ne verdikt**;
   oprava kódu = DODATEK 2 s novým hashem a novým RUN_REQUEST.

## DODATEK 1b (2026-12-20 ~15:45Z, dialog Claude; PŘED jakýmkoli stažením S2 — B2 nikdy neběžela; bez dat, bez sítě, N +0)
Podnět: nezávislá kontrola **Dot DOT-Q129** (issue #125, komentář 7889372478, 12-20 15:28Z) — dvě oprávněné výtky k B2;
obě zpřísňují bránu (fail closed), B1/B3 a prahy beze změny.
1. **Jedna událost:** shoda B2 vyžaduje datum D ± 1 den A velikost v **témže záznamu** události (řádek, `<tr>`, `<li>`,
   JSON objekt; `segments()`), který **neobsahuje žádné jiné datum** mimo D ± 1 (`date_occurrences()`; d/m vs m/d se
   bere jako shoda, je-li aspoň jeden výklad v toleranci). Datum a objem ze dvou událostí se nespojují
   (regrese Dot: 20. 8. = 100 mil., 10. 9. = 200 mil.; dotaz 20. 8. na 200 mil. ⇒ zamítnuto).
2. **Čas snímku přísně před vstupem:** vstup kroku 1 = open D−7 00:00Z ⇒ přípustný snímek ≤ **D−8 23:59:59Z**
   (`pit_cutoff()`, CDX `to`; dřív ≤ D−7 23:59:59Z — polední snímek D−7 by prošel). Čas se ověřuje z **konečné URL po
   přesměrování** Wayback (`snapshot_ts_ok()`); pozdější nebo nečitelný čas ⇒ neshoda. Do `pit_sample.csv.ts` jde skutečný čas.
3. GH Archive / git historie smí datovat jen konkrétní ref/commit; údaj ze souboru bez vazby na jeho historický obsah
   v daném commitu není PIT důkaz (platí pro budoucí DODATEK 2 / C2b).
Testy: +7 regresí (dvě události na řádku/v `<li>`/v tabulce/v JSON poli, % napříč událostmi, d/m nejednoznačnost,
polední a půlnoční snímek D−7, přesměrování na pozdější snímek, URL bez času) — před opravou 7 failed, po ní
`pytest tests/test_token_unlock_step0.py tests/test_token_unlock_pit_check.py` **44 passed**. Nové hashe v `FROZEN.sha256`:
`fetch_step0.py` edf81f8a…1d9fe3, test 71a6b2df…befe6, workflow beze změny. S1 zůstává placený (402) ⇒ bez RUN_REQUEST;
pravidlo `S1_FREE_AGAIN ⇒ RUN_REQUEST` se týká už tohoto opraveného kódu.
