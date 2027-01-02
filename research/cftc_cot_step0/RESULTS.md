# CFTC_COT_LEVFUNDS_BTC_1W — krok 0 DATA-ONLY: výsledek (PAPER, N +0)

Protokol FROZEN `84e630d5` (před daty) → RUN_REQUEST `5d131bc4` → Actions run 53344059409 (success, 5 testů) →
výstup `2e5b9cad` (`run/results.json`, `run/PROVENANCE`). Žádné ceny, výnosy, signál ani hodnoty pozic.

**Verdikt dle zmrazené brány: `GO_FREEZE_STEP1`** (jen data/power; ne výkon, ne hrana).

| položka | hodnota |
|---|---|
| zdroj | `www.cftc.gov/files/dea/history/fut_fin_txt_{2017..2026}.zip`, 10/10 HTTP 200, SHA-256 v results.json |
| BTC CME (133741) | 457 reportů 2018-04-10 … 2026-12-28, úplnost polí OI/LevMoney/AssetMgr 457/457 |
| vyloučeno (shutdown, PIT UNKNOWN) | 26 |
| **n_dev / n_hold** | **313 / 118** (brána 300 / 75) |
| bez svátkových týdnů 20. 12.–3. 1. | 302 / 114 |
| další trhy | MICRO BTC 133742 (297), ETHER 146021 (301, od 2021-04), MICRO ETHER 146022 (265) |

## Nálezy, které musí řešit krok 1 (před zmrazením)
1. **První BTC TFF report až 2018-04-10** (ne 12/2017) ⇒ rezerva vývoje nad bránou jen +13 (svátky +2). Těsné.
2. **Vintage hodnot nedoložen:** Last-Modified archivů 2022–2024 = 2026-01-15, 2025–2026 = 2026-12-30 ⇒ roční soubory
   byly přepsány zpětně; možné revize hodnot. Čas zveřejnění řeší konzervativní lag +7 d, ale **hodnoty nejsou PIT vintage**.
   Návrh: krok 1 porovná náhodný vzorek (např. 40 týdnů) s původními týdenními stránkami `files/dea/cotarchives/YYYY/futures/financial_lfMMDDYY.htm`
   (+ Wayback snímek jako svědek času) a povolí max. odchylku 0 u LevMoney L/S; jinak DATA STOP.
3. **Změna kadence 12/2026:** report dates 2026-12-14 (po), 12-16 (st), 12-21 (po), 12-28 (po) — mimo úterní rytmus; soubor 2026
   s daty k 12-28 upraven 12-30 (lag 2 d). Nutno vysvětlit (změna metodiky CFTC?) před použitím holdoutu; týká se jen jeho konce.
4. Mezery 6/8 d kolem svátků (2018, 2020, 2023-07, 2025-11) = posun report date, ne chybějící týden.

Nejbližší neúspěšné rodiny: `oi_crowding` (NEPROŠEL), XS_SMART_RETAIL_DIVERGENCE_1D (power), funding/positioning (K3, funding_reversal).
Odlišnost: klasifikované pozice regulovaného segmentu CME podle typu účastníka (TFF), týdenní horizont, nízký obrat; nelze odvodit
z ceny/objemu/OI burz. Dřívější zamítnutí (desk 12-23 D9, P1/P2) vycházelo z horizontu 4 h–1 d; Dot 8312029079 nyní
výslovně preferuje delší mechanismus — P1 je podle skutečných počtů splněn těsně.
