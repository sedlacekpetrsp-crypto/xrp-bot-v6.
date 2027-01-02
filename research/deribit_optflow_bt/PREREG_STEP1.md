# DERIBIT_OPTION_FLOW_1D — PŘEDREGISTRACE kroku 1 (PAPER backtest) (**FROZEN 2026-12-26 ~19:15Z, PŘED krokem 0 i před jakýmikoli daty**)

Výhradně PAPER. Izolovaná větev `research/deribit-optflow-step0-20261226` (krok 1 poběží ve vlastní větvi
`research/deribit-optflow-bt-<datum>` vytvořené z této). Autopilot běh #302. Krok 0 je zmrazen (`02ff98c6` + DODATEK 1
`d8aebe9d`, Dot R2 PR #187 8097240097 = GO na data-only krok 0), `RUN_REQUEST` kroku 0 smí vzniknout nejdřív 2026-12-27 00:00Z
(denní strop hypotéz). **Žádná data (opce, spot, perpy, funding) nebyla stažena ani prohlížena.**

**Proč předregistrace teď:** krok 0 uvidí distribuce flow/z a příznaků (ne výnosy). Zmrazením kroku 1 ještě před krokem 0 je
vyloučeno, aby jakákoli volba kroku 1 (strana, práh, horizont, náklady, brány, segmenty) reagovala na výstup kroku 0.
**Stav:** platí jen při verdiktu kroku 0 = `GO_FREEZE_PROTOCOL`. Pak se tento soubor beze změny věcného obsahu zkopíruje jako
`PROTOCOL.md` kroku 1 (doplní se jen commit kroku 0, run ID a SHA panelu). Jiný verdikt kroku 0 ⇒ krok 1 se nekoná, soubor zůstává
jako záznam, N +0. Změna po kroku 0 jen datovaným DODATKEM odůvodněným **technickým** faktem kroku 0 (schéma, dostupnost), nikdy
statistikou signálu; každá taková změna se eviduje a oponuje.

Zapracováno ex ante: Dot R2 PR #187 (N_eff z p je jen strop kalendářních událostí ⇒ společné denní bloky a závislost realizovaných
výnosů; holdout příznaky jen popisně; hodinová kontrola = vzorkovaný audit) a šablona kroku 1 z Dot PR #185 (2× MAJOR: čas výstupu
po noze a stav pozice do skutečného uzavření vč. fundingu; koš/identita zmrazené při vstupu; do PASS G0 stahovat a konstruovat jen ladění).

## 1. Hypotéza a jediná specifikace (bez mřížky)
H1: z(C, D) z kroku 0 (taker-nákupní call − put flow opcí Deribit dne D−1, z vůči D−91…D−2) má **kladný** vztah k výnosu
USDT-M perpu C ∈ {BTC, ETH} v [D 00:05, D+1 00:05) UTC. Znaménko pevné (Pan–Poteshman 2006).
- **Signál = zmrazený panel kroku 0** `research/deribit_optflow_step0/run/panel.csv.gz` (SHA-256 do `FROZEN.sha256` kroku 1);
  flow, z, s se znovu nepočítají ani nestahují. Aktivní (C, D) = `state == valid` a |z| ≥ 1; směr = sign(z). Nic jiného.
- **Instrumenty zmrazené ex ante:** BTCUSDT a ETHUSDT USDT-M perpetual Binance (žádná mapa, žádný náhradní symbol).
  Kotace: aktivum je obchodovatelné v D, jen když existuje 5m svíčka s open time přesně D 00:05; jinak se (C, D) eviduje jako
  `no_quote` a **neobchoduje** (nerealizovatelné se nemaže, jen počítá). Perp BTCUSDT od 2019-09, ETHUSDT od 2019-11 ⇒ dřívější
  aktivní dny = `no_quote`.
- **Váhy:** každé aktivum má pevný slot 50 % kapitálu (10 000 USDT); aktivní ⇒ ±0,5, jinak 0. Bez páky nad 1, bez skládání uvnitř dne.
- **Vstup** open 5m D 00:05; **plánovaný výstup** open 5m D+1 00:05. Je-li (C, D+1) aktivní stejným směrem a obchodovatelný,
  pozice se drží dál (netting, bez nákladu); jinak se zavírá.

## 2. Výstup, funding a stav pozice (šablona Dot PR #185, MAJOR 1)
- Každá noha má **skutečný čas výstupu**: open plánované svíčky; chybí-li, první dostupná 5m open ≥ plánovaný čas (`forced`,
  uloží se skutečný timestamp). Do skutečného výstupu pozice **trvá**: P/L patří do dní podle skutečného držení, funding se počítá
  za všechna vypořádání v (vstup, skutečný výstup], slot se neuvolní a nová pozice téhož aktiva se nemůže otevřít ani netovat
  dřív, než stará skutečně skončí (dny mezi tím = `blocked`, evidují se).
- Žádná svíčka do konce dat ⇒ `unresolved`: jen ocenění posledním close, **žádné předstírané plnění**, ve statistikách zvlášť.
- Funding: skutečné sazby Binance Vision `fundingRate` na notional nohy při vstupu (long platí kladnou sazbu, short přijímá);
  chybí-li měsíční soubor ⇒ fallback 0,01 % × 3/den jako náklad (evidováno).
- Drift vah uvnitř dne: výnos nohy = w × (P_exit/P_entry − 1) v jednotkách kapitálu na začátku držení (aproximace, ex ante).

## 3. Data a segmenty (jen veřejné Binance Vision, bez klíčů; každý zip `.CHECKSUM`, SHA-256 do `run/sources.json.gz`)
- UM `data/futures/um/monthly/klines/{BTCUSDT,ETHUSDT}/5m/` a `.../fundingRate/...` pro měsíce potřebné k aktivním dnům.
- Segmenty formačních dní D: **ladění** 2019-07-01 … 2022-12-31 · **validace** 2023-01-01 … den před začátkem holdoutu kroku 0 ·
  **holdout** = holdout kroku 0 (posledních 20 % kalendářních dní 2019-07-01 … 2026-11-30, hranice převzata z panelu `seg`;
  poslední D tak, aby výstup D+1 00:05 ležel v zipu 2026-11).
- **Do PASS G0 (MAJOR 2):** workflow stáhne a zkonstruuje **jen měsíce ladění** (+ jeden následující měsíc kvůli výstupu/forced);
  ceny ani funding validace a holdoutu se nestahují, nečtou ani nepočítají ani na úrovni nohy. Teprve zapsaný PASS G0 v
  `run/g0.json` (commit) odemkne druhý job, který stáhne zbytek.
- Holdout: ceny/výnosy **nedotčené**; příznaky (flow, z, kontroly) holdoutu krok 0 prohlédne ⇒ holdout označen
  „příznaky reused, výnosy čisté“. Rodina BTC/ETH denních signálů je v registru hojně testovaná na stejných letech ⇒ čistý OOS je
  jen forward PAPER.

## 4. Náklady
- ×1 = 0,095 % fee + 0,02 % skluz na stranu = **11,5 bp na jednotku obratu** (23 bp RT na notional nohy); ×2/×3 násobí fee + skluz,
  funding skutečný (nenásobí se). Obrat dne = Σ |změna váhy| při otevření, zavření a změně strany (změna strany = 2 × 0,5).
- 23 bp RT je předpoklad, ne měřená cena (bid/ask a hloubka v bezplatných datech nejsou).

## 5. Denní řada a závislost (Dot R2)
- **Jediná denní řada portfolia** r(D) = Σ přes obě aktiva P/L nohou přiřazených dni D podle skutečného držení (společné
  denní bloky; BTC a ETH tedy nikdy nevstupují jako nezávislá pozorování). Dny bez pozice = 0 (hotovost); statistiky G0/G2 na
  obchodovaných dnech (≥ 1 otevřená noha).
- NW t s lagem 5; navíc **kruhový blokový bootstrap** denní řady (bloky 10 dní, 10 000 replikací, semeno 20261227) pro
  jednostranné p průměru — jen popisně v G0, závazně v G4.
- **Efektivní počet z realizovaných výnosů:** N_eff_r = T_obch / (1 + 2 Σ_{k=1..10} ρ_k) z autokorelací r(D) na obchodovaných
  dnech (useknutí na prvním ρ_k ≤ 0). Popisně i korelace denních P/L noh BTC × ETH a podíl dní se souběhem.

## 6. Benchmarky
(a) hotovost 0; (b) **50/50 long BTC+ETH perp** 00:05 → 00:05 každý den segmentu, hrubě s fundingem (přísnější pro G7/G8);
(c) **stejné dny, náhodný směr** — popisně: očekávání = 0 hrubě, tj. čistý = −náklad (kontrola, že výsledek není jen expozice).

## 7. Brány (fail closed, jediné vyhodnocení, bez ladění; pořadí rozhoduje)
- **G0 (ladění, ×1):** průměrný hrubý r na obchodovaný den ≥ 3 × c̄, c̄ = 0,00115 × průměrný obrat/obchodovaný den
  + max(0, −průměrný funding/obchodovaný den), **a** NW t hrubého ≥ 2. Neprojde ⇒ **NO-GO**, validace/holdout se nestahují.
- **G1 data/síla (ladění před G0 a pak každý segment):** CHECKSUM vše; forced + unresolved ≤ 1 % noh; fallback fundingu ≤ 10 %;
  `no_quote` popisně; nezávislý přepočet denní řady (hrubý, obrat, funding, čistý ×2) z `trades.csv.gz` jinou funkcí ≤ 1e−9;
  obchodované dny ladění ≥ 150, validace ≥ 200, holdout ≥ 75; **N_eff_r** validace ≥ 150 a holdout ≥ 50. Jinak **INCONCLUSIVE**.
- **G2 validace ×2:** Σ ln(1 + čistý) > 0 a PF > 1,2 (×3 informačně).
- **G3 holdout ×2:** Σ ln(1 + čistý) > 0 a průměrný hrubý stejného znaménka jako na ladění.
- **G4 validace:** DSR (Bailey–López de Prado, denní ln(1 + čistý ×2), 365 d) s N = N registru v okamžiku běhu (≥ 494) ≥ 0,95
  **a** jednostranné bootstrap p (§5) čistého ×2 ≤ 0,05.
- **G5 walk-forward:** čistý ×2 > 0 v ≥ 3 ze 4 kalendářních let 2021–2024 (2021–2022 z ladění jen pokud G0 prošlo; jinak se nepočítá).
- **G6 symetrie:** long nohy i short nohy validace každá zvlášť hrubě > 0 (ochrana proti tomu, že jde jen o beta/trend jedné strany).
- **G7 riziko:** max DD ×2 validace i holdoutu ≤ 0,6 × max DD benchmarku (b) v témž segmentu.
- **G8 alfa:** OLS denních čistých ×2 validace na (b) s interceptem: α > 0 a NW t(y − β̂x) ≥ 1,65; v holdoutu α > 0.

## 8. Verdikt a evidence
GO ⇔ G0–G8 ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu (ne „zisková strategie“, bez Renderu, bez merge; zapojení do
běžícího PAPER bota až po oponentuře a SCHVÁLENO). Jinak **NO-GO** (G1 ⇒ INCONCLUSIVE). Registr **N +1** (jediná varianta).
Po výsledku žádné varianty (jiný práh z, okno báze, horizont, jen BTC, jen ETH, jen long, filtr bloků/splatnosti, spot místo
perpu, vážení podle |z|). Výstupy `run/g0.json`, `run/results.json`, `run/trades.csv.gz`, `run/daily.csv`, `run/recount.json`,
`run/sources.json.gz`, `RESULTS.md` (píše Claude). Kód `bt.py`, testy `tests/test_deribit_optflow_bt.py`, workflow spouštěný
commitem `RUN_REQUEST`; hashe protokolu, kódu, testů a panelu v `FROZEN.sha256` kroku 1 (ověří Actions před stažením dat).
Testy kódu musí zahrnout: forced výstup posune P/L i funding do skutečného času; blokovaný slot nedovolí nové otevření;
unresolved bez plnění; job validace/holdoutu bez `g0.json` s PASS selže.

## 9. Omezení (vědomě, ex ante)
Předpoklad nákladů 23 bp RT; potřebná hrubá hrana ≈ 3 × c̄ (při obratu ~0,5–1 na obchodovaný den ≈ 17–35 bp/den) je vysoko
nad literaturou pro akcie (desítky bp/den jen v extrémních kvantilech) ⇒ apriorní pravděpodobnost GO nízká. Deribit `direction`
u blokových obchodů nemusí znamenat agresivní informovaný nákup (caveat DODATKU 1). Funding na vstupní notional, drift vah
uvnitř dne zanedbán. ZIP ≠ živá dostupnost. Hodinová kontrola úplnosti v kroku 0 je vzorkovaný audit, ne důkaz.
