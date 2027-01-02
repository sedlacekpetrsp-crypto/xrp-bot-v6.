# XS_REALIZED_SKEW_1D — krok 0 (datový / survivorship / power / překryvový audit) — protokol (**FROZEN 2026-12-26 ~07:40Z, před stažením dat**)

Výhradně PAPER. Izolovaná větev `research/xs-rskew-step0-20261226`. Autopilot běh #299, HUNT-DAILY 12-26 (3/3). N +0 (490).
Krok 0 **nečte žádné ceny od D 00:00 UTC dál, žádné výnosy strategie ani PnL**. Data NEstažena a NEprohlížena (shell nemá
přístup na binance.vision); stáhne je až GitHub Actions po commitu `RUN_REQUEST`. Oponentura ChatGPT/Dot asynchronní
(rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“), povinná až před sloučením/nasazením.

## 0. Hypotéza, mechanismus, novost
- **Mechanismus:** investoři preferují aktiva s loterijním (kladně zešikmeným) rozdělením výnosů a přeplácejí je (Barberis–Huang
  2008); u akcií realizovaná šikmost z intradenních výnosů záporně předpovídá průřez budoucích výnosů (Amaya, Christoffersen,
  Jacobs, Vasquez 2015, JFE). Kryptoměny mají silnou retailovou/loterijní klientelu ⇒ očekávaný směr: **vysoká realizovaná šikmost
  ⇒ horší výnos v dalších 24 h, nízká (záporná) ⇒ lepší**. Směr zmrazen ex ante. Literatura je jen motivace, zde se neověřuje.
- **Skóre pro den D:** `rsk = √288 · Σr³ / (Σr²)^{3/2}`, r = ln(close/open) všech 288 spotových 5m svíček Binance dne D−1
  (00:00–23:55 UTC, uzavřeny před D 00:00 UTC). Popisně `rvol = √Σr²`, `rkurt = 288 · Σr⁴ / (Σr²)²`.
- **Plán kroku 1 (jen informace; zmrazí se vlastním PROTOCOL.md až po GO, před cenami):** D 00:05 UTC short 5 nejvyšších rsk /
  long 5 nejnižších rsk v PIT top-20 na USDT-M perpech, držení 24 h (bez překrývajících se držení), dolarově neutrální, náklady
  0,095 % + 0,02 % na stranu ×1/×2/×3, skutečný funding, G0 hrubě ≥ 3× náklad a NW t ≥ 2, holdout až po validaci, DSR s N 490 + 1.
  Jedna varianta, bez ladění okna, frekvence svíček ani počtu noh.
- **Novost (P4):** registr, inventář a TEST_LOG — 0 shod pro realizovanou šikmost / intradenní vyšší momenty (jediné „skew“ =
  `btc_option_skew_risk_on`, opční šikmost BTC, jiný zdroj i mechanismus). Nejbližší rodiny: MAX_EFFECT_8_PERPS (PR #33, max
  denní výnos, 8 perpů), BAB_BETA (PR #32), XS_CLOSE_LOCATION (PR #148, NO-GO překryv s ret1d), XS_ABNORMAL_VOLUME (PR #135),
  XS_SIZE_LIQUIDITY (PR #128), XS_TAKER_FLOW (PR #138). Proto §5 vyžaduje |ρ̄| < 0,5 vůči ret1d (denní obdoba MAX), rvol
  (volatilita/BAB), av, size a tf5 — jinak jde jen o přejmenovanou zamítnutou rodinu.
- **P1** ověří tento krok; **P2** horizont 24 h; **P3** bezplatný PIT zdroj Binance Vision (každý zip ověřen `.CHECKSUM`, SHA-256
  do `run/sources.json.gz`); **P5** bez holdu.
- **Předem známá slabina:** XS denní kandidáti z OHLCV měli hrubou hranu 0,8–14,7 bp/den vs náklad ≈ 23 bp RT na nohu
  (PR #128/#135/#138/#144). GO zde ⇒ jen zmrazení backtestu s G0; nic víc.

## 1. Data a PIT univerzum — beze změny jako NEW3 krok 0 A (`research/new3_cadence_step0/audit.py`, FROZEN `d95d116`, SHA-256 `1e223069…16021c0`)
- Importované beze změny: `s3_list`, `fetch_zip`, `month_keys`, `_perp_span`, `perp_for` (mapa identity spot báze ↔ perp
  `B`/`1000B`/`1000000B`/`1MB` + `USDT`), `eligible_spot`, `universe` (top-20 spot USDT podle Σ quote volume D−30 … D−1,
  30 přítomných dní, s dostupným perpem v D), `segment` (holdout posledních 20 % kalendářních dní), `tf5`, `_avg_rank`,
  `_spearman`, `_ranks_py`, `_pearson_py`, `_months`.
- Formační dny D = 2020-01-01 … 2026-11-30. Spot 1d 2019-11 … 2026-11 všech kandidátů; **spot 5m** jen měsíce obsahující D−1
  pro (symbol, D) v univerzu; **USDT-M perp 1d** všech měsíců pro perpy symbolů, které byly v univerzu aspoň 1 den.
- **Survivorship (Dot PR #175 MAJOR 1):** výčet kandidátů = S3 výpis Binance Vision, který ponechává i ukončené symboly ⇒ historický
  seznam intervalů listing/ukončení = [první, poslední] den spotových 1d dat; univerzum se rekonstruuje PIT každý den z dat ≤ D−1.
  Obchodovatelnost **denně**: člen platný jen pokud některý jeho perp má 1d svíčku **D−1** s quote volume > 0 (ne jen existence
  měsíčního zipu).

## 2. Platný člen v den D (vše z dat ≤ D−1 23:59:59 UTC)
Všech 288 5m svíček dne D−1 přítomno, open > 0, close > 0, konečné, Σr² > 0; spot close D−1 a D−2 > 0 (ret1d); perp podle §1.
Kontroly: `ret1d = ln(C_{D−1}/C_{D−2})`; `rvol`; `av = ln(qv(D−1) / průměr qv(D−31 … D−2))` a `size = ln Σqv(D−30 … D−1)`
(chybí-li některý den D−31 … D−1 ⇒ None, člen zůstává platný, den se do ρ dané kontroly nepočítá); `tf5` (funkce A, totéž).

## 3. Denní stav (jediné pořadí kontrol)
univerzum < 20 ⇒ `univ_lt20`; platných členů < 16 ⇒ `incomplete`; remíza rsk na hranici 5./6. shora nebo zdola (|Δ| ≤ 1e−12)
⇒ `tie`; jinak **způsobilý den** (`valid`).

## 4. Statistiky
- Počty dní podle stavu zvlášť vývoj / holdout; průměrný počet platných členů ve způsobilých dnech.
- **N_eff** metodou A (jako XS_TRADE_SIZE `4e84451` §4): pořadí rsk normované na [−1, 1], ρ̄_k přes páry (symbol, D, D+k),
  k = 1…10, useknutí na prvním ρ̄_k ≤ 0; N_eff = min(N, N/(1 + 2Σρ̄_k)); zvlášť vývoj / holdout. Plán kroku 1 nemá překrývající
  se držení ⇒ bloková síla = tato N_eff (persistence skóre je jediný zdroj závislosti mezi dny).
- Průřezová Spearman ρ(rsk, k) za každý způsobilý den, k ∈ {ret1d, rvol, av, size, tf5}; průměr přes dny (brána). **Popisně
  (Dot PR #175 MAJOR 2, jen vývoj):** průměr |ρ| a podíl dní s |ρ| ≥ 0,5; rkurt popisně.
- **Survivorship:** S_del = počet symbolů, které byly v univerzu aspoň 1 den a jejichž spotová 1d data končí ≤ 2026-10-31;
  popisně jejich členo-dny a z nich platné.
- Průměr rsk v long a short noze, Jaccard noh den → den (popisně).

## 5. Brány (bez ladění, jediné vyhodnocení; první selhání v tomto pořadí rozhoduje)
1. **D2 survivorship:** S_del ≥ 5, jinak **BLOCKER_SURVIVORSHIP**.
2. **P1 power:** N_eff vývoj ≥ 300 **a** holdout ≥ 75, jinak **POWER_NO-GO**.
3. **P5 překryv:** |ρ̄(rsk, k)| < 0,5 pro všech 5 kontrol (None = selhání), jinak **OVERLAP_NO-GO**.
4. Vše ✔ ⇒ **GO_FREEZE_PROTOCOL** (jen zmrazení PROTOCOL.md kroku 1 před cenami; není důkaz hrany).
Jinak STOP bez variant (jiné okno 1 h / 7 d, jiná frekvence svíček, jiné univerzum, perp místo spotu, jiný práh).

## 6. Reprodukovatelnost
`run/panel.csv.gz` (D, seg, rank, sym, valid, rsk, ret1d, rvol, av, size, tf5, rkurt) ⇒ `audit.py recount` nezávisle (čistý Python,
bez numpy) přepočte počty způsobilých dní, N_eff a ρ̄ pěti kontrol a porovná s `run/step0.json` (tolerance 1e−9); neshoda ⇒ job
selže. `run/sources.json.gz` = SHA-256 výpisů a všech zipů. Hash protokolu, `audit.py`, testů a importovaného jádra v
`FROZEN.sha256` (kontrola v Actions před stažením dat). RESULTS.md píše Claude. Bez merge/deploy/LIVE.

## DODATEK 1 (2026-12-26 ~09:45Z, po Dot DOT-20261226-1030-PR176 MAJOR; FROZEN před novým stažením dat)
- **Vada (přijata):** importované `A.universe` (FROZEN `d95d116`) filtruje kandidáty **před pořadím** přes `perp_available`, tj. existenci
  měsíčního zipu měsíce D a `first ≤ D ≤ last` celého archivu perpu — `last` je z budoucnosti. Kontrola perpu D−1 v §1 přišla až po
  výběru top-20. Výsledek runu 51913581716 (`0599c5e5`, GO_FREEZE_PROTOCOL) se proto **nevydává za čisté PIT**: zůstává v `run/` beze
  změny jako HISTORICKÝ (budoucí dostupnost v univerzu), verdikt kroku 0 = **HOLD do výsledku tohoto dodatku**.
- **Oprava (jediná změna definice):** univerzum dne D = top-20 spot USDT podle Σ quote volume D−30 … D−1 (30 přítomných dní) **jen z
  kandidátů, jejichž některý perp (mapa `perp_for`) má 1d svíčku D−1 s quote volume > 0**; filtr se aplikuje před pořadím na všechny
  kandidáty (perp 1d se stahuje pro všechny perpy všech kandidátů, všechny měsíce 2019-11 … 2026-11). Žádný měsíc D, žádný span
  archivu, žádná budoucí svíčka. Zrcadlově: perp listovaný v D (bez svíčky D−1) je kandidátem nejdřív v D+1; perp ukončený v D je v D
  ještě kandidátem (nerealizovatelnost se v kroku 1 eviduje při exekuci, dny se nemažou). Implementace `universe_pit`, režim
  `audit.py run-pit`, výstup do **`run_d1/`** (starý `run/` se nepřepisuje).
- Vše ostatní (§2 platný člen, §3 stavy, §4 N_eff, §5 brány a jejich pořadí, prahy, split) **beze změny**, žádné ladění.
- **Popisně navíc (Dot MINOR + pozn.):** `turnover_mean` = průměr Σ|w_D − w_{D−1}| při vahách ±1/10 (gross 1; změna strany 2×) místo
  Jaccardu; `rho_mean_dev` (P5 jen vývoj). Brána P5 zůstává podle §5 (průměr přes vývoj + holdout) — **distribuce příznaků v holdoutu
  je tím prohlédnutá** (ceny/výnosy holdoutu ne); v kroku 1 to bude uvedeno jako reuse a OOS výnosy zůstanou nedotčené.
- Hash protokolu (včetně tohoto dodatku), `audit.py`, testů a importovaného jádra v `FROZEN_D1.sha256`; původní `FROZEN.sha256`
  zůstává jako záznam stavu `085f1531`.
