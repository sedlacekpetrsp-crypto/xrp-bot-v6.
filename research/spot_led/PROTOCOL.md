# Spot-led price discovery (spot → perp, 5m) BTC/ETH/XRP — předem registrovaný protokol (2026-11-06)

Hypotéza `H-20261106-3` z `automation/IDEAS.md` (externí podnět vlastníka). Výhradně PAPER výzkum podle
`automation/RESEARCH_FRAMEWORK.md` v2. Zapsáno a commitnuto **před** prvním kódem, stažením dat i výsledkem.
Po prvním spuštění se pravidla, dělení ani kritéria nemění; povoleny jsou jen dodatky k načítání dat
zapsané před zobrazením jakékoli metriky.

## Odlišnost od otestovaného (částečný překryv — proto nízká priorita fronty)
- `flow_pressure` (zamítnuto, XRP 15m, PF 0,82): taker-buy podíl na spotu + objem + VWAP, obchod **spot** long.
  Zde: taker-buy podíl jen jako filtr; jádro je **nesoulad** spot vs perp téhož aktiva, obchod na **perpu**, obě strany.
- `btc_lead_lag` (zamítnuto, 1h): BTC vede XRP (mezi aktivy). Zde: spot vede perp **téhož** aktiva, 5m.
- `large_trade_followthrough`, `cross_exchange_residual`, `premium_recovery`: jiné pozorovatelné veličiny
  (velikost obchodu, rozdíl burz, hodinová prémie po extrému).

## Data (veřejná, bez klíčů; stahuje GitHub Actions — síť session je pro Binance blokovaná)
- Binance Vision spot 5m `data/spot/monthly/klines/<S>/5m/<S>-5m-YYYY-MM.zip` (sloupec 5 = objem báze,
  sloupec 9 = taker buy base volume) a USDT-M perp 5m `data/futures/um/monthly/klines/<S>/5m/<S>-5m-YYYY-MM.zip`,
  funding `data/futures/um/monthly/fundingRate/<S>/...`, BTCUSDT, ETHUSDT, XRPUSDT, 2020-01 … 2026-10.
- SHA-256 každého archivu do `data_source.json`. Svíčky se párují **jen přes shodný open time (UTC ms)**; µs časy
  (spot od 2025) se převedou na ms. Nic se nedoplňuje. Audit mezer: počet chybějících 5m časů na trh a měsíc a
  počet časů jen v jednom trhu do `results.json`. Chybějící archiv uvnitř období ⇒ chyba běhu (zastavit, dodatek).

## Pravidla (na každé aktivum zvlášť, společná equity 10 000 USDT)
- Signál po uzavření 5m svíčky s open time T (closes T+5m). Vyžaduje svíčky T a T−5m v obou trzích, objem spotu > 0.
  - podíl = taker_buy_base(T) / volume(T) na spotu;
  - r_spot = close_spot(T) / close_spot(T−5m) − 1; r_perp = close_perp(T) / close_perp(T−5m) − 1.
  - **LONG**: podíl > p_hi a r_spot > +0,20 % a r_perp < +0,10 %.
  - **SHORT**: podíl < p_lo a r_spot < −0,20 % a r_perp > −0,10 %.
- Vstup: perp **open svíčky T+5m** (nejbližší následující; chybí-li tato svíčka v perpu ⇒ signál zahodit).
- Výstup: perp open svíčky T+5m+držení. Chybí-li ⇒ první dostupný perp open po tomto čase, příznak `data_gap=1`.
- Max. 1 pozice na aktivum; signál během otevřené pozice se ignoruje (nový signál smí mít T+5m ≥ čas výstupu).
  Souběžně max. 3 pozice (1 na aktivum).
- Velikost: notional = 10 % realizované equity při vstupu, bez páky. Bez stop-lossu.
- Funding: událost s časem t, kde vstup < t < výstup ⇒ cash flow = −strana × sazba × qty × perp open svíčky v t.

## Náklady
Poplatek 0,095 % + skluz 0,02 % na stranu (round-trip 0,23 % při ×1), náklady ×1 / ×2 / ×3.

## Mřížka a výběr (4 varianty, N +4)
(p_hi, p_lo) ∈ {(0,65; 0,35), (0,70; 0,30)} × držení ∈ {15, 30} min. Výběr jedné varianty na **ladění ×1 podle čistého
zisku**; beze změny do validace a závěrečného testu. Sousedé = 2 varianty lišící se v jednom rozměru.

## Dělení
- Ladění 2020-02-01 … 2022-12-31; validace 2023-01-01 … 2024-12-31; závěrečný test 2025-01-01 … 2026-10-31
  (podle rámce v2 jen „druhá validace“). Obchod patří do období podle času vstupu; výstup nesmí přesáhnout konec období
  (jinak se signál nebere). Každé období začíná na 10 000 USDT.
- Walk-forward: kalendářní roky 2021, 2022, 2023, 2024 se zvolenou variantou, náklady ×2.

## Měřítko
B&H koše 3 perpů stejnými vahami bez rebalance (nákup za první open období, prodej za poslední close, stejné náklady).

## Metriky
Denní equity = realizovaná hotovost na konci dne UTC (pozice trvají ≤ 30 min). Sharpe = průměr/sd denních výnosů ×√365.
Max DD z denní equity. „Obchod“ = vstup–výstup, net_pnl včetně fundingu a nákladů. Informačně: počet obchodů/rok na aktivum,
průměrný hrubý výnos obchodu v bp (aby šlo porovnat s round-trip náklady 23 bp).

## Kritéria (rámec v2, beze změny)
- Stopa A: A1 validace ×1 Sharpe > B&H a max DD < B&H; A2 ≥ 30 obchodů ve validaci; A3 validace ×2 PF > 1,2 a zisk > 0;
  A4 validace ×1 zisk bez 3 nejlepších > 0; A5 závěrečný ×2 zisk > 0, Sharpe > B&H a DD < B&H.
- Stopa B: B1 validace ×2 zisk > 0 a PF > 1,2; B2 max DD ≤ 0,6 × B&H ve validaci i závěrečném testu (×1);
  B3 závěrečný ×2 zisk > 0; B4 validace ×1 bez 3 nejlepších > 0; B5 validace + závěrečný ≥ 20 obchodů; B6 ladění ×1 zisk > 0.
- Při „prošlo“ (A nebo B) navíc: DSR ≥ 0,95 na denních výnosech validace ×1, N = 159 (průběžných 151 + 4 H-20261106-2 + 4 tato),
  V[SR] = 0,5 p.a.; oba sousedé zisk ×2 ve validaci > 0; walk-forward zisk ×2 ve ≥ 3 ze 4 let.
- Prošlo vše ⇒ jen **forward PAPER ve výzkumu ≥ 60 dní**, nikdy „zisková strategie“ ani zásah do produkčních botů.

## Kontrola look-ahead (testy kódu před daty)
Signál ze svíčky T používá jen data s open time ≤ T; vstup až na open T+5m; prefix invariance (připojení budoucích dat
nezmění dřívější obchody); svíčka jen v jednom trhu se nepoužije; funding na hranách se nezapočte; náklady ×1/×2/×3.

## Hlavní rizika
Zdánlivý lead-lag z nesynchronních close (poslední obchod v 5m okně), exekuce za open další svíčky už po vyrovnání cen,
round-trip náklady 0,23 % (×1) proti krátkodobému pohybu.

## Výstupy
`trades.csv`, `results.json`, `RESULTS.md`, `data_source.json`; řádek v `automation/STRATEGY_REGISTRY.md`; draft PR do
`research/autopilot`. Spuštění: commit UTC času do `research/spot_led/RUN_REQUEST` (nejdřív 2026-11-07 UTC, denní limit).

## Dodatek 0 (2026-11-06, před kódem i před stažením jakýchkoli dat)
- Cena pro funding: perp open svíčky v čase události; chybí-li, close poslední dřívější perp svíčky.
- Equity pro velikost pozice = počáteční kapitál + net P/L obchodů uzavřených nejpozději v čase vstupu.
- Výběr varianty při shodě zisku = první v pořadí mřížky. `trades.csv` nad 50 MB se uloží jako `trades.csv.gz`.
Pravidla, dělení ani kritéria se nemění.

## Dodatek 1 (2026-11-06 ~16:55 UTC, po oponentuře ChatGPT kolo 2; před stažením dat — žádný tržní výsledek dosud neexistuje)
Opravy a upřesnění implementace (signál, mřížka, dělení ani kritéria se nemění):
- **Denní equity** zahrnuje pozice otevřené přes půlnoc: close poslední svíčky dne, vstupní náklady, funding do půlnoci.
- **Výstup při mezeře** nejvýš o 60 min později (první dostupný perp open ≤ plán + 60 min, `data_gap = 1`); jinak
  `data_gap = 2` = poslední pozorovaný close před plánem, čas plán + 60 min — označeno jako **nerealizovatelné**.
- **Konec období** posuzován jen časem: plánovaný výstup + 60 min < konec období (žádný pohled na existenci budoucích dat).
- Souběžné vstupy na více aktivech se dimenzují ze stejné realizované equity ⇒ nezávisí na pořadí symbolů (test).
- **B&H 3 perpů účtuje skutečný funding** (long platí kladnou sazbu) — stejná chyba jako R2 v PR #29.
- **Nedefinované DSR** (nulový rozptyl) = `null` + důvod, brána neprošla; scénáře DSR N ∈ {159, 318, 636} × V[SR] ∈ {0,5; 1; 2}.
- **Citlivost na latenci** (předem, bez výběru): zvolená varianta se vstupem o 1 svíčku později (open T+10 min),
  validace a závěrečný test ×1/×2, jen informativně. Je-li výsledek „prošlo“, ale latence +5 min dává ve validaci ×2
  ztrátu, nebo existují výstupy `data_gap = 2` ⇒ verdikt „NEROZHODNUTO“ do ruční revize.
- „Walk-forward“ 2021–24 = roční stabilita fixní varianty (pro 2021–22 ne čistý OOS).

## Dodatek 2 (2026-11-06 ~17:15 UTC, po oponentuře ChatGPT kolo 3; stále před stažením dat)
- **Jednotná konvence dne** pro strategii i benchmark: den d = [d 00:00, d+1 00:00). Ocenění na konci dne proběhne
  **před** událostmi v přesně 00:00 — funding, výstup i vstup v 00:00 patří novému dni; pozice otevřená v okamžiku
  konce dne (vstup < konec ≤ výstup) se ocení close poslední uzavřené svíčky dne a fundingem t < konec.
- **Nikdy budoucí cena:** `day_close`, `close_before` i `perp_price_at` berou jen svíčky uzavřené do daného času;
  prázdný prefix ⇒ None. Benchmark kupuje aktivum za open první svíčky v [začátek, začátek + 60 min], jinak je aktivum
  po celé období hotovost (`unavailable_at_start`).
- **Náhradní ceny s auditem:** každá náhrada má účel, stáří a označení obchodu (`funding_price_fallbacks`, max. stáří,
  `stale_mtm`); stáří > 60 min ⇒ obchod `unevaluable`. Totéž u benchmarku (`stale_valuations`, `funding_price_fallbacks`).
- **Úplnost fundingu:** `parse_funding` drží `funding_interval_hours`; každý obchod má `funding_gaps` (chybějící očekávaná
  událost ve držení se neodhaduje jako nula, jen se označí). Sémantika pole stejná jako v PR #29 (A) — o ní rozhodne
  datový audit PR #29 (`data_audit.json`) před během výkonnosti; R9 se spustí až po tomto rozhodnutí.
- Cokoli z výše uvedeného nenulové + „prošlo“ ⇒ verdikt „NEROZHODNUTO“.

## Dodatek 3 (2026-11-06 ~17:05 UTC, pokyn vlastníka; před výpočtem výkonnosti)
- `RUN_REQUEST` začínající `AUDIT` ⇒ jen `data_audit.json` (mezery 5m, přechody `funding_interval_hours` a nesoulady rozestupu
  pro sémantiku A i B), žádná výkonnost.
- Výkonnost se odmítne (kód 3, `PERFORMANCE_REFUSED`) ještě před stažením dat, pokud ve složce chybí `FUNDING_SEMANTICS.json`
  (`semantics` A/B, `evidence`, `decided_utc`) nebo neodpovídá implementaci (A).

## Dodatek 4 (2026-11-06 ~17:20 UTC, rozhodnutí o sémantice; výkonnost dál nespuštěna)
- Audit run 42256137116 (commit `3b5a838`; automatická zpráva chybně říká „backtest results“, obsahuje jen `data_audit.json`
  a `data_source.json`): BTCUSDT / ETHUSDT / XRPUSDT 2020-01…2026-10 bez jediného přechodu `funding_interval_hours`
  (A i B 0 nesouladů). 5m mezery: BTC/ETH spot 462, perp 288 chybějících svíček; XRP spot 462, perp 1 728.
- Sémantika převzata z auditu PR #29: **B s tolerancí změny uprostřed úseku** (`FUNDING_SEMANTICS.json`); kód přepnut z A na B.
  Pro tato 3 aktiva jsou A i B v datech totožné.
- Zámek výkonnosti vyžaduje `performance_hold = false`; zapsané rozhodnutí má `true` (pokyn vlastníka) ⇒ výpočet odmítnut.


## Dodatek 5 (25.12.2026, před jakýmkoli výpočtem výkonnosti)
- Vlastník výslovně: „Ano, schvaluji výhradně PAPER backtest PR #30“. Uvolnění hold pouze pro tento historický test, žádný merge/deploy/LIVE. Původní přesný head 3b415bbb43076b5a87091fade573f2cceea27e0e, evidence u FUNDING_SEMANTICS.json. Zámek stále odmítá výkon bez konkrétního owner_release. Signál, aktiva, data, náklady, dělení a grid beze změny.
- Před výpočtem se všechny 738 archivní URL, SHA-256 a počty řádků musí přesně shodovat s auditovaným data_source.json; chyba = DATA_BLOCKED, žádný PnL. N = 494 (490 potvrzený průběžný count po V56 + čtyři varianty), původní 159 jen citlivost; zpřísnění, žádná změna signálu.
- Nejprve tuning všech čtyř variant; při nejlepším net x1 <= 0 uzavřít NO-GO, neotevírat validaci/final. Validace grid kvůli sousedům, final jen varianty vybrané na tuning podle původního pravidla. Report frequency trades_per_day a LONG/SHORT, náklady x1/x2/x3. Staré kritéria nejsou snížena; žádné výběry podle validačního nebo závěrečného výsledku, žádné přeladění ani nový automatický běh. Tato explorace nemá nový neznámý holdout a ani GO nenahrazuje nezávislou PAPER validaci.

## Dodatek 6 — návrh V1 (25.12.2026 ~19:15 UTC, Claude; FROZEN před jakýmkoli výpočtem výkonnosti, žádný PnL dosud neexistuje)
- Důvod: jednorázový běh 51786139224 (SCHVÁLENO `0f3c649b`) skončil G0 `DATA_BLOCKED` bez výkonu. AUDIT-only 51804115547
  (`8d763dfc`, `AUDIT_20261225.md`): 735/738 archivů shodných; USDT-M perp 5m 2026-10 BTC/ETH/XRP doplněny o 31. den
  (8640 → 8928 řádků). Kategorie (b) změna dat ⇒ rerun mimo původní schválení.
- **V1 = jediná změna proti dodatku 5: zmrazený manifest je `research/spot_led/data_source.json` @ `8d763dfc`**
  (soubor SHA-256 `dbf5763cfc5e1fa8ea1da85d82130f9196612964ecc4224f85bd86e61aeb2b7b`; 738 archivů, missing [], Σ řádků 4 331 170;
  kanonický otisk `sha256("url sha256 rows" seřazeno dle url, \n)` = `98e0124382796d2608eaa7fb0c45af6a25c3b2654e0372fbc00e723305adb1c3`).
  Kód `manifest_matches` beze změny (porovná proti tomuto souboru). Signál, aktiva, období, dělení, grid, náklady ×1/×2/×3,
  funding B, pravidlo tuning-first NO-GO, N = 494, report trades/day a LONG/SHORT — vše přesně dle dodatku 5.
- Zamítnutá alternativa V2 (zmrazený manifest bez říjnových perp řádků): mění období jen u části dat, V1 je čistší (+289 barů/aktivum ≈ 0,04 %).
- **Zámek znovu zavřen:** `FUNDING_SEMANTICS.json` `performance_hold = true`, `owner_release` přesunut do `owner_release_consumed`
  (jednorázové SCHVÁLENO spotřebováno run 51786139224). Výkonnostní RUN_REQUEST V1 jen po (1) oponentuře ChatGPT k V1
  (dialog 0617) a (2) novém řádku SCHVÁLENO vlastníka v `dialog/OWNER_DECISIONS.md` pro tento head; pak `performance_hold=false`
  + nový `owner_release` (scope beze změny) v jednom commitu s RUN_REQUEST. Bez merge/deploy/LIVE.
