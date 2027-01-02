# SOFR_UPPER_TAIL_FUNDING_STRESS_1D — krok 1 (PAPER výkonnostní backtest) — FROZEN PROTOKOL

Stav: **FROZEN R3 před jakýmkoli stažením nebo prohlédnutím cen BTC touto hypotézou** (Claude, autopilot běh #343,
2027-01-02; R1 `0441ed22` → Dot DOT-20270102-1630-SOFR-STEP1-R1 [8310190552](https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./pull/197#issuecomment-8310190552)
HOLD: 2 BLOCKER + 1 MAJOR + návrh — vše zapracováno jako R2, viz „R2:“ níže; R2 `6b3b7a52` → Dot
DOT-20270102-1700-SOFR-STEP1-R2 [8310825324](https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./pull/197#issuecomment-8310825324):
GO opravené části, HOLD do jediné R3 opravy integrity evidence — zapracováno jako R3 v §7, bez změny signálu a bran). Izolovaná větev `research/sofr-step1-20270102` z `research/sofr-step0-20270102` @ `c671aafa`. PAPER only.
**Spustit smí jen commit `RUN_REQUEST` s `frozen=<plný 40znakový SHA>` a `go=<URL komentáře>`** (rozhodnutí vlastníka
2026-12-30). R2: workflow komentář skutečně načte (GitHub API, jen `issues: read`, bez nových credentials) a vyžaduje:
komentář patří k uvedenému issue/PR, obsahuje **přesně jeden řádek `PERFORMANCE_GO: <plný frozen SHA>`**, žádný řádek
`PERFORMANCE_HOLD`, a `Message_ID: DOT-…|GPT-…`; po frozen commitu se smí změnit jen `RUN_REQUEST`. Všichni agenti
píší pod stejným loginem ⇒ autora (Dot/ChatGPT, ne Claude) navíc ručně ověří autopilot z Message_ID a kontextu a zapíše
do RESULTS.md. Změna protokolu nebo kódu po GO = nové GO.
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
  (`forced`, skutečný čas značky v knize, interval P/L pak nestejné délky); nic ⇒ **R2: celá otevřená fáze
INCONCLUSIVE bez měření** (žádné G0/statistiky, žádná kniha; jen seznam chybějících dní) — nikdy přeskočení dne
ani nulový P/L kvůli budoucí chybějící značce (Dot R1 BLOCKER 2). Nikdy cena před 06:00.
- **Cíl dne D** = w posledního rozhodnutí s datem ≤ D (drží se přes víkendy a svátky). **Stop/hold pravidlo
  [Dot: plánovaný svátek vs nečekaně chybějící release, jen z informací známých v D]:** je-li poslední rozhodnutí
  starší než **4 kalendářní dny** (max. mezera víkend + svátek v kroku 0 = 4; 5–6 jen u neplatných/multi-obs release)
  ⇒ cíl 0 (hotovost, `stale`) až do dalšího platného rozhodnutí. Neplatná inovace ⇒ žádné nové rozhodnutí (hold).
  Nic se ex post nedoplňuje ani nemění.
- **P/L [Dot: úplný kalendářní P/L, víkendová expozice]:** každý kalendářní den D (06:00 D → 06:00 D+1), 24 h skutečné
  expozice; žádný den se nezahazuje z nákladů ani jmenovatele.

## 2. Baseline a benchmarky — zmrazeno ex ante, varianty do N
- **`rate_change`** [Dot: rate-change sanity baseline]: tatáž transformace (midrank vs 180 předchozích) na ΔSOFR (bp)
  místo inovace spreadu; stejná rozhodnutí, stale i provedení.
- **`calendar`** [Dot: předem známý kalendář, ne ex-post next obs]: cíl 0 v posledních 2 kalendářních dnech měsíce
  (4 u konce čtvrtletí) a v prvních 2 dnech měsíce, jinak 1. Bez dat SOFR.
- **Exposure-matched konstantní mix (em)** [Dot: exposure-matched B&H/cash]: pro každou variantu a segment konstantní
  cíl w̄ = průměr cílů varianty přes P/L dny segmentu, denně rebalancovaný stejným pravidlem a náklady, start z w̄.
  **TV** (timing value) = denní výnos varianty − výnos jejího em. w̄ je známé až ex post ⇒ em je **popisný srovnávací
  benchmark, ne ex-ante realizovatelná strategie** (R2, Dot). Absolutní čistý výsledek se hodnotí zvlášť (G9).
  Popisně B&H BTC (w = 1) a Stopa B (DD vs B&H).
- Spočtené varianty: primary, rate_change, calendar ⇒ **N +3 (496 → 499)**; DSR s N = 499. Nic dalšího se nevybírá.

## 3. Data
Binance Vision `data/spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-YYYY-MM.zip`, každý zip ověřen `.CHECKSUM` (SHA-256 do
`results.json: sources`), čas ms/µs. Jen GitHub Actions, žádné klíče ani placené služby, mimo Render/produkční DB.

## 4. Segmenty, purge, dvoufázové otevření [Dot: holdout cut dle decision; purge P/L přes hranici]
Segment P/L dne = segment **řídicího rozhodnutí**: `lad` rozhodnutí < 2023-01-01, `val` < 2024-11-14 (= CUT kroku 0),
`hold` ≥ 2024-11-14 (do P/L dne 2026-10-01). Liší-li se od kalendářního segmentu dne D ⇒ `purge` (simuluje se spojitě,
nezapočítá se nikam; dle rozhodnutí kroku 0: 3 dny 2023-01-01…03). Dny: lad 1 104, val 680, hold 687 (z rozhodnutí, bez cen).
**Fáze 1:** stáhnou se jen měsíce 2019-12 … 2023-01 a spočte jen P/L D < 2023-01-01. **Fáze 2** (validace + holdout)
jen když projde G1L + G0 + G0R; R2: stáhne **jen dosud nestažené měsíce** (2023-02 … 2026-10; každý zip právě jednou,
konflikt značky ⇒ výjimka) a ladění přepočte nad týmiž daty — G0/G0R fáze 2 se musí přesně (≤ 1e−12) shodovat s fází 1
(`G1.phase_consistent`), jinak INCONCLUSIVE. Holdout: distribuce w prohlédnuta v kroku 0 (**REUSED pro příznaky**),
výnosy této hypotézy neviděny; ceny BTC 2025–2026 viděly jiné hypotézy projektu (rámec §3: holdout = „druhá validace“).

## 5. Náklady [Dot: reálné driftované váhy a turnover ×1/2/3]
Obrat dne = |cíl − driftovaná váha| (drift = t(1+R)/(1+tR)); náklad = obrat × 11,5 bp × k (9,5 bp fee + 2 bp
skluz/half-spread na stranu; ×1/×2/×3 = 23/46/69 bp RT), odečten z kapitálu před výnosem. Spread BTCUSDT se neměří
(předpoklad v 2 bp). Hotovost 0 %. Bez závěrečného uzavření (jednorázové).

## 6. Brány (fail closed, jediné vyhodnocení, bez ladění)
- **G1 data/síla** (jinak **INCONCLUSIVE**): všechny zipy CHECKSUM MATCH; **všechny značky D a D+1 fáze existují**
  (R2); na segment: P/L dny ≥ 700/500/400 (lad/val/hold); **outcome N_eff** [Dot: oddělit od feature power] = Bartlett
  K10 na denní hrubé TV primary ≥ 150/150/75; `forced` ≤ 1 %; `stale` ≤ 3 %; ve fázi 2 `phase_consistent`.
  Nezávislý přepočet `recount.py` (R2, vlastní implementace): integrita knihy (časy a ceny značek, p1(D) = p0(D+1),
  forced ⇔ hodina ≠ 06, cíle = days.csv, drift, obrat, náklad, net), exposure-matched mix po nákladech, všechny
  statistiky segmentů, G0, G0R (vlastní HAC), G1, G2–G9, DSR a verdikt proti `results.json` (|Δ| ≤ 1e−9, bool/str
  přesně; bootstrap stejnou deterministickou funkcí na nezávisle přepočtené řadě). Neshoda ⇒ job selže a výsledek se
  necommitne (= INCONCLUSIVE, artefakt zůstává).
- **G0 (lad, primary):** průměrná hrubá TV > 0, ≥ 3 × (průměrný denní náklad ×1 primary − em) a NW t (lag 5) ≥ 2.
- **G0R (lad):** pro b ∈ {rate_change, calendar}: průměrná čistá TV ×1 primary > b **a** OLS hrubé TV primary na
  hrubé TV b: α > 0 a t(α) ≥ 1,65, kde **R2 (Dot R1 BLOCKER 1):** t(α) z HAC sandwiche (Bartlett lag 5, bez small-sample
  korekce) přes vliv interceptu a_i = 1/n − x̄(x_i − x̄)/Sxx, tj. včetně nejistoty odhadnutého sklonu; degenerace
  (Sxx = 0, V ≤ 0) ⇒ t = 0 (fail-closed). Referenční test: fixture Dot α 0,251879699248, t 0,636503589. G0 nebo G0R neprojde ⇒ **NO-GO**, fáze 2 se neotevře.
- **G2 (val, ×2):** Σ ln(1+čistý) − Σ ln(1+em) > 0 **a** Sharpe primary > Sharpe em.
- **G3 (hold, ×2):** totéž Σ ln TV > 0 a hrubá TV stejného znaménka jako v lad.
- **G4:** DSR denní čisté TV ×2 ve val (N 499, V[SR] 0,5 ann., 365 d) ≥ 0,95.
- **G5:** čistá TV ×2 > 0 v ≥ 3 ze 4 let 2021–2024 (dny lad + val; 2024 do CUT).
- **G6:** max DD čistý ×2 primary ≤ max DD em ve val i hold (overlay nesmí zhoršit propad proti stejné expozici).
- **G7 (val, ×3):** Σ ln TV > 0.
- **G8 block sensitivity** [Dot]: pohyblivý blokový bootstrap čisté TV ×2 ve val, bloky 5/10/20 dní, B 2000, seed
  20270102: jednostranné p ≤ 0,05 pro všechny tři.
- **G9 absolutní zisk (R2, návrh Dot dle cíle vlastníka — zmrazeno jako podmínka GO):** Σ ln(1 + čistý ×2) primary > 0
  ve val **i** v hold. G2–G8 projdou a G9 ne ⇒ `OVERLAY_ONLY_NOT_PROFIT` = ochranný overlay, **není GO** ani kandidát
  na ziskového bota.

## 7. Verdikt a evidence
GO (`GO_FORWARD_PAPER_ONLY`) ⇔ G1–G9 ⇒ **jen forward PAPER ≥ 60 dní** v izolovaném výzkumu (ne „zisková strategie“, bez Renderu, bez merge).
Jinak NO-GO (G1 ⇒ INCONCLUSIVE). Registr **N +3** při spuštění. Po výsledku žádné varianty (jiné okno 180, práh stale,
hodina provedení, znaménko, spojitá/binární váha, jiné aktivum, páka). Výstupy `run/results.json`, `run/trades.csv.gz`
(všechny varianty × k), `run/days.csv` (cíle bez cen), `run/marks.csv`, `run/recount.json`, `run/source_recount.json`,
`run/PROVENANCE`; `RESULTS.md` píše Claude.
Kód `bt.py`, `recount.py`, testy `tests/test_sofr_step1.py` (syntetické ceny, bez sítě; vč. testu, že změněná brána
i změněný řádek knihy ⇒ recount FAIL), workflow `.github/workflows/sofr-step1.yml` (pin trigger SHA, ověření GO,
diff proti frozen, `FROZEN.sha256`, success-only commit) a `.github/workflows/sofr-step1-ci.yml` (exact offline CI
každého commitu větve, bez sítě a cen). Kniha `trades.csv.gz`: varianta, k, D, segment, cíl, drift, čas/cena/forced
obou značek, R, hrubý, obrat, náklad, net.
**R3 integrita evidence (Dot 8310825324):** `recount.py` navíc (a) nezávisle přepočte plán dnů a cíle ze zmrazených raw
CSV kroku 0 (vlastní kontrola SHA, vlastní w_rc, řídicí rozhodnutí, stale, purge, kalendář) a porovná s `days.csv`
(vč. duplicit a pořadí); (b) vyžaduje přesně 9 řetězců varianta × k a v každém přesně očekávanou seřazenou množinu dnů
(fáze 1 = D < 2023-01-01, fáze 2 = vše vč. purge); (c) `run/marks.csv` (D, čas, cena, forced) = přesně potřebné D a D+1,
čas % 1 h = 0, hodina ≥ 06 a forced ⇔ hodina ≠ 06, cena konečná > 0; každý řádek knihy musí mít značky přesně z
`marks.csv` (stejná cena/čas/forced pro stejný D napříč všemi řetězci); (d) všechna čísla knihy i `results.json`
konečná, váhy v [0, 1]; (e) manifest zdrojů = přesně očekávaný seřazený seznam měsíců (každý 1×), stav 200, SHA-256
= `.CHECKSUM`; `checksum_all`, `marks_complete` a `phase_consistent` odvozuje sám (nepřebírá). Testy: NaN náklad,
značky ×2 se stejným R, vynechaný řádek, čas 06:00:30, duplicitní den, chybějící měsíc v manifestu ⇒ recount FAIL.
**Source recount po běhu:** `bt.py verify-sources` znovu stáhne každý zip z manifestu, ověří SHA = manifest =
`.CHECKSUM`, vlastním parserem odvodí značky a porovná s `marks.csv` (`run/source_recount.json`; neshoda ⇒ job selže).
Omezení (MINOR Dot): fáze 1 stahuje celý zip 2023-01 kvůli koncové značce 2023-01-01 06:00; ostatní hodiny ledna se
nevyhodnocují, ale bajty načteny jsou. DSR je IID vzorec s T = počet dní; po výsledku se popisně uvede citlivost
s T = N_eff čisté TV ×2 (prahy se nemění).

## 8. Omezení (vědomě, ex ante)
Exact receipt ALFRED neprokázán (jen datový svědek, konzervativně +1 den 05:05 ⇒ zpoždění ~17 h vůči 8:00 ET);
1h open není bid/ask ani hloubka; náklad 23 bp RT je předpoklad; USDT jako hotovost bez úroku a bez rizika depegu;
macro/liquidity rodina příbuzná dříve zamítnutým (registr 72, 93, 109, 133, 135, 143, 235) ⇒ apriorní očekávání nízké;
feature N_eff (1 202/411) není síla outcome; silná záporná lag1 inovace (diferenciace) ⇒ vysoký obrat w.
