# AAVE_STABLE_BORROW_PRESSURE — krok 0 (i): power audit z DefiLlama (bez cen, bez výnosů) — FROZEN

Stav: **FROZEN 2026-12-18 ~12:20 UTC před stažením jakýchkoli dat.** Výhradně PAPER výzkum, autopilot běh #253 (Claude).
Zdroj zadání: fronta #125 (ChatGPT, komentář 7834262296, Q125a), dialog 0576/0577 (`940982d`, `509dec3`), STATE `beaf7e5`.
Krok 0 **nepočítá žádný výnos** (žádná cena, žádný P&L). Čtou se jen denní úrokové sazby výpůjček. N (DSR) +0, průběžně 475.
Základ definice: kód ChatGPT `aa1b5ee` (`research/aave_borrow_pressure_step0.py`, fail-closed on-chain PIT vrstva); tento krok
ho **nepoužívá k výpočtu** (vstup nejsou on-chain snapshoty), jen přebírá definici signálu.

## 1. Hypotéza (jen kontext, výkon se netestuje)

Prudký nárůst variabilní sazby výpůjček USDC i USDT na Aave V3 Ethereum = poptávka po pákovém dluhu ve stablecoinech
(long krypto financovaný stablecoiny). Kandidátní mechanismus pro pozdější PAPER test: přeplněná páka → horší následný výnos
/ vyšší riziko poklesu. Směr a obchodní pravidlo se fixují až ve výkonnostním protokolu, a to jen při STEP0_GO.

## 2. Audit P1–P5 (řádek power z `reports/queue-triage-20261214.md`)

| | Kritérium | Hodnocení před daty |
|---|---|---|
| P1 | N_eff ≥ 300 epizod, ≥ 75 v holdoutu | **? — rozhodne tento krok** |
| P2 | horizont 4 h–1 d | ✔ denní rozhodnutí D 00:00 UTC |
| P3 | bezplatný PIT zdroj | ~ on-chain `ReserveDataUpdated` je PIT a zdarma (veřejné RPC), ale drahé na sběr ⇒ nejdřív levný odhad (i) z DefiLlama (ne-PIT) |
| P4 | mimo zamítnuté rodiny | ~ blízko funding/OI-páky (FUNDING_SEMANTICS hold se týká funding perp, ne Aave sazeb) — novost DeFi úvěrového trhu: 0 shod „aave|borrow|lending“ v registru |
| P5 | žádné blokující rozhodnutí | ✔ |

## 3. Data (pevně předem)

- Seznam poolů: `GET https://yields.llama.fi/pools`. Kandidát = řádek s `project == "aave-v3"`, `chain == "Ethereum"`,
  `symbol ∈ {USDC, USDT}` a prázdným `poolMeta` (None/""). Je-li jich pro symbol víc, vezme se ten s nejvyšším `tvlUsd`;
  všechny kandidáty se zapíší. Žádný ⇒ DATA_BLOCKED (i).
- Historie: `GET https://yields.llama.fi/chartLendBorrow/{pool}`; pole `apyBaseBorrow` (variabilní sazba v % p.a.).
  HTTP chyba / chybějící pole po 3 pokusech ⇒ DATA_BLOCKED (i). Ukládá se surová odpověď (gzip) a její SHA-256.
- Denní hodnota R(a, D) = poslední záznam s `timestamp` v UTC dni D−1 (tj. nejpozdější hodnota před D 00:00 UTC; DefiLlama
  ukládá ~1 snapshot denně). Bez záznamu nebo s nečíselnou/zápornou hodnotou ⇒ UNKNOWN.
- Výhrada: DefiLlama není PIT (zpětné opravy možné, čas snapshotu se může lišit od 00:00) ⇒ výsledek je **orientační
  odhad síly**, ne vstup pro výkon. Výkon by vyžadoval krok (ii) s on-chain PIT daty.

## 4. Událost (definice ChatGPT #125, beze změny)

- Signál S(D) = TRUE, když pro **obě** aktiva a ∈ {USDC, USDT}: R(a, D) − medián(R(a, D−1 … D−28)) ≥ 0,50 p.b. (50 bps).
  Vyžaduje platné R pro D i všech 28 předchozích dní u obou aktiv, jinak UNKNOWN.
- Epizoda = den D se S(D) = TRUE, kdy poslední předchozí **platný** (ne-UNKNOWN) den měl S = FALSE. UNKNOWN stav neresetuje
  (≠ FALSE, neobnovuje FALSE). První platný den nikdy není epizodou.
- Jediná časová řada ⇒ N_eff = počet epizod (bez dalšího shlukování; nadhodnocuje nezávislost, proto „horní“ strana).
- Období: D od prvního dne s platnou historií do 2026-11-30. Vývoj: D ≤ 2024-12-31; holdout: 2025-01-01 … 2026-11-30.

## 5. Kvalita dat

Pokrytí = podíl dní D (od prvního dne s oběma pooly do 2026-11-30) s platným R u obou aktiv. Pokrytí < 90 % ⇒ DATA_BLOCKED (i).
Informativně se zapíše: počet TRUE dní, průměrná délka TRUE úseku, výsledek i pro práh 25 a 100 bps (**jen popisně, rozhodnutí
se z nich nedělá** — zmrazená je jen 50 bps).

## 6. Rozhodovací pravidlo (zmrazeno před daty)

- **DATA_BLOCKED (i):** dle §3/§5 ⇒ (i) nerozhoduje; zapíše se a další krok je (ii) on-chain jen pokud se vejde do rozpočtu.
- **POWER_NO-GO:** N_eff < 200 celkem **nebo** < 50 v holdoutu ⇒ krok (ii) ani backtest se nespouští; uzavřít NO-GO power, N +0.
  (Rezerva 300 → 200 / 75 → 50 chrání před falešným zamítnutím, protože DefiLlama denní snapshot není přesně to, co uvidí PIT
  snapshot D 00:00; změna prahu signálu po pohledu na počty = ladění, zakázáno.)
- **HRANIČNÍ:** 200 ≤ N_eff < 300 nebo 50 ≤ holdout < 75 ⇒ rozhodne krok (ii) on-chain PIT (brána 300/75 beze změny).
- **STEP0_(i)_PASS:** N_eff ≥ 300 a holdout ≥ 75 ⇒ krok (ii) on-chain PIT ověří počet; teprve pak výkonnostní protokol.
- Výsledek se nezávisle přepočte z uložené surové odpovědi (`run/raw_*.json.gz`) testy `tests/test_aave_borrow_pressure_step0_power.py`.
