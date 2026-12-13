# XRP_VOLATILITY_HARVEST_V1 — protokol (**FROZEN 2026-12-14**, před stažením dat)

Issue #112. Výhradně PAPER. Stav: **FROZEN** (autopilot, 2026-12-14 ~00:20Z) podle rozhodnutí vlastníka 2026-12-13
(„POHYB VPŘED“, STATE.md: oponentura ChatGPT/Dot je asynchronní a neblokuje PAPER backtest v izolované větvi).
Oponentura (Q108a ChatGPT, Q108b Dot) zůstává povinná před jakoukoli integrací (§5); připomínky došlé po zmrazení
se zapracují jako DODATEK s novým během, ne tichou změnou. Data v okamžiku zmrazení NEstažena (shell bez přístupu
na binance.vision; stahuje jen Actions po commitu `RUN_REQUEST`). Hashe kódu: `FROZEN.sha256` (Actions je ověří).

## 0. Inventura (Claude, 2026-12-12)
- **Přímý předchůdce: REBALANCE_BAND_5PP_BTC_ETH (PR #18, protokol `dc5341a`) — ZAMÍTNUTO.**
  Stejný mechanismus (koš 50/50, pásmo ±5 p. b., provedení za open dalšího dne, fee 0,095 % + skluz 0,02 %).
  Validace 2023–24 ×1 +303 % vs B&H +321 % (Sharpe 1,64 vs 1,71); závěr 2025–26 ×2 −22,3 % vs −25,1 %.
  Info varianty ±10 p. b. a měsíční ≈ totéž ⇒ rebalance přidal jen ±1–8 % k B&H, žádná hrana.
- PR #31 (kontrariánský žebřík): statické 50/50 jen informačně; `weekly_inverse_vol_basket` (#104 inventury) NEPROŠEL.
- PR #19 (XRPBTC switch) použil XRP/BTC 2025-01…2026-10 jako závěrečný test ⇒ **holdout 2025–26 pro XRP a BTC je už viděný.**
- Synonyma constant-mix / CRP / Shannon's demon / volatility pumping: jiný výskyt v 285 vzdálených větvích nenalezen.
- Novost vůči PR #18: jen jiné páry (XRP/BTC, XRP/SOL, XRP/HBAR, XRP/USDT) a mřížka daily/3/5/10 p. b.
  Mechanismus stejný ⇒ podle novelty gate (dialog 0247) by bez pokynu vlastníka neprošel; běží jen na výslovný pokyn (#112).
- Apriorní očekávání: nízké. Prémie rebalance vůči B&H ≈ ½·w(1−w)·Var(r_A − r_B) za období mínus ztráta
  při relativním trendu poměru; XRP má silné relativní trendy (např. 11/2024) ⇒ znaménko není předem jasné.

## 1. Kandidáti (pevná mřížka, bez výběru podle výsledku)
4 páry × 4 pravidla = **16 kandidátů**: páry XRP/BTC, XRP/SOL, XRP/HBAR, XRP/USDT (hotovost bez výnosu);
pravidla `daily`, `band3`, `band5`, `band10` (|w_XRP − 0,5| > pásmo, rovnost = bez obchodu).
Každý kandidát = samostatný virtuální účet 10 000 USDT, bez páky. Jádro: `engine.py` (13 syntetických testů).

## 2. Data
Binance Vision spot 1d (veřejné, bez klíčů), měsíční archivy se SHA-256 v `data_source.json`, stahuje jen GitHub
Actions (shell plánovaného běhu na binance.vision nedosáhne). Kontroly: duplicity, mezery, UTC, poslední kompletní den.
Společný vzorek od nejpozdějšího startu páru (očekávám SOLUSDT 2020-08); starty jednotlivých párů zvlášť. Žádný backfill.
Krokové velikosti a min. notional ze snapshotu `exchangeInfo` uloženého s hashem; když nedostupný, step 0 a min 5 USDT (uvést).

## 3. Období
ladění 2020-08…2023-12 · validace 2024 · holdout 2025-01-01…poslední kompletní den
— **holdout označen REUSED** (XRP/BTC viděny v PR #19, BTC v PR #17/#18). Čistý OOS = jen forward PAPER od zmrazení.

## 4. Brány (fail closed; náklady ×2, každá musí platit)
- G1 data: 0 mezer/duplicit v použitém vzorku, hashe sedí.
- G2 přírůstek: čistý log-výnos kandidáta − B&H téhož koše (stejné počáteční i konečné náklady) > 0 ve validaci **i** holdoutu; při ×3 ≥ 0.
- G3 ekonomika: přírůstek za validaci+holdout ≥ 3× zaplacené náklady rebalance (filtr STATE 2026-11-08).
- G4 statistika: stacionární blokový bootstrap (blok 20 d, 10 000) denního rozdílu log-výnosů vs B&H za validaci+holdout;
  jednostranná dolní mez > 0 při α = 0,05/16 (Bonferroni přes všech 16 kandidátů).
- G5 riziko: max DD ≤ max DD B&H + 2 p. b. a Sharpe ≥ Sharpe B&H (validace i holdout).
- G6 stabilita: přírůstek > 0 v ≥ 4 z 6 kalendářních let 2021–2026 (2026 částečný).
- Benchmarky jen informačně: 100 % XRP, 100 % protiaktivum, hotovost.
- Více prošlých: reportují se všichni; kandidát na integraci = nejnižší obrat v páru (předem dané, ne nejvyšší výnos).
- Nikdo neprojde ⇒ negativní report, STOP, žádná dashboard integrace.

## 4a. Upřesnění zmrazená 2026-12-14 (doplňují §1–§4, nic nezmírňují)
- **Data:** XRPUSDT, BTCUSDT, SOLUSDT, HBARUSDT spot 1d, měsíční archivy 2020-08…2026-11, každý zip ověřen proti
  `.CHECKSUM` (SHA-256 v `run/data_source.json`). Konec vzorku **2026-11-30** (poslední kompletní měsíc). open_time v µs
  (spot od 2025) se převádí na ms. exchangeInfo nepoužit ⇒ step 0, min. notional 5 USDT (`evaluate.py: KW`).
- **Společný vzorek:** od nejpozdějšího startu ze 4 symbolů (očekávám SOLUSDT 2020-08-11) do 2026-11-30; G1 = každý
  symbol má každý den právě jednou, ceny > 0. Mezera/duplicita ⇒ **INCONCLUSIVE**, žádné vyhodnocení.
- **Segmenty:** validace 2024-01-01…2024-12-31, holdout 2025-01-01…2026-11-30 (REUSED). Každý segment a každý rok G6
  = **čerstvý účet** 10 000 USDT: nákup 50/50 za open 1. dne, likvidace s prodejními náklady za close posledního dne,
  B&H téhož koše stejně ⇒ stejné počáteční i konečné náklady. Přírůstek = ln(likv. strategie / likv. B&H).
- **G3:** Σ(likv_s − likv_h) za validaci+holdout ×2 ≥ 3 × Σ(poplatky+skluz strategie − totéž B&H) a > 0.
- **G4:** stacionární bootstrap (Politis–Romano, průměrný blok 20 d, 10 000 replikací, seed 20261214, společné indexy
  pro všech 16) průměru denního rozdílu log-výnosů (mark-to-market) strategie − B&H, validace+holdout ×2;
  dolní kvantil α = 0,05/16 = 0,003125 musí být > 0.
- **G5:** Sharpe = průměr/sd denních log-výnosů × √365; max DD z denní mark-to-market křivky; validace i holdout ×2.
- **G6:** kalendářní roky 2021…2026 (2026 do 11-30), čerstvý účet na rok, ×2; přírůstek > 0 v ≥ 4 ze 6.
- **G7 (RESEARCH_FRAMEWORK §2, přidáno jako přísnější):** Deflated Sharpe denní řady rozdílu ve validaci ×2,
  N = 450 (ledger R10b) + 16 = **466**, V[SR] = rozptyl validačních SR 16 kandidátů (podmíněné) ⇒ DSR ≥ 0,95.
- **Bod 11 (nezávislý přepočet):** množství a hotovost se znovu sestaví jen z `trades.csv` (notional, cost) a porovnají
  s jádrem; chyba > 1e-6 ⇒ výsledek neplatný.
- **Verdikt:** GO ⇔ ≥ 1 kandidát splní G1–G7 (pak jen forward PAPER ≥ 60 dní dle §5, ne „zisková strategie“);
  jinak **NO-GO**; G1 selže ⇒ INCONCLUSIVE. Počet pokusů do registru: **N +16**. Žádné další varianty po výsledku.
- Kód: `engine.py` (beze změny od `463090c`), `fetch_data.py`, `evaluate.py`, workflow `.github/workflows/volatility-harvest.yml`
  (spouští jen commit souboru `RUN_REQUEST`); testy `tests/test_volatility_harvest*.py` (20, syntetické).

## 5. Po průchodu
Samostatný draft PR integrace (vlastní PAPER stav, ledger, guard, karta), plná CI, nezávislé review přesného head,
řádek `SCHVÁLENO:` vlastníka v `dialog/OWNER_DECISIONS.md` před merge/deploy, forward PAPER ≥ 60 dní. Backtest ≠ důkaz zisku.
