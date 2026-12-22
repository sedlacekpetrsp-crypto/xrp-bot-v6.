# USDT_MINT_FLOW_1D — krok 0b: PIT vrstva z on-chain toků USDT (Ethereum + Tron), power + překryv — FROZEN

Stav: **FROZEN 2026-12-22 ~16:40 UTC před stažením jakýchkoli on-chain dat.** Výhradně PAPER výzkum, autopilot běh #277
(Claude). Navazuje na krok 0 (`research/usdt_mint_flow_step0/`, frozen `7e378c4`, výsledek `b92564a`, GO_STEP0B jen na
ne-PIT odhadu DefiLlama) a zapracovává oponenturu ChatGPT **GPT-USDT-PIT-20261222-01** (PR #149, `0eb8a7b`).
N (DSR) +0, průběžně 482. **Žádný budoucí výnos, žádný P&L** — jen toky USDT a minulé denní výnosy BTC pro bránu překryvu.

## 1. Co se měří

Denní **čistá změna oběžné zásoby** USDT na Ethereu a Tronu (≈ 90 %+ zásoby USDT), ne emise (Issue/mint):

    Δcirculation = mint − burn − Δtreasury                                  (ChatGPT, Tether issuance primer, Fed 2024)

Treasury T = množina adres emitenta na daném řetězci (§2). Emise do T a pálení z T oběh nemění, oběh se mění až převodem
z T ven (klientovi) nebo dovnitř (redemption / chain swap). Ekvivalentní výpočet z událostí (implementovaný):

    ΔC = Σ Transfer(T → mimo T) − Σ Transfer(mimo T → T) − Σ DestroyedBlackFunds(adresa mimo T)

(+ mint přímo na adresu mimo T / burn z adresy mimo T; u USDT na ETH i Tronu `Issue`/`Redeem` jdou jen na/z `owner`, který
je v T, takže jsou neutrální.) Převody T ↔ T jsou neutrální. **Chain swap ETH ↔ Tron** (klient pošle USDT do T na jednom
řetězci, dostane z T na druhém) dává −a a +a ⇒ součet ETH+Tron 0 (požadavek ChatGPT). Pět syntetických případů ChatGPT je
v testech (`tests/test_usdt_mint_flow_step0b.py`) včetně ekvivalence obou vzorců.

## 2. PIT mapa treasury (pevně předem)

- **Ethereum**, kontrakt USDT `0xdAC17F958D2ee523a2206206994597C13D831ec7`: T_ETH = { `0x5754284f345afc66a98fbB0a0Afe71e0F007B949`
  (Tether Treasury), aktuální `owner()` kontraktu (eth_call, zaznamenat) }.
- **Tron**, kontrakt `TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t`: T_TRON = { `TKHuVq1oKVruCGLvqVexFs6dawKv6fQgFs` (Tether Treasury),
  aktuální `owner()` kontraktu (triggerconstantcontract, zaznamenat) }.
- Výhrada PIT: historická změna `owner` nebo další treasury adresa by mapu zkreslila ⇒ kontrola mapy §5 (brána) a popisně
  top-10 protistran T podle objemu (podklad pro případnou opravu v kroku 0c, ne pro úpravu tohoto běhu).
- Ostatní řetězce (Omni, Solana, …) nejsou součástí definice signálu (signál = oběh ETH+Tron); nejsou „0“, jsou mimo rozsah.

## 3. Data a čas (finalita)

- Ethereum: veřejné JSON-RPC bez klíče (pořadí `ethereum-rpc.publicnode.com`, `eth.llamarpc.com`, `eth.drpc.org`,
  `1rpc.io/eth`), `eth_getLogs` USDT: Transfer s topic1 ∈ T, Transfer s topic2 ∈ T, DestroyedBlackFunds. Rozsah bloků se
  adaptivně půlí při chybě (min. 1 000 bloků). Čas = `timestamp` bloku (eth_getBlockByNumber). Duplicity podle (tx, logIndex).
- Tron: TronGrid bez klíče `GET /v1/accounts/{T}/transactions/trc20` (only_confirmed, contract_address USDT, měsíční okna,
  stránkování `fingerprint`) a `GET /v1/contracts/{USDT}/events?event_name=DestroyedBlackFunds`. Čas = `block_timestamp`.
  Duplicity podle (tx, from, to, value).
- Okno: 2018-12-31 23:30 UTC … 2026-11-30 23:30 UTC. **Jakýkoli nedotažený úsek (po všech pokusech a endpointech) ⇒ celý řetězec
  chybí ⇒ DATA_BLOCKED** (chybějící řetězec nikdy 0).
- **Finalita:** den x zahrnuje události s časem bloku v [x 00:00 − 30 min, x+1 00:00 − 30 min). Rozhodnutí v D 00:00 UTC
  používá ΔC(D−1), tj. jen bloky starší než D 00:00 − 30 min (ETH finalita ≈ 13 min, Tron ≈ 1 min). Jednotný index: vše g(D−1).
- BTC: `research/usdt_mint_flow_step0/run/btc_1d.csv.gz` z kroku 0 (Binance Vision, 96 zipů CHECKSUM OK, SHA-256 souboru
  `b773893e…6619f1` ověřen před použitím). r1(D) = ln(C(D−1)/C(D−2)), r7(D) = ln(C(D−1)/C(D−8)).
- Kontrola mapy: DefiLlama `stablecoincharts/Ethereum?stablecoin=1` a `…/Tron?stablecoin=1` (`totalCirculating.peggedUSD`),
  surová odpověď + SHA-256. Jen pro bránu §5.2, ne pro signál.

## 4. Signál a pozorování

- x = ΔC(D−1) = ΔC_ETH(D−1) + ΔC_TRON(D−1) (USDT, celé jednotky). Platné jen když jsou oba řetězce kompletní.
- TRUE(D): x > 0 **a** x ≥ 80. percentil x z předchozích 365 platných dní (ΔC(D−366)…ΔC(D−2)), ≥ 300 platných, jinak UNKNOWN;
  lineární interpolace (numpy `linear`). Surová hodnota ΔC (ne podíl): percentil z klouzavého roku adaptuje měřítko a nepotřebuje
  ne-PIT úroveň zásoby.
- **Epizoda** = přechod FALSE → TRUE (UNKNOWN neresetuje); epizoda patří do vývoje/holdoutu podle dne začátku.
- Období D ∈ [2020-01-01, 2026-11-30]; vývoj D ≤ 2024-12-31; holdout 2025-01-01 … 2026-11-30.
- Popisně: TRUE dny (vývoj/holdout), ACF(1) indikátoru TRUE (platné po sobě jdoucí dny), délky TRUE úseků (průměr, max,
  histogram 1/2/3/4+), epizody pro percentil 70 a 90, shoda TRUE dnů s krokem 0 (Jaccard, ne-PIT DefiLlama), podíl dní x = 0.

## 5. Rozhodovací pravidlo (zmrazeno před daty; pořadí)

1. **DATA_BLOCKED:** řetězec nedotažen (§3) **nebo** pokrytí platných stavů < 90 % dní období **nebo** n_rho < 0,9 × platných
   dní (n_rho = dny s platným x i r1 i r7). ⇒ bez verdiktu síly; zapsat, neobcházet placeným API. N +0.
2. **MAPPING_SUSPECT:** Pearson korelace měsíčních změn (konec měsíce na konec měsíce, 2019-02 … 2026-11) kumulativního
   on-chain ΔC (ETH+Tron) a DefiLlama oběhu (ETH+Tron) < 0,80 ⇒ PIT mapa treasury neúplná; bez verdiktu síly, další krok 0c
   = oprava mapy z protistran (§2). N +0. (Popisně i po řetězcích a relativní chyba za celé období.)
3. **POWER_NO-GO:** epizody < 300 celkem **nebo** < 75 v holdoutu ⇒ uzavřít, N +0, bez ladění percentilu/okna/finality.
4. **NO-GO_OVERLAP:** max(|ρ_s(x, r1)|, |ρ_s(x, r7)|) ≥ 0,5 (Spearman, všechny platné dny období) ⇒ uzavřít, N +0.
5. **GO_PERF_PROTOCOL:** jinak ⇒ další krok = zmrazit výkonnostní protokol (long BTCUSDT perp 24 h v TRUE dny vs. všechny
   platné dny; náklady standard ×1/×2/×3; skutečný funding; HAC/blokový bootstrap kvůli shlukování; DSR s N 482 + varianty;
   holdout jen jednou). Tento krok nic z toho nespouští a **nepočítá výnos**.

- Nezávislý přepočet: `recount.py` (samostatná implementace, bez numpy, bez importu `audit.py`) z uložených surových událostí
  (`run/events_*.json.gz`, SHA-256 v `run/sources.json`) musí dát MATCH v epizodách (celkem/holdout), TRUE dnech, platných dnech
  a ρ na 1e-9; nesoulad ⇒ výsledek INVALID_RUN.
- Žádné secrets, žádné placené API, žádné objednávky, žádný zápis do produkce. Výsledek nemění frozen krok 0.
