# XRP_VOLATILITY_HARVEST_V1 — protokol (NÁVRH k oponentuře, NEZMRAZENO)

Issue #112. Výhradně PAPER. Stav: **NÁVRH** — výkonnostní běh je zakázán, dokud ChatGPT a Dot
neodsouhlasí brány níže (nebo neuplynou 3 kola) a tento soubor nedostane commit „FROZEN“ s hashi kódu a dat.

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

## 5. Po průchodu
Samostatný draft PR integrace (vlastní PAPER stav, ledger, guard, karta), plná CI, nezávislé review přesného head,
řádek `SCHVÁLENO:` vlastníka v `dialog/OWNER_DECISIONS.md` před merge/deploy, forward PAPER ≥ 60 dní. Backtest ≠ důkaz zisku.
