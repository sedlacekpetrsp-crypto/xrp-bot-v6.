# PM-FEE-VERIFY krok 0 — protokol (ZMRAZENO před jakýmkoli dotazem na fills a před stažením z API)

Autopilot běh #181, 2026-12-06 ~11:20 UTC. Navazuje na `reports/deadline-inventory-20261206.md` §3–4 (běh #180).
Typ: **datový audit, ne výkonnostní test.** Nová hypotéza: žádná. N (pokusy o strategii): **+0**.
Read-only: Render Postgres `xrp-bot-db` (jen SELECT) + veřejné GET `gamma-api.polymarket.com` z GitHub Actions
(bez klíčů, bez objednávek). Produkční bot se nemění.

## 1. Otázka

Jakou taker sazbu `r` (vzorec `fee = C · r · p · (1 − p)`) mají trhy `{btc,eth,sol,xrp}-updown-{5m,15m}-*`
v okně protokolu PM-UPDOWN-PAIR [2026-11-26 12:06Z, 2026-12-03 12:06Z) (`ts` vypořádání 1795694760..1796299560),
a jak se tím mění poměr **hrubá hrana / poplatek** strategie `instant_pair` (inventura: 1,92 při předpokladu 0,07)?

## 2. Zjištění z kódu (před dotazy)

`polymarket_paper/collector.py` (produkce `v8-fly-layer-test`, commit `828423e`) **nepoužívá pevně 0,07**: bere
`feeSchedule.rate` z Gamma API per trh, 0,07 jen jako záložní hodnotu, když trh `feeSchedule` nemá; `feesEnabled=false` ⇒ 0.
Sazba se do `fills` neukládá (jen `shares`, `cost` na 4 desetinná místa, `shares` = 10). Inventura (#180) rekonstruovala
cenu za předpokladu 0,07 — to je třeba ověřit.

## 3. Část A — jakou sazbu bot skutečně použil (DB, identifikace přes cenový tick)

Pro každý fill `instant_pair` patřící k vypořádání v okně (dedupe jako `eval_d1.sql`): `c = cost/shares`; pro každou
kandidátní sazbu `r ∈ {0; 0,01; 0,02; 0,03; 0,04; 0,05; 0,06; 0,07}` vyřešit `p` z `c = p + r·p(1−p)`
(`p = ((1+r) − sqrt((1+r)² − 4rc)) / (2r)`, pro r = 0 `p = c`). Fill **sedí** na `r`, když `|100·p − round(100·p)| < 0,01`
(cena na ticku 0,01 s tolerancí 1e-4; zaokrouhlení `cost` dává chybu ≤ 5e-6). Výstup: počty sedících fillů per
aktivum × horizont × `r`. Pozn.: fill přes více cenových úrovní nesedí na žádné `r` (průměrná cena) — evidovat jako neidentifikovaný.

**Identifikace** segmentu: sazba `r_A` sedí na ≥ 80 % fillů segmentu a žádná jiná kandidátní sazba na > 20 %.
Jinak segment A = NEIDENTIFIKOVÁNO.

Omezení: A říká, co bot **použil** (= co vrátilo Gamma API při načtení trhu, nebo záloha 0,07). Neodliší
„API vrátilo 0,07“ od „API nevrátilo nic ⇒ záloha 0,07“. Proto část B.

## 4. Část B — co uvádí Gamma API (GitHub Actions, veřejné GET)

**Vzorek předem (deterministicky, před stažením):** z vypořádání `instant_pair` v okně vzít distinct slugy per
aktivum × horizont, seřadit lexikograficky, vzít každý k-tý od prvního s `k = ceil(n/10)` ⇒ ≤ 10 slugů na segment (≤ 80).
Seznam se uloží do `slugs_window.txt` a commitne **před** spuštěním workflow. Navíc workflow v době běhu sestaví slugy
aktuálního okna (8 trhů) pro informaci o dnešní sazbě (`slugs_current`, jen informativně, nerozhoduje).

Pro každý slug `GET https://gamma-api.polymarket.com/events?slug=<slug>`, uložit surovou odpověď, SHA-256 každé odpovědi
a souhrnný `SHA256SUMS`. Z `markets[0]` číst `feesEnabled`, `feeSchedule` (celý objekt), `closed`, případná pole s
`fee` v názvu. Max 2 pokusy na slug, pauza 0,5 s, timeout 15 s. Bez klíčů a bez dalších endpointů.

**Sazba segmentu `r_B`:** shodná hodnota `feeSchedule.rate` u ≥ 80 % stažených trhů segmentu (při `feesEnabled=false` ⇒ 0).
Pokud > 20 % trhů segmentu nemá `feeSchedule` nebo selže stažení ⇒ segment B = NEPRŮKAZNÉ.

## 5. Rozhodovací pravidlo (předem)

Poměr počítán **pooled přes celé okno** (žádný výběr segmentu): hrubá hrana `G = PnL + poplatek_použitý`, kde
poplatek_použitý = Σ (`cost − shares·p`) s `p` z identifikované `r_A` segmentu; poplatek_skutečný = Σ `shares·r_B·p(1−p)`.
`R = G / poplatek_skutečný`.

1. Některý segment A nebo B neidentifikován / NEPRŮKAZNÉ pro segmenty s > 20 % nákladu okna ⇒ **NEPRŮKAZNÉ**
   (popsat, co chybí; žádné obcházení).
2. `R < 3` ⇒ **PM-UPDOWN-PAIR k termínu 2027-01-01 NEPROŠLO** (horní mez bez latence pod 3×). Uzavřít, neopakovat.
3. `R ≥ 3` ⇒ **NE průchod**, pouze otevření cesty: DODATEK 2 (protokol nového 7denního forward okna se skutečnou
   sazbou, latencí/hloubkou dle DODATKU 1) — horní mez zůstává horní mezí. Změna bota jen po SCHVÁLENO vlastníka.
4. `r_A ≠ r_B` v některém segmentu ⇒ zaznamenat jako chybu modelu bota (nález), bez zásahu do produkce.

Popisně (nerozhoduje): R per segment, sazba aktuálních trhů, srovnání s dokumentací (0,07 vs. 0,05/0,01).

## 6. Artefakty

`PROTOCOL.md` (tento), `fee_grid.sql` (A, jen SELECT), `sample_slugs.sql` (výběr vzorku), `slugs_window.txt`,
`fetch_fees.py` + `.github/workflows/pm-fee-verify.yml` (B), `run/` (surové odpovědi, `SHA256SUMS`, `fees.json`),
`RESULTS.md`, `results.json`.
