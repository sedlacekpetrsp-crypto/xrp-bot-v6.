# CFTC_COT_LEVFUNDS_BTC_1W — krok 0 DATA-ONLY (FROZEN před daty; PAPER, N +0)

Autopilot běh #344, 2027-01-02 ~19:30Z. Kandidát předložen v #125 na úkol Dot 8312029079 (1 nový kandidát P1–P5,
delší mechanismus, nízký obrat, veřejný PIT zdroj). Desk: `reports/candidate-20270102-cftc-cot.md`.

## 1. Mechanismus (kandidát, zatím netestovaný)
Týdenní pozice kategorií CFTC Traders in Financial Futures (TFF) v CME Bitcoin futures (kód 133741).
Literatura: hedging pressure (de Roon–Nijman–Veld 2000), sentiment spekulantů v COT (Wang 2003: pozice velkých
spekulantů = pokračování, hedgerů = kontrariánsky). Informace = klasifikované pozice regulovaného segmentu, nelze je
odvodit z ceny/objemu ani z agregovaného OI burz. Horizont týden, obrat nízký (signál se mění pomalu).
Krok 1 (NEzmrazen, až po výběru směru v #125 a exact GO) — návrh: S = (LevMoney long − short)/OI, percentil vůči
52 předchozím validním reportům; long/short/flat BTCUSDT perp na 1 týden. Hlavní riziko: po 2024-01 (spot ETF) je
LevMoney short strukturálně tažen basis obchodem ⇒ zlom režimu vývoj/holdout.

## 2. Zdroj
`https://www.cftc.gov/files/dea/history/fut_fin_txt_{2017..2026}.zip` (index HistoricalCompressed, veřejné, bez klíče).
Pro každý rok: HTTP status, Last-Modified, SHA-256, počet řádků, chybějící povinná pole.

## 3. PIT pravidlo (zmrazené)
CFTC zveřejňuje v pátek 15:30 ET data k úterý (report date); svátky posouvají až na pondělí. Report je použitelný od
**report_date + 7 dní 00:05 UTC**. Report dates v oknech doloženého zpoždění (shutdown USA) = UNKNOWN, vyloučit:
[2018-12-18, 2019-03-05] a [2025-09-30, 2025-12-31] (CFTC obnovila COT 2025-11-19, backlog dobíhal; report 12-23
vyšel 12-31 = +8 d). Citlivost: navíc vyloučit týdny 20. 12.–3. 1. (svátky).
Archiv neobsahuje čas zveřejnění ⇒ PIT = SCHEDULE_RULE_UNPROVEN_PER_REPORT (konzervativní lag), ne svědek.

## 4. Výstup a brána
Jen počty: trhy BTC/ETH CME (kód, jméno, první/poslední report, počet), pro 133741: report dates, mezery ≠ 7 d,
úplnost polí (OI, LevMoney L/S, AssetMgr L/S), počty vývoj [2017-12-01, 2024-06-30] / holdout [2024-07-01, 2026-12-31].
Brána: n_dev ≥ 300 a n_hold ≥ 75 a 0 blockerů ⇒ `GO_FREEZE_STEP1`; jinak `POWER_NO-GO` / `BLOCKER` bez ladění.
**Žádné ceny, výnosy, signál ani hodnoty pozic ve výstupu.** Nezvyšuje N.
