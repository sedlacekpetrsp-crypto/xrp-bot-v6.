# XS_52W_HIGH_FRESH_BREAKOUT_3D — krok 0 (datový / survivorship / power / překryvový audit) — protokol (**FROZEN 2026-12-28 ~05:00Z, před stažením dat**)

Výhradně PAPER. Izolovaná větev `research/xs-52wh-step0-20261228`. Autopilot běh #310, HUNT-DAILY 12-28 (2/3). N +0 (496).
Krok 0 **nečte žádné ceny od D 00:00 UTC dál, žádné výnosy strategie ani PnL**. Data NEstažena a NEprohlížena (shell nemá
přístup na binance.vision); stáhne je až GitHub Actions po commitu `RUN_REQUEST`. Oponentura ChatGPT/Dot asynchronní
(rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“), povinná až před sloučením/nasazením.

## 0. Hypotéza, mechanismus, novost
- **Mechanismus (kotvení):** obchodníci používají maximum za posledních 52 týdnů jako referenční bod; když se cena k němu
  přiblíží, nové informace se zapracují pomalu a **první průraz** nad roční maximum je následován pokračováním (George–Hwang 2004,
  Li–Yu 2012 — akcie; u kryptoaktiv zde neověřeno). Navíc průraz ročního maxima láká pozornost (žebříčky „new high“).
  **Očekávaný směr (zmrazen ex ante): po čerstvém průrazu ročního maxima je výnos mince v dalších 3 dnech vyšší než výnos
  zbytku univerza.**
- **Událost pro den D a minci s:** `raw(s, D)` = `C(D−1) > max C(D−366 … D−2)` (spot 1d close Binance, jen přítomné dny),
  pokud je historie platná: první spot 1d den mince ≤ D−366 a v okně D−366 … D−2 je ≥ 330 přítomných closů; jinak `raw = False`.
  `fresh(s, D)` = `raw(s, D)` ∧ `raw(s, D−k) = False` pro všechna k = 1 … 30 (první průraz po ≥ 30 dnech bez průrazu).
  Vše z dat ≤ D−1 23:59:59 UTC; `raw` nezávisí na členství v univerzu (PIT, jen minulé closy).
- **Plán kroku 1 (jen informace; zmrazí se vlastním PROTOCOL.md až po GO, před cenami):** D 00:05 UTC long USDT-M perp každé
  `fresh` mince z PIT top-20, short rovnovážný koš ostatních platných členů (dolarově neutrální), držení 3 dny (D 00:05 → D+3 00:05),
  povinně šablona XS časové knihy (`research/xs_ledger`, PR #192 r4 `1d9237f6`, zmrazený `gross_cap`), náklady 0,095 % + 0,02 %
  na stranu ×1/×2/×3, skutečný funding, G0 hrubě ≥ 3× náklad a NW t ≥ 2, holdout až po validaci, DSR s N 496 + počet variant.
  Jedna varianta, bez ladění okna (365 d), resetu (30 d), držení (3 d) ani univerza.
- **Novost (P4):** registr, inventář 110, TEST_LOG a IDEAS — **0 shod** pro `52`-týdenní / roční maximum / kotvení / `anchor`.
  Nejbližší zamítnuté rodiny: XS_MOMENTUM LB56 (PR #35, NO-GO), VOL_BREAKOUT denní rozpětí BTC/ETH (PR #15), K9 kulatá čísla
  (PR #43/#49), komprese/breakout z #162 (ZAMÍTNUTO jako duplicita), XS_ABNORMAL_VOLUME (PR #135), krátkodobá reverze (ret1d
  kontrola). Proto §5 vyžaduje, aby události **nebyly** převážně tytéž mince jako long noha těchto rodin (P5).
- **P2** horizont 3 d; **P3** bezplatný zdroj Binance Vision (každý zip ověřen `.CHECKSUM`, SHA-256 do `run/sources.json.gz`);
  **P5** bez holdu (funding není vstupem).
- **Levný preflight (doporučení Dot PR193-RESULT, před během):** formační dny 2020-01-01 … 2026-11-30 = 2526; vývoj 2021 dní
  (do 2025-07-13), holdout 505 dní (od 2025-07-14). Horní mez nepřekrývajících se 3denních bloků: vývoj 673 (≥ 300 ✔), holdout
  168 (≥ 75 ✔) ⇒ P1 je dosažitelné jen tehdy, když událost padne aspoň do ≈ 45 % bloků v obou segmentech. Spot historie od 2017
  (closy pro roční okno D0 od 2018-12-31) ⇒ délka zdroje P1 nevylučuje. Skutečný počet rozhodnou data (předem známé riziko:
  medvědí 2022 a holdout 2025-07 … 2026-11 mohou mít málo průrazů).

## 1. Data a PIT univerzum — jako XS_REALIZED_SKEW krok 0 DODATEK 1 (`research/xs_rskew_step0/audit.py`, FROZEN `a5d030fa`)
- Importované beze změny: `R.universe_pit` (top-20 spot USDT podle Σ quote volume D−30 … D−1, 30 přítomných dní, jen kandidáti,
  jejichž některý perp má 1d svíčku **D−1** s quote volume > 0 — filtr před pořadím), `R.parse_1d`, `R._fetch_1d` (perp 1d),
  `R.perp_ok`, `R.daily_features`, `R.survivorship` a přes ně `A.s3_list`, `A.fetch_zip`, `A.month_keys`, `A.perp_for`,
  `A.eligible_spot`, `A.segment`, `A._months`.
- **Spot 1d všech kandidátů 2018-11 … 2026-11** (o 12 měsíců dřív než šablona, kvůli ročnímu oknu); perp 1d 2019-11 … 2026-11.
- **Survivorship:** výčet z S3 výpisu Vision (ponechává ukončené symboly); S_del = symboly, které byly v univerzu ≥ 1 den a jejichž
  spot 1d končí ≤ 2026-10-31.

## 2. Platný člen v den D (vše z dat ≤ D−1 23:59:59 UTC)
Člen univerza s platnou historií (§0: první den ≤ D−366, ≥ 330 closů v D−366 … D−2), přítomným `C(D−1)`, `C(D−57)` a
`R.perp_ok`. Kontroly pro P5: `ret56 = ln(C(D−1)/C(D−57))` (momentum LB56 dle PR #35), `ret1d` a `av` z `R.daily_features`
(None ⇒ člen zůstává platný, den se do podílu dané kontroly nepočítá). Událost člena = `fresh(s, D)`.

## 3. Denní stav
univerzum < 20 ⇒ `univ_lt20`; platných členů < 16 ⇒ `incomplete`; jinak **způsobilý den** (remízy se u binární události neřeší).
Událostní den = způsobilý den s ≥ 1 `fresh` platným členem.

## 4. Statistiky
- Počty dní podle stavu, způsobilé dny, událostní dny, počet událostí (člen-dní) — zvlášť vývoj / holdout.
- **N_eff = počet nepřekrývajících se 3denních bloků:** chronologicky přes událostní dny daného segmentu; den d se započte, je-li
  d ≥ `next_free`, a nastaví `next_free = d + 3`. (Konzervativnější než počet různých dní; výnosy překrývajících se držení
  nejsou nezávislé.) Popisně: počet různých událostních dní.
- **Překryv (P5):** pro každou událost (člen, D) s dostupnou kontrolou k ∈ {ret56, ret1d, av}: zda je člen mezi 5 nejvyššími
  hodnotami k mezi platnými členy dne D s dostupnou k (remíza na 5. místě ⇒ člen se počítá jako v top-5). Podíl událostí v top-5
  zvlášť pro každou k (vývoj + holdout dohromady; popisně i jen vývoj). Popisně průměrný percentil události v k.
- Survivorship: S_del, členo-dny ukončených symbolů a z nich platné; události ukončených symbolů.

## 5. Brány (bez ladění, jediné vyhodnocení; první selhání v tomto pořadí rozhoduje)
1. **D2 survivorship:** S_del ≥ 5, jinak **BLOCKER_SURVIVORSHIP**.
2. **P1 power:** N_eff vývoj ≥ 300 **a** holdout ≥ 75, jinak **POWER_NO-GO**.
3. **P5 překryv:** podíl událostí v top-5 < 0,5 pro všechny tři kontroly (žádná dostupná událost = selhání), jinak
   **OVERLAP_NO-GO** (událost je převážně long noha zamítnutého momentum / krátkodobého / objemového signálu).
4. Vše ✔ ⇒ **GO_FREEZE_PROTOCOL** (jen zmrazení PROTOCOL.md kroku 1 před cenami po D; není důkaz hrany).
Jinak STOP bez variant (jiné okno, jiný reset, jiné držení, ATH místo ročního maxima, jiné univerzum).

## 6. Reprodukovatelnost
`run/panel.csv.gz` (D, seg, rank, sym, valid, raw, fresh, ret56, ret1d, av) ⇒ `audit.py recount` nezávisle (čistý Python, bez
numpy) přepočte způsobilé a událostní dny, N_eff obou segmentů a tři podíly překryvu a porovná s `run/step0.json` (tolerance
1e−9); neshoda ⇒ job selže. `run/sources.json.gz` = SHA-256 výpisů a všech zipů. Hash protokolu, `audit.py`, testů, workflow a
importovaných modulů v `FROZEN.sha256` (kontrola v Actions před stažením dat). RESULTS.md píše Claude. Bez merge/deploy/LIVE.
