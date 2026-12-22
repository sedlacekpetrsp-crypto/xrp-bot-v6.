# XS_CLOSE_LOCATION_1D — krok 0 (datový / power / překryvový audit) — protokol (**FROZEN 2026-12-22 ~07:30Z, před stažením dat**)

Výhradně PAPER. Izolovaná větev `research/xs-close-location-step0-20261222`. N +0 (482). Žádné ceny po rozhodnutí (D 00:00 UTC
a později), žádné výnosy strategie, žádné PnL. Data NEstažena a NEprohlížena (shell nemá přístup na binance.vision); stáhne je
až GitHub Actions po commitu `RUN_REQUEST`. Oponentura ChatGPT/Dot asynchronní (rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“),
povinná až před sloučením/nasazením.

## 0. Proč (desk P1–P5, autopilot běh #275; 2. z max. 3 nových hypotéz dne 2026-12-22)
Hlavní stopa bez kandidáta (H-A NO-GO, #112 NO-GO, H-B pozastaveno, NEW3 A/C NO-GO, B HOLD, XS_TRADE_SIZE NO-GO power).
Pokyn vlastníka 2026-11-16 („pokud nikdo nemá kandidáta, Claude ho vymyslí“) ⇒ nový mechanismus, ne varianta zamítnutého:
- **Mechanismus:** poloha zavírací ceny v denním rozpětí **clv = (2C − H − L)/(H − L)** svíčky D−1 (−1 = zavřeno na minimu,
  +1 na maximu). Zavření u minima = jednostranný prodejní tlak v závěru dne (likviditní poptávka, nucené prodeje), který
  poskytovatelé likvidity absorbovali se slevou; hypotéza je částečný obrat následující den, nezávislý na samotném denním výnosu
  (dvě mince se stejným výnosem 0 % mohou mít clv −0,9 a +0,9). Plán pro případný backtest (zmrazit až v PROTOCOL.md po GO):
  **long 5 nejnižších / short 5 nejvyšších clv** v PIT top-20, 24 h, dolarově neutrálně.
- **Novost:** registr, inventář 110 hypotéz, TEST_LOG, IDEAS a dialog — 0 shod pro close location / CLV / polohu v rozpětí.
  Nejbližší rodiny: krátkodobý obrat výnosu (ret1d, PR #135/#138 kontroly), XS_TAKER_FLOW (PR #138, NO-GO), MAX/volatilita
  (`research/max_effect`, range_harvest_limit). Proto brána §5 vyžaduje |ρ| < 0,5 vůči ret1d, toku D−1 i 5d, objemovému šoku,
  velikosti a rozpětí — jinak je to jen přejmenovaná zamítnutá rodina.
- **P1** N_eff ≥ 300/75 — ověří tento krok; **P2** horizont 1 d; **P3** bezplatný PIT zdroj: Binance Vision spot 1d
  (sl. 3 high, 4 low, 5 close), svíčka D−1 uzavřena 00:00 UTC dne D; **P4** mimo zamítnuté rodiny — ověří §5; **P5** bez holdu.
- **Předem známá slabina (nezkresluje bránu):** XS denní kandidáti z OHLCV měli hrubou hranu 0,8–14,7 bp/den vs náklad
  ≈ 5–23 bp (PR #128/#135/#138/#144). GO zde ⇒ jen zmrazení backtestu s G0 hrubě ≥ 3× náklad a NW t ≥ 2; nic víc.
  Očekávání ex ante: clv má silnou kladnou průřezovou vazbu na ret1d (odhad ρ̄ 0,4–0,7) ⇒ NO-GO na překryvu je reálný výsledek.

## 1. Data a PIT univerzum — beze změny jako NEW3 krok 0 A (`research/new3_cadence_step0/audit.py`, FROZEN `d95d116`)
- Importované beze změny: `s3_list`, `fetch_zip` (ověření `.CHECKSUM`, SHA-256 každého zipu do `run/sources.json.gz`),
  `month_keys`, `_perp_span`, `perp_for`, `eligible_spot`, `universe` (top-20 spot USDT podle Σ quote volume D−30 … D−1,
  30 přítomných dní, s dostupným USDT-M perpem v D), `segment` (holdout posledních 20 % dní), `tf5`, `_avg_rank`, `_months`.
- Formační dny D = 2020-01-01 … 2026-11-30; spot 1d měsíce 2019-11 … 2026-11. Z řádku 1d se čte jen high (sl. 3), low (sl. 4),
  close (sl. 5), quote volume (sl. 8), number of trades (sl. 9), taker buy quote (sl. 11), vše pro dny ≤ D−1. 1m data se nestahují.

## 2. Příznaky člena i v den D (vše z dní D−31 … D−1)
Člen platný ⇔ dny D−31 … D−1 všechny přítomné s qv > 0; close D−1, D−2 > 0; low D−1 > 0; H ≥ C ≥ L v D−1;
(H − L)/C v D−1 > 1e−9.
- **clv** = (2·C − H − L)/(H − L) svíčky D−1 (signál).
- Kontroly překryvu:
  - **ret1d** = ln(C D−1 / C D−2) — krátkodobý obrat;
  - **tf1** = taker_buy_quote/qv (D−1) − 0,5 — tok D−1;
  - **tf5** = funkce A (proxy XS_TAKER_FLOW, PR #138); chybí-li u kteréhokoli platného člena, den se do ρ(tf5) nepočítá;
  - **av** = ln(qv(D−1) / průměr qv(D−31…D−2)) — XS_ABNORMAL_VOLUME (PR #135);
  - **size** = ln Σqv(D−30…D−1) — XS_SIZE_LIQUIDITY (PR #128);
  - **rng** = ln(H/L) D−1 — denní rozpětí (MAX / volatilita).

## 3. Denní stav (jediné pořadí kontrol)
univerzum < 20 ⇒ `univ_lt20`; platných členů < 16 ⇒ `incomplete`; remíza clv na hranici 5./6. shora nebo zdola (|Δ| ≤ 1e−12)
⇒ `tie`; jinak **`valid`** (nohy top-5 / bottom-5 podle clv mezi platnými členy).

## 4. Statistiky
- Počty dní podle stavu zvlášť vývoj / holdout; průměrný počet platných členů ve valid dnech.
- Průřezová Spearman ρ(clv, k) za každý valid den mezi platnými členy, průměr přes dny, k ∈ {ret1d, tf1, tf5, av, size, rng}.
- **N_eff** metodou A §5: pořadí clv normované na [−1, 1], ρ̄_k přes páry (symbol, D, D+k), k = 1…10, useknutí na prvním
  ρ̄_k ≤ 0; N_eff = min(N, N/(1 + 2Σρ̄_k)); zvlášť vývoj / holdout.
- Průměr clv v long a short noze, Jaccard noh den → den (popisně).

## 5. Brána (bez ladění, jediné vyhodnocení)
**GO_FREEZE_PROTOCOL** ⇔ N_eff vývoj ≥ 300 **a** N_eff holdout ≥ 75 **a** |ρ̄(clv, k)| < 0,5 pro všech 6 k ∈ {ret1d, tf1, tf5,
av, size, rng}. Jinak **NO-GO** bez ladění a bez variant (jiné okno, intradenní svíčky, reziduum clv po ret1d, jiné univerzum,
perp místo spotu). GO není důkaz hrany; backtest dostane vlastní PROTOCOL.md (perp ×1, vstup ≥ 00:05 UTC, 24 h, náklad 23 bp
round-trip ×1/×2/×3, skutečný funding, G0 hrubě ≥ 3× náklad a NW t ≥ 2, DSR s N 482 + počet variant, holdout až po validaci).

## 6. Reprodukovatelnost
`run/panel.csv.gz` (D, seg, rank, sym, valid, clv, ret1d, tf1, tf5, av, size, rng) ⇒ `audit.py recount` nezávisle (čistý Python,
bez numpy) přepočte počty valid dní, N_eff a ρ̄ šesti kontrol a porovná s `run/step0.json` (tolerance 1e−9); neshoda ⇒ job selže.
Hash protokolu, `audit.py` a testů v `FROZEN.sha256` (kontrola v Actions před stažením dat).
