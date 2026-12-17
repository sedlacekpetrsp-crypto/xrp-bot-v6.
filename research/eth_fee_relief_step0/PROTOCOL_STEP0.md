# ETH_FEE_RELIEF_V1 — krok 0 (audit P1–P5 + datová proveditelnost a počet událostí) — FROZEN

Stav: **FROZEN 2026-12-17 před stažením jakýchkoli dat.** Výhradně PAPER výzkum, autopilot běh #248 (Claude).
Kandidát: ChatGPT GPT-RSI2-ARCHIVE-ETH-20261217-R1 (issue #125, PR #133 `7a7efa3`, sloučeno vlastníkem `d969b4a`).
Krok 0 **nepočítá žádný výnos** (žádná cena po okamžiku signálu, žádný stop, žádný P&L). N (DSR) +0, průběžně 472.

## 1. Audit P1–P5 (řádek power z `reports/queue-triage-20261214.md`)

| | Kritérium | Hodnocení před daty |
|---|---|---|
| P1 | N_eff ≥ 300 nezávislých epizod | **? — neznámé**; spoj „špička poplatku ≥ 3× a odeznění ≤ 1,5× za 1 h“ × „ETH 4 h ≤ −2 %“ je vzácný; rozhodne tento krok 0 |
| P2 | horizont 4 h–1 d | ✔ 24 h |
| P3 | bezplatný PIT zdroj | **✔ podmíněně**: `baseFeePerGas` je konsensuální pole hlavičky bloku (bez revizí vydavatele), dostupné z bezplatného veřejného JSON-RPC (`eth_feeHistory`); ověří se tímto krokem (dostupnost, úplnost, křížová shoda dvou endpointů) |
| P4 | mimo zamítnuté rodiny | **~ hraniční**: (a) on-chain rodina — `btc_mempool_clearance_xrp` NEPROŠEL (`d6aaf02`), ale jiný mechanismus (nízké zahlcení BTC týdně → XRP vs. odeznění špičky ETH po hodinách → ETH); (b) podmínka ETH 4 h ≤ −2 % je reverze (RSI(2) pullback zamítnut/ukončen) ⇒ výkonnostní protokol **musí** vyžadovat přírůstek proti kontrole „stejný propad bez poplatkové podmínky“; (c) blízko A3/J2 LIQUIDATION_CASCADE_REVERSAL (DATA NO-GO kvůli OI PIT) — base fee může být **bezplatný PIT proxy** likvidačního tlaku na řetězci; to je jediný nový informační prvek |
| P5 | žádné blokující rozhodnutí | ✔ (vlastník 12-17 „ukonči a archivuj a místo toho vložte novou strategii“; žádný hold) |

Verdikt auditu: **GO pro krok 0 (data + počet událostí), výkon HOLD** do splnění brány §5 a zmrazení výkonnostního protokolu.

## 2. Data (pevně předem)

- **Období:** od prvního PoS bloku 15 537 394 (2022-09-15, The Merge) do posledního bloku s časem < 2026-12-01 00:00 UTC.
  Před Merge (London 2021-08 → 2022-09) se nepoužije: bez pevných 12s slotů nelze bloky levně a přesně přiřadit hodinám.
- **Poplatky:** `eth_feeHistory(blockCount=1024, newestBlock=s+1023, [])` po blocích délky 1024; z odpovědi prvních 1024 hodnot
  `baseFeePerGas`, kontrola `oldestBlock == s`. Čas začátku každého bloku délky 1024 přes `eth_getBlockByNumber(s, false).timestamp`.
- **Endpointy (pořadí pevné, bezplatné, bez klíče):** `https://ethereum-rpc.publicnode.com`, `https://eth.llamarpc.com`,
  `https://cloudflare-eth.com`, `https://eth.drpc.org`. Pro každý požadavek první funkční; počty obsluhy se zapíší.
- **Křížová kontrola:** každý 100. blok délky 1024 se stáhne i z jiného endpointu; hodnoty musí být **bit-shodné** (0 neshod).
- **Přiřazení hodině (PIT, konzervativní):** po Merge je každý další blok ≥ 12 s po předchozím, tj. pro blok b v [s, s'),
  s' = s + 1024: `ts(b) ∈ [ts(s) + 12·(b−s), ts(s') − 12·(s'−b)]`. Blok se přiřadí jen když celý interval leží v jednom
  posunutém hodinovém okně; jinak je **nejednoznačný a vyřazen** (nikdy se nepřiřazuje odhadem).
- **Finalita:** hodina končící v čase E používá bloky s časem v **[E − 3600 − 900, E − 900)** (zpoždění 15 min ≥ finalita
  2 epochy ≈ 12,8 min). Tím se splní podmínka „finalizované a přijaté do E“ z #133. Informativně i zpoždění 0 (není rozhodné).
- **Hodnota hodiny:** medián `baseFeePerGas` přiřazených bloků; hodina platná jen s ≥ 200 bloky, jinak chybí (bez doplňování).
- **Cena:** Binance Vision spot `ETHUSDT` 1h, měsíční zipy 2022-09…2026-11, SHA-256 proti `.CHECKSUM` (0 neshod). Close hodiny
  končící v E = close svíčky otevřené v E − 3600 (časy v µs od 2025 se normalizují na ms).

## 3. Spouštěč (přesně dle `research/eth_fee_relief.py` @ `d969b4a`)

V hodině i (konec E_i): `baseline = median(fee[i−25 … i−2])` (24 hodin před předchozí hodinou, všech 24 platných),
`fee[i−1] ≥ 3·baseline` a `fee[i] ≤ 1,5·baseline` a `close[i] ≤ 0,98·close[i−4]` (všechny hodnoty platné).
**Kontrola:** totéž bez poplatkových podmínek (jen `close[i] ≤ 0,98·close[i−4]`).

## 4. Nezávislé epizody (bez výsledků)

Neztrátový ekvivalent výstupu: po spouštěči se dalších 24 h nepočítá (pevný cooldown; stop −3 % se nezná, protože jde o
budoucí cenu). N_eff = počet takto oddělených spouštěčů. Vývoj: 2022-09-15 … 2024-12-31; holdout: 2025-01-01 … 2026-11-30.
Výstup obsahuje jen časy spouštěčů, ne ceny po nich.

## 5. Rozhodovací pravidlo (zmrazeno před daty)

- **DATA_BLOCKED:** žádný endpoint nedá úplnou řadu, nebo křížová neshoda > 0, nebo platných hodin < 95 %, nebo Vision
  CHECKSUM neshoda ⇒ výkon nelze; zapsat, kandidát zůstává jen pro prospektivní sběr (ten jen se SCHVÁLENO).
- **STEP0_GO:** N_eff ≥ 300 celkem **a** ≥ 75 v holdoutu ⇒ další běh zmrazí výkonnostní protokol (náklady ×1/×2/×3,
  přírůstek proti kontrole, DSR s N = 472 + varianty, holdout neotevřený do zmrazení).
- **POWER_NO-GO:** N_eff < 300 nebo holdout < 75 ⇒ dle P1 se backtest **nespouští** (ani s uvolněnými prahy — změna
  prahů 3×/1,5×/−2 % po pohledu na počty by byla ladění). Kandidát se uzavře jako NO-GO power, N +0.
- Výsledek kroku 0 se nezávisle přepočte z `hourly_fee.csv.gz` + Vision (testy `tests/test_eth_fee_relief_step0.py`).

## DODATEK 1 (2026-12-17 ~15:55 UTC, po neúspěšném 1. běhu, **před jakýmikoli daty**) — jen implementace

1. běh (Actions 50084288287, `f4401b1`) skončil `DATA_BLOCKED` výjimkou ve stahování: `cloudflare-eth.com` odmítá
`eth_feeHistory` s blockCount > 10 (−32047) a jeden blok délky 1024 vyčerpal 6 pokusů. Nevznikla žádná hodinová řada,
žádné ceny ani počty spouštěčů (`hours`, `vision`, `triggers` = null) ⇒ nic nebylo viděno. Opravy (signál, data, období,
přiřazení, brány §5 **beze změny**):
- endpoint, který odmítne blockCount 1024 kvůli rozsahu, se pro stahování po 1024 vyřadí (zapisuje se `range_limited`);
  pokusů 16 místo 6, 4 vlákna místo 6, chyby po endpointech v `endpoint_errors`, bloky se ukládají do cache (pokračování);
- křížová kontrola (§2) porovná u každého 100. bloku délky 1024 čas prvního bloku a **prvních 10** hodnot base fee
  z jiného endpointu (blockCount 10, aby ji zvládly i omezené endpointy); bit-shoda, 0 neshod — beze změny.
Verdikt 1. běhu je neplatný jako technická chyba runneru, ne jako DATA_BLOCKED zdroje.
