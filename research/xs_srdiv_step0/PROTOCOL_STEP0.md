# XS_SMART_RETAIL_DIVERGENCE_1D — krok 0 (datový / survivorship / power / překryvový audit) — protokol (**FROZEN 2026-12-27 ~15:45Z, před stažením dat**)

Výhradně PAPER. Izolovaná větev `research/xs-srdiv-step0-20261227`. Autopilot běh #307, HUNT-DAILY (příprava 12-28 1/3; RUN_REQUEST
až ≥ 2026-12-28 00:00 SEČ, strop 12-27 vyčerpán). N +0 (496). Krok 0 **nečte žádné ceny od D 00:00 UTC dál, žádné výnosy strategie
ani PnL**. Data NEstažena a NEprohlížena (shell nemá přístup na binance.vision); stáhne je až GitHub Actions po commitu `RUN_REQUEST`.
Oponentura ChatGPT/Dot asynchronní (rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“), povinná až před sloučením/nasazením.

## 0. Hypotéza, mechanismus, novost
- **Mechanismus:** Binance zveřejňuje pro každý USDT-M perp dva poměry long/short: `sum_toptrader_long_short_ratio` = poměr
  **pozic** (marže) top 20 % účtů podle marže a `count_long_short_ratio` = poměr **počtu účtů** long/short všech účtů. Rozdíl
  `ln(top) − ln(global)` měří, o kolik jsou velcí (lépe kapitalizovaní, informovanější) obchodníci víc long než dav malých účtů.
  Retailová/„dumb money“ pozice bývá kontrariánský ukazatel, pozice velkých účtů spíš informovaná (motivace: literatura o
  informovaných vs. neinformovaných obchodnících a obchodních tocích, např. Kelley–Tetlock 2013, Barber–Odean 2008; zde se neověřuje).
  **Očekávaný směr (zmrazen ex ante): kladný šok rozdílu (top tradeři se oproti davu posunuli k long) ⇒ lepší výnos v dalších 24 h;
  záporný ⇒ horší.**
- **Skóre pro den D:** pro perp p a den y: `v(y)` = průměr `ln(top) − ln(global)` přes platné 5min body dne y (≥ 216 z 288).
  `sig(D) = v(D−1) − průměr v(D−8 … D−2)` (šok vůči předchozímu týdnu — úroveň je silně perzistentní a mezi mincemi nesrovnatelná).
  Popisně `lvl = v(D−1)`. Vše z dat ≤ D−1 23:55 UTC.
- **Plán kroku 1 (jen informace; zmrazí se vlastním PROTOCOL.md až po GO, před cenami):** D 00:05 UTC long 5 nejvyšších sig / short
  5 nejnižších sig v PIT top-20 na USDT-M perpech, držení 24 h, dolarově neutrální, **povinně šablona XS časové knihy**
  (`research/xs_ledger`, PR #192 r4 `1d9237f6`, exact CI na finálním SHA, zmrazený `gross_cap`), náklady 0,095 % + 0,02 % na stranu
  ×1/×2/×3, skutečný funding, G0 hrubě ≥ 3× náklad a NW t ≥ 2, holdout až po validaci, DSR s N 496 + počet variant. Jedna varianta,
  bez ladění okna, prahu bodů, počtu noh ani směru.
- **Novost (P4):** registr, inventář 110, TEST_LOG, IDEAS a INBOX — **0 shod** pro `toptrader`/`long_short_ratio`/pozicování účtů.
  Nejbližší rodiny: `oi_crowding` (inventář #73, jedno aktivum, intradenně, NEPROŠEL), A3 likvidační kaskáda / OI metrics audit
  (PR #42 — týž zdroj, jiný sloupec a mechanismus), XS_TAKER_FLOW (PR #138, NO-GO), XS momentum (PR #35), XS_ABNORMAL_VOLUME
  (PR #135), XS_SIZE_LIQUIDITY (PR #128), funding XS R8 (výkon pozastaven vlastníkem 11-06; funding zde není vstupem). Proto §5
  vyžaduje |ρ̄| < 0,5 vůči `ret1d`, `ret7d` (momentum), `av`, `size`, `tf5` (taker tok) a `doi` (týdenní změna OI = crowding).
- **P1** ověří tento krok; **P2** horizont 24 h; **P3** bezplatný zdroj Binance Vision (každý zip ověřen `.CHECKSUM`, SHA-256 do
  `run/sources.json.gz`, výpis metrics každého perpu hashován); **P5** bez holdu.
- **Předem známé slabiny:** (a) PR #42: `LastModified` metrics archivu byl hromadně přepisován ⇒ publikační zpoždění ani případné
  revize hodnot nelze z Vision prokázat. Tytéž poměry jsou živě dostupné přes veřejné REST `futures/data/*LongShortRatio` (5min,
  posledních 30 dní), proto rozhodnutí v D smí použít jen body ≤ D−1 23:55; nemožnost vyloučit revize je **omezení**, které GO
  nevyvrací ani neodstraňuje (zapíše se do kroku 1 i RESULTS). (b) Metrics začínají 2021-12-01 ⇒ způsobilé dny nejdřív 2021-12-09;
  dny 2020-01-01 … 2021-12-08 budou `incomplete` (jen evidence). (c) XS denní kandidáti z OHLCV měli hrubou hranu 0,8–14,7 bp/den
  vs náklad ≈ 23 bp; obrat se zde jen popisuje, G0 rozhodne krok 1.

## 1. Data a PIT univerzum — beze změny jako XS_REALIZED_SKEW krok 0 DODATEK 1 (`research/xs_rskew_step0/audit.py`, FROZEN `a5d030fa`)
- Importované beze změny: `R.universe_pit` (top-20 spot USDT podle Σ quote volume D−30 … D−1, 30 přítomných dní, jen kandidáti,
  jejichž některý perp má 1d svíčku **D−1** s quote volume > 0 — filtr před pořadím), `R._fetch_1d`, `R.daily_features`,
  `R.survivorship`, `R.turnover`, `R.day_status` a přes ně `A.s3_list`, `A.fetch_zip`, `A.perp_for`, `A.eligible_spot`, `A.tf5`,
  `A.segment` (holdout = posledních 20 % kalendářních dní 2020-01-01 … 2026-11-30), `A._avg_rank`, `A._spearman`, `A._ranks_py`,
  `A._pearson_py`.
- Formační dny D = 2020-01-01 … 2026-11-30. Spot 1d a USDT-M perp 1d všech kandidátů 2019-11 … 2026-11 (jako DODATEK 1);
  **UM daily metrics** jen pro (perp, den) D−8 … D−1 dvojic (člen, D) v univerzu.
- **Volba perpu člena v D:** první perp v pořadí mapy `perp_for` (BASE, 1000BASE, 1000000BASE, 1MBASE) s 1d svíčkou D−1 a
  quote volume > 0; všech 8 dní signálu se bere z tohoto jediného perpu (bez lepení přes redenominace).
- **Survivorship:** výčet z S3 výpisu Vision (ponechává ukončené symboly); S_del = symboly, které byly v univerzu ≥ 1 den a jejichž
  spot 1d končí ≤ 2026-10-31.

## 2. Platný člen v den D (vše z dat ≤ D−1 23:59:59 UTC)
Zvolený perp existuje; pro každý den D−8 … D−1 metrics soubor tohoto perpu s ≥ 216 platnými 5min body daného dne (bod platný:
`create_time` na 5min mřížce, datum = datum souboru, `sum_open_interest`, `sum_toptrader_long_short_ratio` a `count_long_short_ratio`
konečné a > 0; sloupce podle hlavičky); `ret1d` spot spočitatelný. Kontroly: `ret1d`, `ret7d = ln(C_{D−1}/C_{D−8})`, `av`, `size`
(R.daily_features), `tf5` (A.tf5), `doi = ln(OI_end(D−1)/OI_end(D−8))` (OI posledního platného bodu dne). Kontrola None ⇒ člen
zůstává platný, den se do ρ dané kontroly nepočítá.

## 3. Denní stav (jediné pořadí kontrol, R.day_status)
univerzum < 20 ⇒ `univ_lt20`; platných členů < 16 ⇒ `incomplete`; remíza sig na hranici 5./6. shora nebo zdola (|Δ| ≤ 1e−12)
⇒ `tie`; jinak **způsobilý den**.

## 4. Statistiky
- Počty dní podle stavu zvlášť vývoj / holdout; průměrný počet platných členů; první způsobilý den.
- **N_eff** metodou A (jako XS_REALIZED_SKEW §4): pořadí sig normované na [−1, 1], ρ̄_k přes páry (symbol, D, D+k), k = 1…10,
  useknutí na prvním ρ̄_k ≤ 0; N_eff = min(N, N/(1 + 2Σρ̄_k)); zvlášť vývoj / holdout. Popisně totéž pro `lvl`.
- Průřezová Spearman ρ(sig, k) za každý způsobilý den, k ∈ {ret1d, ret7d, av, size, tf5, doi}; průměr přes dny (brána). Popisně
  (jen vývoj): průměr |ρ|, podíl dní s |ρ| ≥ 0,5; ρ(sig, lvl).
- Survivorship: S_del, členo-dny ukončených symbolů a z nich platné.
- Popisně: průměrné sig v long/short noze; `turnover` = Σ|w_D − w_{D−1}| (váhy ±1/10, gross 1; změna strany 2×) zvlášť vývoj/holdout.

## 5. Brány (bez ladění, jediné vyhodnocení; první selhání v tomto pořadí rozhoduje)
1. **D2 survivorship:** S_del ≥ 5, jinak **BLOCKER_SURVIVORSHIP**.
2. **P1 power:** N_eff vývoj ≥ 300 **a** holdout ≥ 75, jinak **POWER_NO-GO**.
3. **P5 překryv:** |ρ̄(sig, k)| < 0,5 pro všech 6 kontrol (None = selhání), jinak **OVERLAP_NO-GO**.
4. Vše ✔ ⇒ **GO_FREEZE_PROTOCOL** (jen zmrazení PROTOCOL.md kroku 1 před cenami; není důkaz hrany).
Jinak STOP bez variant (jiné okno, úroveň místo šoku, jiný práh bodů, jiný poměr — `count_toptrader`, taker poměr —, jiné univerzum).

## 6. Reprodukovatelnost
`run/panel.csv.gz` (D, seg, rank, sym, perp, valid, sig, lvl, ret1d, ret7d, av, size, tf5, doi, n_slots) ⇒ `audit.py recount`
nezávisle (čistý Python, bez numpy) přepočte počty způsobilých dní, N_eff a ρ̄ šesti kontrol a porovná s `run/step0.json`
(tolerance 1e−9); neshoda ⇒ job selže. `run/sources.json.gz` = SHA-256 výpisů a všech zipů. Hash protokolu, `audit.py`, testů a
importovaných modulů (`research/xs_rskew_step0/audit.py`, `research/new3_cadence_step0/audit.py`) v `FROZEN.sha256` (kontrola
v Actions před stažením dat). RESULTS.md píše Claude. Bez merge/deploy/LIVE.
