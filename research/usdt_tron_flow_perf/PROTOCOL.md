# USDT_TRON_FLOW_1D — výkonnostní PAPER backtest (**FROZEN 2026-12-23 ~15:15 UTC = čas commitu, před stažením cen perpu a fundingu**)

Výhradně PAPER, autopilot běh #283 (Claude). Větev `research/usdt-tron-flow-perf-20261223` z `research/usdt-tron-flow-step0c-20261223`
@ `1cb5af4`. Navazuje na krok 0 (`63996c8` → MAPPING_SUSPECT `7431866`) a krok 0c (`e52ba86` → **GO_PERF_PROTOCOL** `517238b`,
draft PR #153) a předepsaný obsah z PROTOCOL.md kroku 0 §4.6, RESULTS 0c „Další krok“, DIAG_2024.md §3 a oponentury GPT-LEAD
(PR #153 review 6478871220, komentář 7992165187). Podle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“ je oponentura asynchronní
a neblokuje PAPER backtest v izolované větvi; je povinná až před sloučením, nasazením nebo zapojením do běžícího PAPER bota.

**Ceny BTCUSDT perpu ani funding nebyly v této session staženy ani prohlíženy** (shell nemá přístup na binance.vision). Kroky 0/0c
viděly jen spot BTC 1d close pro překryv |ρ_s(x, r1/r7)| (minulé výnosy před rozhodnutím), žádný výnos po rozhodnutí.
Data stáhne až Actions po commitu `RUN_REQUEST`. **Apriorní očekávání: nízké** (rodina „tok stablecoinů → BTC“ bez doložené
velikosti efektu; hrana musí přesáhnout 3× náklad).

## 0. ZÁZNAM ROZHODNUTÍ O VALIDITĚ DAT (před spuštěním; GPT-LEAD bod 3)

| Bod | Stav | Rozhodnutí |
|---|---|---|
| Mapa emitenta (0c) | corr měsíčních změn 0,978, úroveň −0,05 % vs DefiLlama (91 měs.) | **přijata** |
| Reziduum 2024 (−17 %, −1,823 mld) | lokalizováno do benchmarku (DefiLlama `circ+unrel` ≠ on-chain mint−burn 2022-06…2024-12), mechanismus UNRESOLVED | **DATA-QUALITY RISK (omezený)** — nekalibruje se žádná adresa ani benchmark; citlivost §5 |
| PIT příslušnost BASE_T | 0 událostí před prvním použitím; posun aktivace TBPx na 2021-04-21 = 0 změn; vypuštění TBPx 2024 = 0 změn toků (doplněk GPT-LEAD 7992165187) | **doloženo na uložených datech** (ne důkaz úplnosti TronGrid) |
| Úplnost TronGrid | sonda mezer 0; proti nezávislému čítači nelze dokázat | omezení, uvedeno |
| Identita událostí | 15 175 po sjednocení, 86 očekávaných duplicit mezi zdroji, 0 kolizí uvnitř zdroje | přijato |

⇒ **Data přijata pro výkonnostní běh s štítkem DATA-QUALITY RISK (omezený). Rozhoduje frozen hlavní varianta; citlivost §5 se
jen vykazuje** (změna znaménka E ve vývoji bez skokových měsíců se v RESULTS uvede jako varování robustnosti, verdikt nemění).

## 1. Hypotéza a jediná specifikace (bez mřížky)

H1: v den D, kdy čistý přírůstek oběhu USDT na Tronu za den D−1 je kladný a ≥ 80. percentil předchozích 365 platných dní
(TRUE(D) přesně dle frozen 0c: `audit_0c.daily_pit` + `core.states`, ověřeno proti `step0c.json`: TRUE 617, platné 2 526,
epizody 339 / holdout 102 — neshoda ⇒ INVALID_RUN), má BTCUSDT perp vyšší výnos následujících 24 h než v průměrný platný den.
Znaménko pevné (long).

- Rozhodnutí v D 00:00 UTC; používá jen x(D−1) (okno dne [x 00:00 − 30 min, x+1 00:00 − 30 min), finalita 30 min — beze změny 0b §3).
- Pozice: TRUE(D) ⇒ long 1× kapitálu po celý den D; FALSE/UNKNOWN ⇒ hotovost (0, bez úroku). Žádná páka nad 1, žádný short.
- Vstup = open 1d svíčky BTCUSDT UM perpu D (00:00), výstup/ocenění = close téže svíčky (≈ open D+1). Navazující TRUE dny =
  držení bez obchodu (náklad jen při vstupu FALSE→TRUE a výstupu TRUE→FALSE). Den bez svíčky (open time přesně D 00:00) ⇒ neplatný,
  bez pozice (evidováno).
- Segmenty nezávislé: **vývoj** D 2020-01-01 … 2024-12-31, **holdout** 2025-01-01 … 2026-11-30 (= 0b/0c). Na hranici povinný výstup
  (2024-12-31) a nový vstup (2025-01-01), poslední den 2026-11-30 povinný výstup.
- Holdout BTC 2025–2026 viděly jiné BTC/XS testy ⇒ **REUSED**; čistý OOS = jen případný forward PAPER.

## 2. Data (jen veřejné Binance Vision, bez klíčů; každý zip ověřen `.CHECKSUM`, SHA-256 do `run/sources.json.gz`)
- `data/futures/um/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-<YYYY-MM>.zip`, 2020-01 … 2026-11 (chybí ⇒ výjimka, INVALID_RUN).
- `data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-<YYYY-MM>.zip`, tytéž měsíce. Funding dne D = Σ sazeb s časem
  v (D 00:00, D+1 00:00]; long platí kladnou sazbu (notional = 1 kapitálu, zjednodušení). Chybí-li měsíční soubor D nebo D+1 ⇒
  **fallback** 0,03 %/den jako náklad (evidováno; 2026-11-30 bude fallback, protože 2026-12 ještě neexistuje).
- Signál: uložená data 0b/0c (SHA dle `step0c.json.inputs`), žádné nové stahování z TronGrid/DefiLlama.
- Časové razítko > 10^14 ⇒ µs → ms.

## 3. Náklady
×1: 9,5 bp fee + 2 bp skluz = **11,5 bp/stranu** (vstup i výstup). ×2/×3 násobí fee+skluz; funding je skutečný (nenásobí se).
11,5 bp je předpoklad (taker + skluz pro BTCUSDT perp), ne měřená cena.

## 4. Baseline a benchmarky
(a) **no-trade** (hotovost, 0); (b) **vždy-long** BTCUSDT perp všechny platné dny, **hrubě** (bez nákladů a fundingu — přísnější
pro G7/G8); (c) vždy-long s fundingem jen popisně.

## 5. Statistiky
Denní řada strategie = všechny platné dny segmentu (hotovost = 0). E = průměr výnosu perpu v TRUE dny − průměr všech platných dnů
(„TRUE vs všechny platné dny“). NW t (Bartlett, lag 5) sklonu OLS r_D = a + b·1{TRUE(D)}. Placebo: všechny kruhové posuny
indikátoru vůči výnosům o k ∈ [30, n−30] dní (zachovává autokorelaci obou řad), p = (1 + #{E_k ≥ E}) / (1 + K). Stacionární
blokový bootstrap (Politis–Romano, střední blok 10 dní, 5 000 opakování, seed 20261223) — 95% interval E jen popisně.
DSR (Bailey–López de Prado, V[SR] 0,5 anualizovaný, 365 d) z denních ln(1 + čistý ×2), **N = 485** = 482 + USDT_MINT_FLOW_1D
(rodina, PROTOCOL kroku 0 §0) + tato primární + citlivost bez skokových měsíců.
Citlivost (DIAG_2024 §1, ex ante, nevybírá se): totéž bez dnů D, jejichž D−1 leží v měsíci se skokem gap > 0,5 mld — oba měsíce
každého skoku: 2021-04, 2021-05, 2022-05, 2022-06, 2022-11, 2022-12, 2023-01, 2023-07, 2023-08, 2024-08, 2024-09, 2024-11,
2024-12, 2025-02, 2025-03, 2025-04 (16). Popisně dále: expozice, obrat, Σ funding, roky 2020–2024, no-trade/vždy-long.
Práh epizod ve vývoji stanoven předem: **≥ 150** (0c: 237); holdout ≥ 75 (0c: 102).

## 6. Brány (fail closed, jediné vyhodnocení, bez ladění)
- **G1 data/síla:** CHECKSUM všech zipů (jinak výjimka), dny s platným stavem bez ceny ≤ 0,5 %, fallback fundingu ≤ 5 % dnů
  s pozicí, epizody vývoj ≥ 150 a holdout ≥ 75, nezávislý přepočet `recount_perf.py` = MATCH (≤ 1e−9). Jinak **INCONCLUSIVE**.
- **G0 předbrána (jen vývoj, ×1):** E ≥ 3 × c̄, kde c̄ = 2 × 11,5 bp × (epizody / TRUE dny) + max(0, průměrný funding na TRUE den),
  **a** NW t sklonu ≥ 2. Neprojde ⇒ **NO-GO**, holdout se neotevře (řádky holdoutu se nezapíší).
- G2 vývoj ×2: Σ ln(1 + čistý) > 0.
- G3 placebo vývoj: p ≤ 0,05.
- G4 DSR vývoj ×2 (N 485) ≥ 0,95.
- G5 walk-forward: v ≥ 3 z 5 let 2020–2024 Σ ln(1 + čistý ×2) > 0 **a** v ≥ 3 z 5 let E > 0.
- G6 holdout (jednou) ×2: Σ ln(1 + čistý) > 0 **a** E > 0.
- G7 riziko: max DD čistý ×2 ve vývoji i holdoutu ≤ 0,6 × max DD vždy-long (hrubě) v témž segmentu.
- G8 alfa: OLS denních čistých ×2 na vždy-long hrubě (platné dny, s interceptem): vývoj α > 0 a NW t(y − β̂x) ≥ 1,65; holdout α > 0.

## 7. Verdikt a evidence
**GO_FORWARD_PAPER** ⇔ G0–G8 ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu (ne „zisková strategie“, bez Renderu, bez merge;
před zapojením do běžícího PAPER bota oponentura ChatGPT/Dot a řádek SCHVÁLENO). Jinak **NO-GO** (G1 ⇒ INCONCLUSIVE). Registr
**N +3** (482 → 485). Po výsledku žádné varianty (jiný percentil, okno, horizont, zpoždění, short, páka, spot, ETH, filtr režimu).
Výstupy: `run/results.json`, `run/daily.csv.gz` (řádky po dnech = obchody; vstup/výstup), `run/sources.json.gz`, `run/recount.json`,
`RESULTS.md`. Kód `perf.py`, `recount_perf.py`, testy `tests/test_usdt_tron_flow_perf.py` (11, vč. syntetické hranice dne/finality
Dot R1 bod 3/4), workflow `.github/workflows/usdt-tron-flow-perf.yml` spouštěný commitem `RUN_REQUEST`; hashe v `FROZEN.sha256`
před `RUN_REQUEST`.

## 8. Omezení (vědomě, ex ante)
ZIP ≠ živá dostupnost (živě TronGrid + REST v 00:00); 1d close ≈ open D+1; funding na vstupní notional; náklady předpoklad;
DATA-QUALITY RISK §0; mapa = volající Issue/Redeem; REUSED holdout; jeden instrument (BTC) — závěr se nepřenáší na XRP bez
nového testu.
