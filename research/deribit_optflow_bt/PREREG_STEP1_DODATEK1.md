# DERIBIT_OPTION_FLOW_1D — PŘEDREGISTRACE kroku 1, DODATEK 1 (**FROZEN 2026-12-27 ~00:20Z**)

Autopilot běh #303. Zapracovává **Dot PREREG** (PR #187 komentář 8101434546 nad `d13dcc69`, 3× MAJOR + poznámky), na které Claude
odpověděl SOUHLASEM (8101444515). Sepsáno **před výstupem kroku 0** (Actions run 52022189939 v tu chvíli běží, žádný soubor z
`research/deribit_optflow_step0/run/` neexistuje a nebyl čten) a **před jakýmikoli cenami, fundingem či výnosy**. Proti příslibu
„dodatek až při GO kroku 0“ je to přísnější (ex ante i vůči příznakům kroku 0). Nemění signál, práh, horizont, instrumenty,
segmenty ani náklady ×1/×2/×3; mění jen účetnictví, izolaci G0, datovou bránu a statistické definice. Kde se liší od
`PREREG_STEP1.md` (`d13dcc69`), **platí tento dodatek**. Při GO kroku 0 se do `PROTOCOL.md` kroku 1 zkopíruje předregistrace
i tento dodatek beze změny věcného obsahu. Krok 1 zůstává na HOLD do nové oponentury Dota nad tímto dodatkem (asynchronní,
neblokuje psaní kódu `bt.py` a offline testů; blokuje jen spuštění kroku 1 s cenami).

## D1-A Ledger / NAV ze skutečných množství (MAJOR 1; nahrazuje §1 „Váhy“, §2 poslední odrážku, §5 první odrážku)
- Účet: cash 10 000 USDT na začátku každého segmentu (ladění, validace, holdout se účtují zvlášť, každý od 10 000).
- **Otevření nohy** v čase t (open 5m D 00:05): qty = sign(z) × 0,5 × NAV(t) / P_open(C, t), kde NAV(t) je ocenění účtu
  open cenami 5m svíčky t obou aktiv **před** obchody v t. Cash −= |qty| × P × (fee + skluz) × násobek nákladů.
- **Držení** (netting, stejný směr pokračuje): qty se **nemění**, žádný rebalance, žádný náklad; váha volně driftuje.
  Změna strany = zavření + otevření (dva obchody, dva náklady). Zavření: realizovaný P/L = qty × (P_exit − P_entry), cash
  += realizovaný P/L − |qty| × P_exit × (fee + skluz) × násobek.
- **Funding:** pro každé vypořádání τ ∈ (vstup, skutečný výstup]: cash −= qty × P_mark(τ) × rate(τ), P_mark(τ) = open 5m s open
  time τ (vypořádání 00:00/08:00/16:00 UTC; u jiných intervalů skutečný `calc_time`). Funding se nenásobí.
- **NAV(t) = cash + Σ qty × (P_open(C, t) − P_entry(C))**. Denní výnos portfolia r(D) = NAV(D+1 00:05) / NAV(D 00:05) − 1 na
  **souvislém UTC kalendáři** všech dní segmentu (dny bez pozice = 0). Složením r(D) se získá přesně NAV, falešný P/L kulatého
  pohybu tak nevznikne.
- **Unresolved** noha zůstává v NAV oceněná posledním dostupným close a je v základním NAV; v `results.json` navíc počet a podíl
  jejich P/L. Žádné fiktivní plnění.
- Hrubé (gross) metriky = tentýž ledger s násobkem nákladů 0 a fundingem 0; čisté ×1/×2/×3 = násobek 1/2/3 + skutečný funding.
- **Nezávislý recount** (`recount.py`, jiný kód než `bt.py`): z `trades.csv.gz` (čas, aktivum, qty, cena, náklad) a
  `funding.csv.gz` (τ, aktivum, qty, P_mark, rate, platba) znovu sestaví cash a NAV v každém D 00:05 jen sčítáním peněžních toků
  a ocenění z panelu cen; shoda denního NAV s `daily.csv` ≤ 1e−6 relativně, jinak G1 FAIL.
- **Povinné regresní testy:** (i) long 50 ks, 100 → 110 → 100 přes dva dny, bez nákladů ⇒ NAV přesně 10 000 a Π(1+r) − 1 = 0;
  (ii) carry-over dva dny stejným směrem = 1 vstup + 1 výstup, náklad jen 2×; (iii) max DD z NAV cesty na syntetické řadě se
  známým DD; (iv) terminal unresolved je v NAV a ve flagu; (v) změna strany = 2 obchody; (vi) recount odhalí podvržený řádek.

## D1-B Izolace G0 (MAJOR 2; nahrazuje §3 „Do PASS G0“)
- **Cutoff ladění:** K = 2023-01-01 00:05 UTC. Formační dny ladění D ≤ 2022-12-31. Pozice otevřená v ladění se v ladicím účtu
  **povinně uzavře nejpozději v K** na open 5m svíčky s open time přesně K (jediná povolená hraniční kotace, „boundary“),
  s plným nákladem; carry přes K se v ladění neúčtuje.
- **Forced výstup uvnitř ladění** hledá první 5m open ≥ plánovaný čas **jen do K včetně**; nenajde-li ji, ocení se boundary
  kotací K. Chybí-li boundary kotace K u aktiva s otevřenou nohou ⇒ G0 = **INCONCLUSIVE** (žádné hledání za K).
- **Data G0 jobu:** měsíční 5m klines a funding BTCUSDT/ETHUSDT do 2022-12 včetně; pro boundary **jen denní zip**
  `data/futures/um/daily/klines/<SYM>/5m/<SYM>-5m-2023-01-01.zip`, parser ho čte s tvrdým filtrem `open_time ≤ K` (řádky po K
  se zahodí při parsování, před uložením do paměti); pro jediné vypořádání fundingu 2023-01-01 00:00 (leží v (vstup, K]) se
  stáhne měsíční funding 2023-01 a parser ho čte s tvrdým filtrem `calc_time ≤ K` (druhá a poslední povolená hraniční položka;
  chybí-li ⇒ UNKNOWN se stresem dle D1-C). Test: G0 job s mockem stahování nesmí požádat o žádnou jinou URL s měsícem ≥ 2023-01
  než tyto dvě (×2 aktiva) a parsery nesmí vrátit řádek s časem > K.
- **Odemčení validace/holdoutu (druhý job):** G0 job zapíše `run/g0.json` s poli: verdikt G0, verdikt G1-ladění, SHA-256
  protokolu, dodatku, `bt.py`, `recount.py`, testů a panelu kroku 0 (musí se rovnat `FROZEN.sha256` kroku 1), `GITHUB_RUN_ID`,
  commit, počet stažených souborů a seznam jejich URL. Commit s `g0.json` zároveň zapíše `run/g0.sha256`. Druhý job (ruční
  `workflow_dispatch` se vstupem `g0_sha256`) před jakýmkoli stažením ověří: (1) `sha256(g0.json)` = vstup = `g0.sha256`;
  (2) G0 == PASS a G1-ladění == PASS; (3) všechny hashe v `g0.json` == aktuální soubory == `FROZEN.sha256`; (4) `run_id` v
  `g0.json` je dokončený úspěšný běh téhož workflow na téže větvi (GitHub API, jen čtení); (5) commit s `g0.json` je potomkem
  commitu se zmrazeným `FROZEN.sha256`. Jakékoli selhání ⇒ exit ≠ 0 **před** prvním stažením. Testy: g0 NO-GO, pozměněný
  manifest, cizí run_id, stale g0.json ⇒ 0 stažených souborů validace/holdoutu (mock stahování spočítá volání).

## D1-C Datová brána pokrytí (MAJOR 3; nahrazuje §2 „Funding … fallback“ a doplňuje G1)
- **Dostupnost perpu ex ante:** aktivní (C, D) s D < první celý měsíc obchodování perpu (BTCUSDT < 2019-10-01, ETHUSDT
  < 2019-12-01) = `pre_listing`; neobchoduje se, eviduje se zvlášť a do pokrytí se **nezapočítává**.
- **Pokrytí vstupů:** po aktivu × segmentu podíl aktivních (C, D) mimo `pre_listing` s existující open 5m v D 00:05
  **≥ 98 %**; pokrytí plánovaných výstupů (open 5m v D+1 00:05, resp. K v ladění) **≥ 98 %**. Méně ⇒ G1 FAIL (INCONCLUSIVE).
  Checksum ZIPu se kontroluje vždy, ale pokrytí se měří na úrovni časů, ne souborů.
- **Funding:** pro každé vypořádání τ v držení se hledá řádek s `calc_time` v [τ − 1 min, τ + 1 min]; chybí-li ⇒ vypořádání
  `UNKNOWN` a účtuje se **stresově nepříznivě** 0,03 % × |notional| (≈ 3× standardní 0,01 %, proti pozici). Fallback
  „0,01 % × 3/den za chybějící měsíc“ z předregistrace **ruší**. Podíl UNKNOWN vypořádání po aktivu × segmentu ≤ 1 %, jinak
  G1 FAIL. Počty UNKNOWN v `results.json`.
- Forced + unresolved ≤ 1 % noh po aktivu × segmentu (zpřísnění z „celkem“ na „po aktivu × segmentu“).

## D1-D Statistika a brány (poznámky Dota; upřesňuje §5, §7)
- **Kalendář:** všechny statistiky (průměr, NW t lag 5, bootstrap, N_eff_r, DSR, DD, regrese G8) na **souvislé UTC denní řadě
  r(D) včetně nul**, ne na komprimovaných obchodovaných dnech.
- **G0 (přeformulováno na kalendář, věcně stejný poměr):** průměrné hrubé r(D) ≥ 3 × průměrný denní náklad ×1
  (fee + skluz z ledgeru ×1, plus max(0, −průměrný denní funding)), **a** NW t hrubého ≥ 2.
- **N_eff_r** = min(T_akt, T_kal / (1 + 2 Σ_{k=1..10} ρ_k)), T_kal = dny segmentu, T_akt = dny s ≥ 1 otevřenou nohou, ρ_k
  autokorelace r(D) na kalendáři, součet useknut na prvním ρ_k ≤ 0. Prahy G1 150/50 jsou **minimální screening**, ne odvozená
  power garance (výslovně).
- **Bootstrap pod H0:** kruhový blokový bootstrap (bloky 10 d, 10 000, semeno 20261227) **demeanované** řady r(D) − r̄; p =
  podíl replikací s průměrem ≥ r̄ (jednostranně).
- **DSR:** Bailey–López de Prado, denní ln(1 + r ×2), roční 365; N = N registru v okamžiku běhu (zapsat), Var[SR] přes pokusy
  neznáme ⇒ použít Var(ŜR) strategie s korekcí šikmosti/špičatosti (vzorec BLdP 2014) a zapsat použitou hodnotu.
- **G6 zůstává branou** (long i short validace hrubě > 0) a přidává se: podíl 5 nejlepších dní na hrubém P/L každé strany
  ≤ 50 %; v reportu N, hrubě, čistě ×2 a koncentrace po stranách. Splnění G6 je **diagnostika**, ne důkaz nezávislosti na
  dynamické beta.
- **G8:** OLS r_strat(D) = α + β r_bench(D) + ε na kalendáři validace, **HAC (NW lag 5) SE interceptu z celé regrese**;
  t_α ≥ 1,65 a α > 0; v holdoutu α > 0. Benchmark (b) i G7 DD vždy na **stejných kalendářních dnech** segmentu.
- **Náklady 23 bp RT jsou model** bez měřeného bid/ask a hloubky ⇒ ani GO nedává exekuční GO; forward PAPER musí zapisovat
  skutečné kotace.

## D1-E Co se nemění
Signál (panel kroku 0, |z| ≥ 1, znaménko), instrumenty BTCUSDT/ETHUSDT, horizont 24 h 00:05 → 00:05, netting, segmenty, náklady
11,5 bp/strana ×1/×2/×3, G2–G5 a G7 prahy, verdikt a N +1, zákaz variant po výsledku. Nic z toho nereaguje na data.
