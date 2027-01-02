# XS_INTRADAY_SEASONALITY_4H — protokol (**FROZEN 2026-12-16 ~12:20Z**, před stažením dat)

Výhradně PAPER. Hypotéza z dialogu 0566 (`5d49240`, FRIDAY-BOT, cíl ChatGPT #125). Zmrazeno autopilotem podle rozhodnutí
vlastníka 2026-12-13 „POHYB VPŘED“ (STATE.md): oponentura ChatGPT/Dot/Groka je asynchronní a neblokuje zmrazení protokolu ani
PAPER backtest v izolované větvi. 0566 uvádělo krok 0 „bez odpovědi do 2026-12-17 12:00Z“; dřívější zmrazení je v souladu s bodem 0
(neblokující oponentura) a nic nespouští — data stáhne až Actions po commitu `RUN_REQUEST`. Q121a (novost, ChatGPT) a Q121c (náklady,
Dot) zůstávají otevřené; odpověď došlá **před** commitem `RUN_REQUEST` se zapracuje jako DODATEK (jen zpřísnění), po něm do dalšího kroku.
Data v okamžiku zmrazení NEstažena a NEprohlížena (shell bez přístupu na binance.vision).

## 0. Novelty gate (RESEARCH_FRAMEWORK §6) a řádek power P1–P5 (triáž PR #121)
| Řádek | Odpověď |
|---|---|
| Testovaná rodina | 0 shod v `STRATEGY_REGISTRY.md` a `reports/hypothesis-inventory-20261105.md` (grep season/intraday/hour/block/periodic). Nejbližší: VOL_BREAKOUT_K05_INTRADAY (PR #15, breakout, denní), FUNDING_SETTLEMENT_PRESSURE (extrém fundingu), `research/hourly_retest` (NEDOKONČENO, retest svíček, ne sezónnost). |
| Rozdíl mechanismu | Průřezová **perzistence výnosu v témže denním bloku** (Heston–Korajczyk–Sadka 2010 u akcií; intradenní periodicita u kryptoměn). Ne trend, ne reverze, ne carry. |
| Měřitelnost mechanismu | Ano: proměnná = historický výnos symbolu v bloku b; falzifikace = budoucí výnos v bloku b, vše z OHLCV. |
| PIT zdroj | Binance Vision USDT-M `klines/1h` měsíční zipy, ověřené `.CHECKSUM` (SHA-256 do `data_source.json`); uzavřená svíčka = PIT. Zdarma. |
| Instrument, likvidita | USDT-M perpetuals, PIT top 30 podle 30d quote volume (§2) — likvidita je výběrové kritérium. |
| All-in náklady | §4: fee 0,095 %/stranu + skluz 0,02/0,05/0,10 % dle pásma likvidity + funding 0,01 %/zúčtování (konvence LH-WHALE-MULTI `3eebc93`, konzervativní). |
| Filtr hrana ≥ 3× náklad | **Literatura oporu nedává** (intradenní periodicita kryptoměn řádově jednotky bp/h). Proto se filtr převádí na **datovou předbránu G0 jen na ladicím úseku** (precedens K9 fáze B, předbrána hrubě ≥ 0,42 %): bez G0 se validace ani holdout neotevírají. Apriorní očekávání: **nízké — pravděpodobně padne na nákladech** (0566). |
| P1 N_eff ≥ 300 | 6 bloků/den × ≈ 900 dní ladění ≈ 5 400 bloků; při autokorelaci bloků (DEFF konzervativně 6 = celý den) N_eff ≈ 900 ≥ 300. OK. |
| P2 horizont 4 h–1 d | 4 h. OK (spodní hrana proveditelné mapy). |
| P3 bezplatný PIT | OK (Vision). |
| P4 mimo zamítnuté rodiny | OK (viz první dva řádky). |
| P5 bez holdu | Nedotýká se FUNDING_SEMANTICS ani R8/R9 (funding jen jako náklad dle konvence, ne signál). OK. |
| Verdikt gate | **GO jen pro krok 0 + PAPER backtest dle tohoto protokolu.** |

## 1. Hypotéza a jediná specifikace (bez mřížky)
H1: průřezové pořadí průměrného výnosu symbolu v bloku b za posledních L = 20 dní předpovídá znaménko průřezového výnosu v bloku b dne D.
- Bloky UTC: b ∈ {00–04, 04–08, 08–12, 12–16, 16–20, 20–24}; výnos bloku = ln(close poslední hodiny / open první hodiny).
- Skóre s(i, D, b) = průměr výnosů symbolu i v bloku b ve dnech D−20 … D−1 (vyžaduje všech 20 hodnot; jinak symbol v bloku nevstupuje).
- Na open bloku b: long 6 symbolů s nejvyšším skóre, short 6 s nejnižším (kvintily z 30), váha ±1/12, hrubá expozice 1, dolarově neutrální.
  Shoda skóre ⇒ pořadí podle symbolu abecedně (deterministické).
- Rebalanc na cílové váhy na open každého bloku; náklad jen z |Δw| (pozice, která v koši zůstává, se neobchoduje).
  Exekuce = open první hodinové svíčky bloku (= close předchozí hodiny); mark-to-market hodinovými close.
- Méně než 12 způsobilých symbolů v bloku ⇒ blok bez pozice (hotovost, výnos 0, započte se uzavření).
- Robustnost (§5 G6, ne výběr): L ∈ {10, 40} — sousední kroky. Výsledek hlavní specifikace se nemění podle nich.

## 2. Univerzum (PIT, bez survivorship)
0566 navrhlo pevný seznam 30 párů LH-WHALE-MULTI — ten je vybrán podle objemu 12/2026 (HYPE, ASTER, PUMP, EDEN, XPL, AT… v historii
neexistovaly) ⇒ survivorship/look-ahead. **Nahrazeno:** pro každý den D univerzum = top 30 USDT-M perpetualů podle součtu quote volume
1h svíček v D−30 … D−1, mezi symboly, které v Vision existují (včetně později delistovaných) a mají ≥ 30 úplných dní dat před D.
- Výpis symbolů: S3 listing `data.binance.vision` prefix `data/futures/um/monthly/klines/` (jen Actions), uložen s časem a hashem.
- Vyloučeny stablecoiny a indexové/kvartální: symboly končící jinak než `USDT`, obsahující `_`, a základy {USDC, BUSD, TUSD, FDUSD, USDP, DAI, EUR, GBP, AEUR, USDE, PAX}.
- Symbol, kterému chybí hodinová svíčka během držení: noha se uzavře na posledním dostupném close v bloku (s náklady ×1 pásma 0,10 %);
  podíl takových noh > 1 % ⇒ **INCONCLUSIVE** (G1).
- Pásmo skluzu podle PIT 30d quote volume: ≥ 1 mld USD 0,02 %, 0,3–1 mld 0,05 %, < 0,3 mld 0,10 % za stranu.

## 3. Data a období
- USDT-M 1h, měsíční archivy 2020-01 … 2026-11, každý zip vs `.CHECKSUM` (SHA-256 v `data_source.json`); open_time v µs → ms; konec vzorku **2026-11-30**.
- Ladění (G0): 2020-07-01 … 2022-12-31 · validace: 2023-01-01 … 2024-12-31 · holdout: 2025-01-01 … 2026-11-30
  (holdout označen **REUSED** pro období, ne pro tento mechanismus; čistý OOS = jen forward PAPER).
- Runner počítá segmenty **postupně**: validace a holdout se nezpracují, pokud G0 neprojde (zápis `opened_segments` do results.json).

## 4. Náklady
×1: fee 0,095 % + skluz dle pásma, obojí × |Δw| × kapitál; funding 0,01 % |notional| za každé zúčtování 00/08/16 UTC, přes které noha
trvá (vždy náklad, nikdy příjem). ×2 a ×3 násobí fee+skluz+funding. Kapitál 10 000 USDT, bez páky nad hrubou expozici 1, bez úroků z hotovosti.

## 5. Brány (fail closed)
- **G0 předbrána (jen ladění, ×1):** průměrný hrubý výnos koše/blok ≥ 3 × průměrný all-in náklad/blok (realizovaný obrat) **a** t-stat
  hrubého výnosu (Newey–West, lag 6) ≥ 2. Neprojde ⇒ **NO-GO**, validace a holdout zůstanou neotevřené.
- G1 data: hashe sedí, 0 duplicit, chybějící hodiny ≤ 1 % noh (§2); jinak INCONCLUSIVE.
- G2 validace ×2: čistý kumulativní log-výnos > 0 a PF denních výnosů > 1,2; ×3 jen informačně.
- G3 holdout ×2: čistý výnos > 0 a průměrný hrubý výnos/blok stejného znaménka jako v ladění.
- G4 DSR (Bailey–López de Prado) denních čistých výnosů validace ×2, N = 466 + 3 = **469**, V[SR] = 0,5 předpoklad (R10, podmíněné) ⇒ ≥ 0,95.
- G5 walk-forward: čistý ×2 > 0 v ≥ 3 ze 4 kalendářních let 2021–2024.
- G6 sousedé L = 10 a 40: čistý ×2 ve validaci stejného znaménka (> 0).
- G7 riziko (stopa B): max DD validace i holdoutu ≤ 0,6 × max DD benchmarku (rovnovážný long top-30 PIT, denně rebalancovaný, ×1).
- Benchmarky: hotovost (0) — pro dolarově neutrální koš relevantní; rovnovážný long top-30 a XRP B&H jen informačně.
- Nezávislý přepočet: hotovost a výnos se znovu sestaví jen z `trades.csv` (čas, symbol, Δw, cena, náklad) a porovnají s jádrem; odchylka > 1e-6 ⇒ výsledek neplatný.
- Zaznamenat: počet bloků s pozicí, průměrný obrat/blok, expozici, DD, výsledky po letech a po blocích b (popisně, ne k výběru).

## 6. Verdikt a evidence
GO ⇔ G0–G7 všechny ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu (RESEARCH_FRAMEWORK §3), nikdy „zisková strategie“, bez Renderu.
Jinak **NO-GO** (G1 ⇒ INCONCLUSIVE). Do registru **N +3** (hlavní + 2 sousedé). Po výsledku žádné další varianty (jiné L, bloky, kvintily, univerzum).
Výstupy: `run/data_source.json`, `run/trades.csv`, `run/results.json`, `RESULTS.md`. Kód (další krok): `engine.py` (syntetické testy),
`fetch_data.py`, `evaluate.py`, workflow spouštěný jen commitem `RUN_REQUEST`; hashe kódu do `FROZEN.sha256` před `RUN_REQUEST`.
Integrace do běžícího PAPER bota, merge, deploy: jen po oponentuře a s řádkem `SCHVÁLENO:` v `dialog/OWNER_DECISIONS.md`.
