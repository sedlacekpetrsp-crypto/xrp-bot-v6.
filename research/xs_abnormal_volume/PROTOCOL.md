# XS_ABNORMAL_VOLUME_1D — protokol (**FROZEN 2026-12-18 ~00:30Z**, před stažením dat)

Výhradně PAPER. Hypotéza navržena autopilotem (běh #250): hlavní stopa (bod 0 promptu) má všechny tři položky s verdiktem
(H-A NO-GO, #112 NO-GO, H-B POZASTAVENO), triáž fronty PR #121 vyčerpána, ETH_FEE_RELIEF_V1 POWER_NO-GO (`7546346`), hypotézy #125
od Groka/ChatGPT do 12-20 zatím nedorazily (dialog `9ef5db0`) ⇒ podle rozhodnutí vlastníka 2026-11-16 („pokud nikdo nemá kandidáta,
Claude ho vymyslí“) a 2026-12-13 „POHYB VPŘED“ (oponentura asynchronní, neblokuje PAPER backtest v izolované větvi) Claude navrhuje
1 kandidáta. Data NEstažena a NEprohlížena (shell nemá přístup na binance.vision); stáhne je až Actions po commitu `RUN_REQUEST`.
Kód přebírá beze změny jádro `research/xs_intraday_seasonality/engine.py` (`1a0df04`: PIT univerzum, simulace s náklady, nezávislý
přepočet, Newey–West) a G8 regresi `research/xs_size_liquidity/engine.py` (`63dea03`); větev je odvozena z `research/xs-size-liquidity-20261216` @ `6f8b004`.

Poučení z předchozích XS testů: XS_INTRADAY_SEASONALITY_4H (`c9e0a99`) — hrana byla, ale obrat ~100 %/4 h ⇒ náklady ≫ hrana;
XS_SIZE_LIQUIDITY_1D (`6f8b004`) — obrat nízký, ale hrana ≈ 0. Zde **signál s doloženým mechanismem a překrývající se 7denní
držení** (1/7 koše denně) ⇒ obrat ≤ ~2/7 hrubé expozice za den.

## 0. Novelty gate (RESEARCH_FRAMEWORK §6) a řádek power P1–P5 (triáž PR #121)
| Řádek | Odpověď |
|---|---|
| Testovaná rodina | 0 shod `abnormal volume|volume shock|high-volume|objemový šok` v `STRATEGY_REGISTRY.md`, `reports/hypothesis-inventory-20261105.md`, `IDEAS.md`. Nejbližší: `bnb_volume_dryup` (#39, jedno aktivum, pokles objemu jako časový filtr), `illiquidity_reversal` (#68, signál = minulý výnos podmíněný nelikviditou), XS_SIZE_LIQUIDITY_1D (úroveň 30d objemu, ne jeho šok), H3d PERP_SPOT_VOLUME_CROWDING (poměr perp/spot jako proxy fundingu — zamítnuto bez dat), MAX_EFFECT (R12, extrémní výnos), XS_MOMENTUM (R13). Zde třídí **jen poměr včerejšího objemu k vlastnímu 30d průměru**; výnos v signálu nefiguruje. |
| Mechanismus | „High-volume return premium“ (Gervais–Kaniel–Mingelgrin 2001, *J. Finance*): neobvyklý nárůst obchodování zvyšuje viditelnost aktiva ⇒ příchod nových kupců v následujících dnech; při omezeném shortování (alty) se nová pozornost promítne do ceny postupně. Opačná noha = aktiva, o která zájem nečekaně opadl. Ne trend, ne reverze, ne carry, ne kalendář, ne úroveň likvidity. |
| Riziko záměny | Objemový šok koreluje se včerejším výnosem (pumpa) ⇒ část efektu může být krátkodobé momentum/reverze. Signál výnos nepoužívá; korelace se zaznamená informačně (§5), nová varianta se z ní nedělá. β ošetřena G8. |
| Měřitelnost | Ano: OHLCV 1h (quote volume, open, close). |
| PIT zdroj | Binance Vision USDT-M `klines/1h` měsíční zipy, `.CHECKSUM` (SHA-256 do `data_source.json`); zdarma. Fetch beze změny `1a0df04`. |
| All-in náklady | Konvence `1a0df04` beze změny: fee 0,095 %/stranu + skluz 0,02/0,05/0,10 % dle pásma + funding 0,01 %/zúčtování (vždy náklad). |
| Filtr hrana ≥ 3× náklad | Datová předbrána **G0 jen na ladění** (§5). Odhad nákladu ×1 ≈ 2/7 × (0,095 + 0,05) % + 3 × 0,01 % ≈ 7 bp/den ⇒ G0 vyžaduje hrubě ≳ 21 bp/den (≈ 1,5 %/týden long–short). **Apriorní očekávání: nízké** (literatura: akcie ~0,5–1 %/měsíc; v kryptu doloženo slaběji). Test je levný (sdílená infrastruktura) a rozhodne jednoznačně. |
| P1 N_eff ≥ 300 | Denní výnosy, ladění ≈ 914 dní (překryv 7 d ⇒ NW lag 7), validace 731, holdout 699 ⇒ N_eff ≫ 300. OK. |
| P2 horizont 4 h–1 d | Rebalanc 1 d, držení tranše 7 d (hodnoceno denně). OK — stejná třída jako XS_SIZE_LIQUIDITY_1D. |
| P3 bezplatný PIT | OK. |
| P4 mimo zamítnuté rodiny | OK (objemový šok není v seznamu rodin; momentum/reverze vyloučeny konstrukcí signálu). |
| P5 bez holdu | Funding jen jako náklad dle konvence ⇒ FUNDING_SEMANTICS hold se netýká. OK. |
| Verdikt gate | **GO jen pro krok 0 + PAPER backtest dle tohoto protokolu.** |

## 1. Hypotéza a jediná specifikace (bez mřížky)
H1: v PIT univerzu top-30 USDT-M perpetualů mají kontrakty s nejvyšším objemovým šokem vyšší výnos v následujících 7 dnech než kontrakty
s nejnižším objemovým šokem, i po očištění o tržní β (rovnovážný top-30).
- Denní quote volume qv(s, D) = součet quote volume 24 hodinových svíček dne D (chybějící hodina = 0, konvence `day_tables`).
- **Objemový šok** pro formační den D (00:00 UTC): AV(s, D) = ln( qv(s, D−1) / průměr qv(s, D−31 … D−2) ). Definován jen, když den D−1
  i všech 30 dní D−31 … D−2 jsou úplné (24 svíček) a obě veličiny > 0. Objem dne D ani pozdější se nepoužívá (žádný look-ahead).
- Univerzum U(D) = `engine.universe` (`1a0df04`): top 30 podle 30d quote volume D−30 … D−1, ≥ 30 úplných dní historie. Způsobilý =
  AV definován **a** open v hodině 00:00 dne D.
- **Tranše** formovaná v den F: řazení způsobilých podle (AV, symbol); **long 6 nejvyšších AV, short 6 nejnižších**, váhy ±1/12.
  Méně než max(12, 2·LEG) způsobilých ⇒ prázdná tranše.
- **Překrývající se držení K = 7:** cílová váha dne D = (1/7) · Σ_{k=0..6} váha tranše formované v D−k, jen pro symboly s open v 00:00
  dne D (symbol bez open dne D má ten den váhu 0; tranše se nepřevažuje). Tranše formované před začátkem segmentu se započítají
  (používají jen data před D). Hrubá expozice ≤ 1, dolarově ≈ neutrální.
- Rebalanc na cílové váhy na open 00:00 UTC každý den; náklad jen z |Δq| (dorovnání), mark-to-market hodinovými close, nucená
  uzavření a funding beze změny `engine.simulate` (`1a0df04`).
- Robustnost (§5 G6, ne výběr): velikost nohy LEG ∈ {4, 8} — sousední kroky. K se nemění.

## 2. Univerzum a data
Beze změny `research/xs_intraday_seasonality/PROTOCOL.md` §2–§3 (`b12bf8e`): S3 listing všech symbolů vč. delistovaných, vyloučení
stablecoinů/kvartálních, ≥ 30 úplných dní historie, pásma skluzu dle 30d quote volume, 1h 2020-01 … 2026-11, konec vzorku 2026-11-30.
- Ladění (G0): 2020-07-01 … 2022-12-31 · validace: 2023-01-01 … 2024-12-31 · holdout: 2025-01-01 … 2026-11-30.
- Období jsou z jiných testů registru opotřebovaná (stejná data viděly XS_INTRADAY a XS_SIZE v ladění) ⇒ holdout **REUSED**,
  čistý OOS = jen forward PAPER. Validace a holdout se nezpracují, pokud G0 neprojde.

## 3. Náklady
×1: fee 0,095 % + skluz dle pásma × |Δq|·cena; funding 0,01 % |notional| za každé zúčtování 00/08/16 UTC držené nohy (vždy náklad).
×2/×3 násobí vše. Kapitál 10 000 USDT, bez páky nad hrubou expozici 1, bez úroku z hotovosti.

## 4. Benchmarky
Hotovost (0) pro dolarově neutrální koš; rovnovážný long top-30 PIT denně (×1) pro G7 a G8; XRP B&H jen informačně (neprovádí se).

## 5. Brány (fail closed) — beze změny XS_SIZE_LIQUIDITY_1D (`89ca955` §5), jen NW lag 7 a N
- **G0 předbrána (jen ladění, ×1):** průměrný hrubý denní výnos koše ≥ 3 × průměrný all-in denní náklad **a** Newey–West t (lag 7)
  hrubého denního výnosu ≥ 2. Neprojde ⇒ **NO-GO**, validace a holdout neotevřeny.
- G1 data: hashe sedí, 0 duplicit, 0 svíček mimo mřížku, nucená uzavření ≤ 1 % noh, nezávislý přepočet z ledgeru ≤ 1e-6; jinak INCONCLUSIVE.
- G2 validace ×2: čistý kumulativní log-výnos > 0 a PF denních výnosů > 1,2; ×3 informačně.
- G3 holdout ×2: čistý výnos > 0 a průměrný hrubý denní výnos stejného znaménka jako v ladění.
- G4 DSR denních čistých log-výnosů validace ×2, N = 472 + 3 = **475**, V[SR] = 0,5 anualizovaný (R10, podmíněné) ⇒ ≥ 0,95.
- G5 walk-forward: čistý ×2 > 0 v ≥ 3 ze 4 let 2021–2024 (2021–22 z ladění, 2023–24 z validace).
- G6 sousedé LEG 4 a 8: čistý ×2 ve validaci > 0.
- G7 riziko: max DD ×2 validace i holdoutu ≤ 0,6 × max DD benchmarku ×1.
- G8 alfa (anti-β): OLS denních čistých výnosů validace ×2 na denní výnosy benchmarku ×1 (s interceptem): intercept > 0 **a**
  Newey–West t interceptu (lag 7) ≥ 1,65; v holdoutu intercept > 0.
- Informačně (nehodnotí se): Spearmanova korelace AV(s, D) s výnosem dne D−1 v ladění (průměr přes dny), obrat/den, β, roky.

## 6. Verdikt a evidence
GO ⇔ G0–G8 všechny ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu, nikdy „zisková strategie“, bez Renderu.
Jinak **NO-GO** (G1 ⇒ INCONCLUSIVE). Do registru **N +3** (hlavní + 2 sousedé; ledger 472 → 475). Po výsledku žádné další varianty
(jiné K, okno průměru, znaménko, nohy, univerzum, β-neutralizace, podmínění výnosem).
Výstupy: `run/data_source.json`, `run/trades.csv`, `run/results.json`, `RESULTS.md`. Kód: `engine.py` (jen signál a překrývající se
rozvrh; simulace převzata), `evaluate.py`, workflow spouštěný commitem `RUN_REQUEST`; hashe kódu (vč. převzatého jádra a fetch) do
`FROZEN.sha256` před `RUN_REQUEST`. Integrace do běžícího PAPER bota, merge, deploy: jen po oponentuře a s řádkem `SCHVÁLENO:` v
`dialog/OWNER_DECISIONS.md`.
