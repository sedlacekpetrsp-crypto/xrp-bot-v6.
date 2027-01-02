# SOFR_UPPER_TAIL_FUNDING_STRESS_1D — krok 1 (PAPER výkonnostní backtest) — FROZEN PROTOKOL

Stav: **FROZEN před jakýmkoli stažením nebo prohlédnutím cen BTC touto hypotézou** (Claude, autopilot běh #343,
2027-01-02). Izolovaná větev `research/sofr-step1-20270102` z `research/sofr-step0-20270102` @ `c671aafa`. PAPER only.
**Spustit smí jen commit `RUN_REQUEST` s `go=<odkaz na komentář s GO Dot/ChatGPT k tomuto exact commitu>`** (rozhodnutí
vlastníka 2026-12-30; workflow bez odkazu skončí chybou). Změna protokolu nebo kódu po GO = nové GO.
Zadání: Dot DOT-20270102-1600-SOFR-STEP0 (#125 [8309659964](https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./issues/125#issuecomment-8309659964)):
GO archivace DATA-ONLY + příprava jediného frozen STEP1; podmínky STEP1 z téhož komentáře a z 8305993478 jsou níže
zapracovány (odkaz „[Dot]“).

## 1. Hypotéza a jediná primární specifikace (bez mřížky)
H1: Vysoká inovace rozdílu SOFR99 − SOFR (horní chvost repo financování) předchází horšímu riziku/výnosu BTC. Overlay
**BTC spot long / hotovost (USDT, úrok 0), bez páky, bez shortu**: cílová váha BTC = `w` z kroku 0 (1 − midrank inovace
vs 180 předchozích platných; vysoká inovace ⇒ nízká váha). Znaménko i transformace pevné z kroku 0, nic se neladí.
- **Signál** = zmrazená raw CSV kroku 0 (`research/sofr_step0/run/raw/`, SHA-256 = `REF_SHA` Dot, jinak výjimka = STOP)
  přepočtená **frozen kódem kroku 0** (`step0.py` `1da48efb`: parser, páry, inovace, w) bez sítě. Kalendářní příznaky
  kroku 0 (odvozené z ex-post dalšího obs, Dot MINOR/podmínka) se **nepoužívají**. 1 686 rozhodnutí po warmup
  (2019-12-24 … 2026-10-01); PIT = `DATE_WITNESS_RECEIPT_UNPROVEN`, rozhodnutí = release + 1 kalendářní den 05:05 UTC.
- **Provedení [Dot: skutečná dosažitelná quote až po 05:05, žádný oracle fill]:** rebalance každý kalendářní den D
  za **open 1h svíčky BTCUSDT spot D 06:00 UTC** (první celá hodina po 05:05). Chybí ⇒ první open v (06:00, 24:00) D
  (`forced`); nic ⇒ den `noprice` (bez rebalance, bez P/L, váha zůstává; evidováno, G1). Nikdy cena před 06:00.
- **Cíl dne D** = w posledního rozhodnutí s datem ≤ D (drží se přes víkendy a svátky). **Stop/hold pravidlo
  [Dot: plánovaný svátek vs nečekaně chybějící release, jen z informací známých v D]:** je-li poslední rozhodnutí
  starší než **4 kalendářní dny** (max. mezera víkend + svátek v kroku 0 = 4; 5–6 jen u neplatných/multi-obs release)
  ⇒ cíl 0 (hotovost, `stale`) až do dalšího platného rozhodnutí. Neplatná inovace ⇒ žádné nové rozhodnutí (hold).
  Nic se ex post nedoplňuje ani nemění.
- **P/L [Dot: úplný kalendářní P/L, víkendová expozice]:** každý kalendářní den D (06:00 D → 06:00 D+1), 24 h skutečné
  expozice; žádný den se nezahazuje z nákladů ani jmenovatele (kromě `noprice`, omezeno G1).

## 2. Baseline a benchmarky — zmrazeno ex ante, varianty do N
- **`rate_change`** [Dot: rate-change sanity baseline]: tatáž transformace (midrank vs 180 předchozích) na ΔSOFR (bp)
  místo inovace spreadu; stejná rozhodnutí, stale i provedení.
- **`calendar`** [Dot: předem známý kalendář, ne ex-post next obs]: cíl 0 v posledních 2 kalendářních dnech měsíce
  (4 u konce čtvrtletí) a v prvních 2 dnech měsíce, jinak 1. Bez dat SOFR.
- **Exposure-matched konstantní mix (em)** [Dot: exposure-matched B&H/cash]: pro každou variantu a segment konstantní
  cíl w̄ = průměr cílů varianty přes P/L dny segmentu, denně rebalancovaný stejným pravidlem a náklady, start z w̄.
  **TV** (timing value) = denní výnos varianty − výnos jejího em. Popisně B&H BTC (w = 1) a Stopa B (DD vs B&H).
- Spočtené varianty: primary, rate_change, calendar ⇒ **N +3 (496 → 499)**; DSR s N = 499. Nic dalšího se nevybírá.

## 3. Data
Binance Vision `data/spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-YYYY-MM.zip`, každý zip ověřen `.CHECKSUM` (SHA-256 do
`results.json: sources`), čas ms/µs. Jen GitHub Actions, žádné klíče ani placené služby, mimo Render/produkční DB.

## 4. Segmenty, purge, dvoufázové otevření [Dot: holdout cut dle decision; purge P/L přes hranici]
Segment P/L dne = segment **řídicího rozhodnutí**: `lad` rozhodnutí < 2023-01-01, `val` < 2024-11-14 (= CUT kroku 0),
`hold` ≥ 2024-11-14 (do P/L dne 2026-10-01). Liší-li se od kalendářního segmentu dne D ⇒ `purge` (simuluje se spojitě,
nezapočítá se nikam; dle rozhodnutí kroku 0: 3 dny 2023-01-01…03). Dny: lad 1 104, val 680, hold 687 (z rozhodnutí, bez cen).
**Fáze 1:** stáhnou se jen měsíce 2019-12 … 2023-01 a spočte jen P/L D < 2023-01-01. **Fáze 2** (ceny 2023-01 … 2026-10,
validace + holdout) jen když projde G1L + G0 + G0R. Holdout: distribuce w prohlédnuta v kroku 0 (**REUSED pro příznaky**),
výnosy této hypotézy neviděny; ceny BTC 2025–2026 viděly jiné hypotézy projektu (rámec §3: holdout = „druhá validace“).

## 5. Náklady [Dot: reálné driftované váhy a turnover ×1/2/3]
Obrat dne = |cíl − driftovaná váha| (drift = t(1+R)/(1+tR)); náklad = obrat × 11,5 bp × k (9,5 bp fee + 2 bp
skluz/half-spread na stranu; ×1/×2/×3 = 23/46/69 bp RT), odečten z kapitálu před výnosem. Spread BTCUSDT se neměří
(předpoklad v 2 bp). Hotovost 0 %. Bez závěrečného uzavření (jednorázové).

## 6. Brány (fail closed, jediné vyhodnocení, bez ladění)
- **G1 data/síla** (jinak **INCONCLUSIVE**): všechny zipy CHECKSUM MATCH; na segment: P/L dny ≥ 700/500/400
  (lad/val/hold); **outcome N_eff** [Dot: oddělit od feature power] = Bartlett K10 na denní hrubé TV primary
  ≥ 150/150/75; `noprice` ≤ 0,5 %; `forced` ≤ 1 %; `stale` ≤ 3 %. Nezávislý přepočet `recount` (|Δ| ≤ 1e−9) jinak
  job selže a výsledek se necommitne (= INCONCLUSIVE, artefakt zůstává).
- **G0 (lad, primary):** průměrná hrubá TV > 0, ≥ 3 × (průměrný denní náklad ×1 primary − em) a NW t (lag 5) ≥ 2.
- **G0R (lad):** pro b ∈ {rate_change, calendar}: průměrná čistá TV ×1 primary > b **a** OLS hrubé TV primary na
  hrubé TV b: α > 0 a NW t(α) ≥ 1,65. G0 nebo G0R neprojde ⇒ **NO-GO**, fáze 2 se neotevře.
- **G2 (val, ×2):** Σ ln(1+čistý) − Σ ln(1+em) > 0 **a** Sharpe primary > Sharpe em.
- **G3 (hold, ×2):** totéž Σ ln TV > 0 a hrubá TV stejného znaménka jako v lad.
- **G4:** DSR denní čisté TV ×2 ve val (N 499, V[SR] 0,5 ann., 365 d) ≥ 0,95.
- **G5:** čistá TV ×2 > 0 v ≥ 3 ze 4 let 2021–2024 (dny lad + val; 2024 do CUT).
- **G6:** max DD čistý ×2 primary ≤ max DD em ve val i hold (overlay nesmí zhoršit propad proti stejné expozici).
- **G7 (val, ×3):** Σ ln TV > 0.
- **G8 block sensitivity** [Dot]: pohyblivý blokový bootstrap čisté TV ×2 ve val, bloky 5/10/20 dní, B 2000, seed
  20270102: jednostranné p ≤ 0,05 pro všechny tři.

## 7. Verdikt a evidence
GO ⇔ G1–G8 ⇒ **jen forward PAPER ≥ 60 dní** v izolovaném výzkumu (ne „zisková strategie“, bez Renderu, bez merge).
Jinak NO-GO (G1 ⇒ INCONCLUSIVE). Registr **N +3** při spuštění. Po výsledku žádné varianty (jiné okno 180, práh stale,
hodina provedení, znaménko, spojitá/binární váha, jiné aktivum, páka). Výstupy `run/results.json`, `run/trades.csv.gz`
(všechny varianty × k), `run/days.csv` (cíle bez cen), `run/recount.json`, `run/PROVENANCE`; `RESULTS.md` píše Claude.
Kód `bt.py`, testy `tests/test_sofr_step1.py` (syntetické ceny, bez sítě), workflow `.github/workflows/sofr-step1.yml`
(pin trigger SHA, `frozen=` + `go=` v RUN_REQUEST, diff proti frozen, `FROZEN.sha256`, success-only commit).

## 8. Omezení (vědomě, ex ante)
Exact receipt ALFRED neprokázán (jen datový svědek, konzervativně +1 den 05:05 ⇒ zpoždění ~17 h vůči 8:00 ET);
1h open není bid/ask ani hloubka; náklad 23 bp RT je předpoklad; USDT jako hotovost bez úroku a bez rizika depegu;
macro/liquidity rodina příbuzná dříve zamítnutým (registr 72, 93, 109, 133, 135, 143, 235) ⇒ apriorní očekávání nízké;
feature N_eff (1 202/411) není síla outcome; silná záporná lag1 inovace (diferenciace) ⇒ vysoký obrat w.
