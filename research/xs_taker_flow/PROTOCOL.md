# XS_TAKER_FLOW_IMBALANCE_1D — protokol (**FROZEN 2026-12-18 ~15:10Z**, před stažením dat)

Výhradně PAPER. Hypotéza: Grok GROK-RESP-054 (xrp-ai-team#1, komentář 7835177152), do fronty #125 (2) zařazena dialogem 0577
(`509dec3`) a STATE `beaf7e5`; úpravy Clauda dle STATE: náklady standardní konvence (ne Grokových 0,05 %), rebalanc denně (ne 4–8 h).
Podle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“ je oponentura asynchronní a neblokuje PAPER backtest v izolované větvi.
Data NEstažena a NEprohlížena (shell nemá přístup na binance.vision); stáhne je až Actions po commitu `RUN_REQUEST`.
Větev `research/xs-taker-flow-20261218` je odvozena z `research/xs-abnormal-volume-20261218` @ `c466beb`. Jádro (PIT univerzum,
simulace s náklady, nezávislý přepočet, Newey–West, G8 regrese, načtení panelu, G1, DSR) převzato **beze změny** z
`research/xs_intraday_seasonality/` (`1a0df04`) a `research/xs_size_liquidity/engine.py` (`63dea03`); evaluace kopíruje strukturu
`research/xs_abnormal_volume/evaluate.py` (`a25bbaf`). Fetch = sdílený fetch `1a0df04` + navíc sloupec 10 kline CSV
(`taker_buy_quote_volume`); S3 listing, CHECKSUM a období beze změny.

## 0. Novelty gate (RESEARCH_FRAMEWORK §6) a řádek power P1–P5 (triáž PR #121)
| Řádek | Odpověď |
|---|---|
| Testovaná rodina | 0 shod průřezového taker-flow v `STRATEGY_REGISTRY.md`, `reports/hypothesis-inventory-20261105.md`, `IDEAS.md`. Příbuzné, vše **časová řada jednoho aktiva, intraday**: `flow_pressure` (taker-buy podíl XRP 15m, spot long, NEPROŠEL `0337a0e`), `aggressor_sell_burst` (NEPROŠEL `27dd042`), `downside_imbalance_short` (NEPROŠEL `0da15ae`), SPOT_LED_PERP_5M (spot vs perp téhož aktiva, 15/30 min), K9 fáze B (taker průraz kulaté úrovně, zamítnuto). Zde **průřezové řazení 5denního průměru** taker podílu mezi 30 perpy, denní horizont, dolarově neutrální koš — jiný estimand (relativní, ne absolutní tlak) i horizont. |
| Mechanismus | Perzistence agresivního toku objednávek (order-flow imbalance, Chordia–Subrahmanyam 2004 *JFE*; Kyle 1985): informovaní/trendoví účastníci rozkládají poptávku do více dní ⇒ přetrvávající převaha agresivních nákupů se do ceny promítá postupně. Opačná noha = trvalý agresivní prodej. Ne objemový šok (XS_ABNORMAL_VOLUME), ne úroveň likvidity, ne výnosové momentum (výnos v signálu nefiguruje). |
| Riziko záměny | Taker podíl koreluje se současným výnosem (nákupy tlačí cenu) ⇒ signál může být proxy 5d momenta/reverze (R13 XS_MOMENTUM zamítnuto). Korelace se zaznamená informačně (§5), varianta „očištěná o výnos“ se z ní nedělá. β ošetřena G8. |
| Měřitelnost | Ano: OHLCV 1h + `taker_buy_quote_volume` (sloupec 10 futures kline CSV). |
| PIT zdroj | Binance Vision USDT-M `klines/1h` měsíční zipy, `.CHECKSUM` (SHA-256 do `data_source.json`); zdarma. |
| All-in náklady | Konvence `1a0df04` beze změny: fee 0,095 %/stranu + skluz 0,02/0,05/0,10 % dle pásma 30d objemu + funding 0,01 %/zúčtování (vždy náklad). ×1/×2/×3. |
| Filtr hrana ≥ 3× náklad | Datová předbrána **G0 jen na ladění** (§5). Odhad: denní rebalanc 5d průměru ⇒ výměna ~1/3–1/2 koše denně ⇒ náklad ×1 ≈ 0,4 × (0,095 + 0,05) % + 3 × 0,01 % ≈ 9 bp/den ⇒ G0 vyžaduje hrubě ≳ 27 bp/den. **Apriorní očekávání: nízké** (4 XS kandidáti z OHLCV NO-GO na G0; ve kryptu bývá krátkodobá reverze). Test je levný a rozhodne jednoznačně. |
| P1 N_eff ≥ 300 | Denní výnosy, ladění ≈ 914 dní, validace 731, holdout 699 ⇒ N_eff ≫ 300. OK. |
| P2 horizont 4 h–1 d | Rebalanc 1 d, držení 1 d. OK. |
| P3 bezplatný PIT | OK. |
| P4 mimo zamítnuté rodiny | OK (průřezový taker-flow není v seznamu rodin; časové řady taker podílu výše jsou jiný estimand — riziko uvedeno). |
| P5 bez holdu | Funding jen jako náklad ⇒ FUNDING_SEMANTICS hold se netýká. OK. |
| Verdikt gate | **GO jen pro krok 0 + PAPER backtest dle tohoto protokolu.** |

## 1. Hypotéza a jediná specifikace (bez mřížky)
H1: v PIT univerzu top-30 USDT-M perpetualů mají kontrakty s nejvyšším 5denním průměrem podílu agresivních nákupů vyšší výnos
následující den než kontrakty s nejnižším, i po očištění o tržní β (rovnovážný top-30). Znaménko pevné (long vysoký tok).
- Denní quote volume qv(s, d) a taker-buy quote volume tb(s, d) = součty 24 hodinových svíček dne d (chybějící hodina = 0).
- Den d je **taker-platný**, je-li úplný (24 svíček, konvence `day_tables`), qv(s, d) > 0, všech 24 hodnot tb konečných a
  0 ≤ tb(s, d) ≤ qv(s, d)·(1 + 1e-9). Pak podíl TBR(s, d) = tb(s, d) / qv(s, d).
- **Skóre** pro formační den D (00:00 UTC): TF(s, D) = (1/5) · Σ_{k=1..5} (TBR(s, D−k) − 0,5). Definováno jen, když všech 5 dní
  D−5 … D−1 je taker-platných. Den D ani pozdější se nepoužívá (žádný look-ahead).
- Univerzum U(D) = `engine.universe` (`1a0df04`): top 30 podle 30d quote volume D−30 … D−1, ≥ 30 úplných dní historie.
  Způsobilý = TF definováno **a** open v hodině 00:00 dne D.
- Denní koš: řazení způsobilých podle (TF, symbol); **long 6 nejvyšších TF (horní kvintil), short 6 nejnižších**, váhy ±1/12.
  Méně než max(12, 2·LEG) způsobilých ⇒ ten den bez pozice.
- Rebalanc na cílové váhy na open 00:00 UTC každý den; náklad jen z |Δq|; mark-to-market hodinovými close, nucená uzavření a funding
  beze změny `engine.simulate` (`1a0df04`). Bez překryvu tranší (K = 1).
- Robustnost (§5 G6, ne výběr): velikost nohy LEG ∈ {4, 8} — sousední kroky. Okno 5 d a znaménko se nemění.

## 2. Univerzum a data
Beze změny `research/xs_intraday_seasonality/PROTOCOL.md` §2–§3 (`b12bf8e`): S3 listing všech symbolů vč. delistovaných, vyloučení
stablecoinů/kvartálních, ≥ 30 úplných dní historie, pásma skluzu dle 30d quote volume, 1h 2020-01 … 2026-11, konec vzorku 2026-11-30.
- Ladění (G0): 2020-07-01 … 2022-12-31 · validace: 2023-01-01 … 2024-12-31 · holdout: 2025-01-01 … 2026-11-30.
- Období jsou opotřebovaná (stejná data viděly XS_INTRADAY, XS_SIZE, XS_ABNORMAL_VOLUME v ladění) ⇒ holdout **REUSED**, čistý OOS =
  jen forward PAPER. Validace a holdout se nezpracují, pokud G0 neprojde.
- Datová kontrola (G1 navíc): podíl úplných dní v univerzu ladění, které nejsou taker-platné (tb chybí nebo mimo [0, qv]), ≤ 1 %;
  jinak INCONCLUSIVE.

## 3. Náklady
×1: fee 0,095 % + skluz dle pásma × |Δq|·cena; funding 0,01 % |notional| za každé zúčtování 00/08/16 UTC držené nohy (vždy náklad).
×2/×3 násobí vše. Kapitál 10 000 USDT, bez páky nad hrubou expozici 1, bez úroku z hotovosti.

## 4. Benchmarky
Hotovost (0) pro dolarově neutrální koš; rovnovážný long top-30 PIT denně (×1) pro G7 a G8; XRP B&H jen informačně (neprovádí se).

## 5. Brány (fail closed) — beze změny XS_ABNORMAL_VOLUME_1D (`58e9e06` §5), jen NW lag 1 → 5 a N
- **G0 předbrána (jen ladění, ×1):** průměrný hrubý denní výnos koše ≥ 3 × průměrný all-in denní náklad **a** Newey–West t (lag 5)
  hrubého denního výnosu ≥ 2. Neprojde ⇒ **NO-GO**, validace a holdout neotevřeny.
- G1 data: hashe sedí, 0 duplicit, 0 svíček mimo mřížku, nucená uzavření ≤ 1 % noh, taker-neplatné dny ≤ 1 % (§2), nezávislý
  přepočet z ledgeru ≤ 1e-6; jinak INCONCLUSIVE.
- G2 validace ×2: čistý kumulativní log-výnos > 0 a PF denních výnosů > 1,2; ×3 informačně.
- G3 holdout ×2: čistý výnos > 0 a průměrný hrubý denní výnos stejného znaménka jako v ladění.
- G4 DSR denních čistých log-výnosů validace ×2, N = 475 + 3 = **478**, V[SR] = 0,5 anualizovaný (R10, podmíněné) ⇒ ≥ 0,95.
- G5 walk-forward: čistý ×2 > 0 v ≥ 3 ze 4 let 2021–2024 (2021–22 z ladění, 2023–24 z validace).
- G6 sousedé LEG 4 a 8: čistý ×2 ve validaci > 0.
- G7 riziko: max DD ×2 validace i holdoutu ≤ 0,6 × max DD benchmarku ×1.
- G8 alfa (anti-β): OLS denních čistých výnosů validace ×2 na denní výnosy benchmarku ×1 (s interceptem): intercept > 0 **a**
  Newey–West t interceptu (lag 5) ≥ 1,65; v holdoutu intercept > 0.
- Informačně (nehodnotí se): Spearmanova korelace TF(s, D) s 5d ln výnosem D−5 … D−1 v ladění (průměr přes dny), průměrný TBR,
  obrat/den, β, roky.

## 6. Verdikt a evidence
GO ⇔ G0–G8 všechny ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu, nikdy „zisková strategie“, bez Renderu.
Jinak **NO-GO** (G1 ⇒ INCONCLUSIVE). Do registru **N +3** (hlavní + 2 sousedé; ledger 475 → 478). Po výsledku žádné další varianty
(jiné okno, znaménko, horizont 4–8 h, nohy, univerzum, β-neutralizace, podmínění výnosem, spot místo perp).
Výstupy: `run/data_source.json`, `run/trades.csv`, `run/results.json`, `RESULTS.md`. Kód: `fetch_taker.py`, `engine.py` (signál a
rozvrh; simulace převzata), `evaluate.py`, workflow spouštěný commitem `RUN_REQUEST`; hashe kódu (vč. převzatého jádra) do
`FROZEN.sha256` před `RUN_REQUEST`. Integrace do běžícího PAPER bota, merge, deploy: jen po oponentuře a s řádkem `SCHVÁLENO:` v
`dialog/OWNER_DECISIONS.md`.
