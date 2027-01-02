# USDT_TRON_FLOW_1D — krok 0: PIT oběh USDT na Tronu, mapa + power + překryv (bez budoucích výnosů) — FROZEN

Stav: **FROZEN 2026-12-23 ~07:30 UTC (čas commitu tohoto souboru) před jakýmkoli výpočtem nad tronskými událostmi.**
Výhradně PAPER výzkum, autopilot běh #281 (Claude), 1. ze 3 nových hypotéz dne 2026-12-23. N (DSR) +0, průběžně 482.
**Žádný budoucí výnos, žádný P&L, žádná cena po okamžiku rozhodnutí.**

## 0. Proč nová hypotéza (ne oprava USDT_MINT_FLOW)

USDT_MINT_FLOW_1D krok 0b (`research/usdt-mint-flow-step0b-20261222`, RESULTS `c053015`) skončil **DATA_BLOCKED (ETH)**;
signál ETH+Tron ani žádný výnos nebyly spočítány. Protokol 0b výslovně: „Tron-only varianta = nová hypotéza, ne oprava“.
Tato hypotéza je proto samostatná položka s vlastní ekonomickou motivací a vlastními bránami. Žádná její volba nevznikla
pohledem na data: tronské události byly staženy v 0b (Actions 51091938343) a dosud se nad nimi nepočítal žádný denní tok,
signál, epizody ani korelace (RESULTS 0b uvádí jen počty událostí).

**Ekonomická motivace (Tron-specifická).** TRC-20 USDT je dominantní platební kolej centralizovaných burz a asijských OTC
desek (nízké poplatky; většina vkladů/výběrů USDT na Binance/OKX/HTX jde přes Tron), zatímco USDT na Ethereu slouží víc
DeFi a institucionálním převodům. Převod z Tether Treasury na Tronu ke klientovi = nové USDT vstupující do oběhu, který je
blízko burzovních peněženek ⇒ kandidátní kanál nákupního tlaku na BTC v následujícím dni je u Tronu přímější než u součtu
řetězců. Riziko obráceného směru (emise reaguje na předchozí rally) hlídá brána překryvu §4.4.

**Multiple testing (předem):** rodina „USDT emise/oběh“ = USDT_MINT_FLOW_1D (ETH+Tron, pozastaveno na datech) + tato
hypotéza. Pokud se kterákoli dostane k výkonu, DSR počítá **obě** varianty rodiny jako pokusy (+ všechny varianty výkonu).
Případný pozdější běh ETH+Tron po získání ETH logů je další pokus, ne potvrzení.

## 1. Co se měří

Denní čistá změna oběžné zásoby USDT na Tronu (definice beze změny z PROTOCOL_STEP0B §1, jen jeden řetězec):

    ΔC_TRON(x) = Σ Transfer(T → mimo T) − Σ Transfer(mimo T → T) − Σ DestroyedBlackFunds(adresa mimo T)
                 (+ mint mimo T, − burn mimo T)

T = { `TKHuVq1oKVruCGLvqVexFs6dawKv6fQgFs` (Tether Treasury), `TBPxhVAsuzoFnKyXtc1o2UySEydPHgATto` (owner() při stažení) }.
Funkce `event_delta`, `daily`, `states`, `episodes`, `mapping_check`, `analyze` se **znovupoužijí beze změny** z frozen
`research/usdt_mint_flow_step0b/audit.py` (SHA-256 `47693f61…3ec418`, ověřuje se při každém spuštění proti
`research/usdt_mint_flow_step0b/FROZEN.sha256`); volá se `analyze({'TRON': x}, …)`.

## 2. Data (pevně předem, žádné nové stahování)

| Soubor | SHA-256 | Původ |
|---|---|---|
| `research/usdt_mint_flow_step0b/run/events_tron.json.gz` | `f797b86d87e176b60d5c1b15f5d422f6409688a0a454dcbbbe47f667b9f15de1` | TronGrid bez klíče, Actions 51091938343, 14 517 událostí |
| `research/usdt_mint_flow_step0b/run/llama_tron.json.gz` (SHA rozbalené odpovědi) | `71eb0cd18ce913e640208b3a45ba4c2ab10670543343052912c46159be5672c7` | DefiLlama `stablecoincharts/Tron?stablecoin=1`, jen kontrola mapy |
| `research/usdt_mint_flow_step0/run/btc_1d.csv.gz` | `b773893ed64f1da53d6c782252343725bbd51a21041992d59e9c6b9867cf8eaf` | Binance Vision spot 1d, 96 zipů CHECKSUM OK (krok 0) |

Nesoulad SHA ⇒ INVALID_RUN. Finalita, okno dne a index g(D−1) beze změny z 0b §3 (den x = bloky v
[x 00:00 − 30 min, x+1 00:00 − 30 min), rozhodnutí v D 00:00 používá ΔC(D−1)). Období D ∈ [2020-01-01, 2026-11-30],
vývoj D ≤ 2024-12-31, holdout 2025-01-01 … 2026-11-30. Dny před spuštěním USDT na Tronu (2019-04) mají ΔC = 0 legitimně
(řetězec stažen celý od 2018-12-31 23:30 UTC).

## 3. Signál a pozorování

TRUE(D): x(D−1) > 0 **a** x(D−1) ≥ 80. percentil x z předchozích 365 platných dní (≥ 300 platných), lineární interpolace;
epizoda = přechod FALSE → TRUE (UNKNOWN neresetuje), přiřazení vývoj/holdout podle dne začátku. Popisně jako 0b §4:
TRUE dny, ACF(1), délky úseků, percentil 70/90, podíl x = 0, Jaccard TRUE dnů vs krok 0 (DefiLlama všechny řetězce, ne-PIT).
Navíc popisně (Dot R1 bod 3): počet transakcí s > 1 uloženou událostí a počet událostí se shodným klíčem (tx, from, to,
value) — identita TRON událostí v 0b byla klíč bez `event_index`, kolize nelze dodatečně obnovit, jen vykázat.

## 4. Rozhodovací pravidlo (zmrazeno před výpočtem; pořadí)

1. **INVALID_RUN:** nesoulad SHA (§2) nebo nezávislý přepočet `recount_tron.py` ≠ MATCH (epizody celkem/holdout, TRUE dny,
   platné dny, n_rho, ρ na 1e-9, počet měsíců, korelace a relativní chyba mapy na 1e-6 — jádro je zaokrouhluje na 6 míst). Spouštěcí příkaz končí chybou, žádné `|| true`.
2. **DATA_BLOCKED:** pokrytí platných stavů < 90 % dní období nebo n_rho < 0,9 × platných dní.
3. **MAPPING_SUSPECT:** (a) Pearson korelace měsíčních změn (2019-02 … 2026-11, společné měsíce) on-chain ΔC_TRON vs DefiLlama
   Tron < 0,80, **nebo** (b) (Dot R1: korelace neodhalí škálu) |relativní chyba součtu měsíčních změn za společné měsíce|
   > 0,10, **nebo** (c) společných měsíců < 60. ⇒ PIT mapa treasury neúplná; bez verdiktu síly; další krok jen oprava mapy
   z protistran (dobová mapa, Dot R1 bod 3) jako krok 0c. N +0.
4. **POWER_NO-GO:** epizody < 300 celkem **nebo** < 75 v holdoutu ⇒ uzavřít, N +0, bez ladění percentilu/okna/finality.
5. **NO-GO_OVERLAP:** max(|ρ_s(x, r1)|, |ρ_s(x, r7)|) ≥ 0,5 (Spearman, platné dny období) ⇒ uzavřít, N +0.
6. **GO_PERF_PROTOCOL:** jinak ⇒ další krok = zmrazit výkonnostní protokol (long BTCUSDT perp 24 h v TRUE dny vs všechny platné
   dny; náklady standard ×1/×2/×3; skutečný funding; HAC/blokový bootstrap; DSR s N 482 + rodina §0 + varianty; práh epizod
   na vývoji určen předem; holdout jen jednou). Tento krok nic z toho nespouští.

Výsledek nemění frozen krok 0 ani 0b. Žádné secrets, žádné placené API, žádné objednávky, žádný zápis do produkce.
Spuštění (offline, reprodukovatelné):

    python3 -I research/usdt_tron_flow_step0/audit_tron.py --outdir research/usdt_tron_flow_step0/run
    python3 -I research/usdt_tron_flow_step0/recount_tron.py --outdir research/usdt_tron_flow_step0/run
