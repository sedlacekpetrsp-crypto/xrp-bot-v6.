# XS_SIZE_LIQUIDITY_1D — protokol (**FROZEN 2026-12-16 ~19:10Z**, před stažením dat)

Výhradně PAPER. Hypotéza navržena autopilotem (běh #243) podle CHECKPOINT běhu #242 bod (b): hlavní stopa bez otevřeného kandidáta,
#125 hypotézy od Groka/ChatGPT nedorazily (INBOX `b105bbb`: Grok 3/3 kola bez nové hypotézy, Q121a/c bez odpovědi) ⇒ Claude navrhuje
1 kandidáta s **nízkým obratem** mimo zamítnuté rodiny. Zmrazeno dle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“: oponentura
ChatGPT/Dot/Groka je asynchronní a neblokuje zmrazení ani PAPER backtest v izolované větvi. Data NEstažena a NEprohlížena (shell bez
přístupu na binance.vision); stáhne je až Actions po commitu `RUN_REQUEST`. Kód přebírá jádro `research/xs_intraday_seasonality/engine.py`
(`1a0df04`, PIT univerzum, simulace s náklady, nezávislý přepočet) — větev je odvozena z `research/xs-intraday-seasonality-20261216`.

Poučení z XS_INTRADAY_SEASONALITY_4H (`c9e0a99`): hrubá hrana existovala (NW t 4,4), ale obrat ~100 %/4 h ⇒ náklad 18,5 bp/blok ≫ hrana.
Proto zde **pomalu se měnící charakteristika** (likvidita/velikost), denní rebalanc jen dorovnáním vah ⇒ očekávaný obrat řádově jednotky %/den.

## 0. Novelty gate (RESEARCH_FRAMEWORK §6) a řádek power P1–P5 (triáž PR #121)
| Řádek | Odpověď |
|---|---|
| Testovaná rodina | 0 shod `size|market cap|small cap|amihud|liquidity premium` v `STRATEGY_REGISTRY.md` a `reports/hypothesis-inventory-20261105.md`. Nejbližší: `illiquidity_reversal` (#68, reverze podmíněná nelikviditou — jiný signál: minulý výnos), BAB_BETA_8_PERPS (R11, β-neutrální long nízká β), MAX_EFFECT (R12), XS_MOMENTUM (R13), `cross_sectional_rotation` (cenové pořadí). Tento test třídí **jen podle likvidity (30d quote volume)**, výnos v signálu nefiguruje. |
| Rozdíl mechanismu | Prémie za nelikviditu / velikost (Amihud 2002; Liu–Tsyvinski–Wu 2022, *J. Finance* „Common Risk Factors in Cryptocurrency“: faktor velikosti CSMB). Kompenzace za riziko likvidity a omezenou arbitráž, ne trend, ne reverze, ne carry, ne kalendář. |
| Překryv s β (BAB R11 zamítnut) | Long malé / short velké je převážně long β. Aby test nebyl jen zrcadlem zamítnutého BAB, je povinná brána **G8: alfa vůči rovnovážnému top-30 trhu > 0** (§5). Samotné kladné znaménko kvůli β = NO-GO. |
| Měřitelnost | Ano: charakteristika = PIT 30d quote volume; falzifikace = budoucí denní výnos koše; vše z OHLCV. |
| PIT zdroj | Binance Vision USDT-M `klines/1h` měsíční zipy, `.CHECKSUM` (SHA-256 do `data_source.json`); zdarma. Stejný fetch jako `1a0df04`. |
| All-in náklady | Beze změny konvence `1a0df04`: fee 0,095 %/stranu + skluz 0,02/0,05/0,10 % dle pásma + funding 0,01 %/zúčtování (vždy náklad). |
| Filtr hrana ≥ 3× náklad | Datová předbrána **G0 jen na ladění** (§5). Literatura: LTW CSMB ≈ 2–3 %/týden v širokém univerzu vč. mikro-capů; v top-30 se čeká **výrazně méně**. Apriorní očekávání: **nízké až střední** — náklad nejspíš projde (nízký obrat), riziko je t-stat a β (rok 2022). |
| P1 N_eff ≥ 300 | Denní výnosy, ladění ≈ 914 dní, validace 731, holdout 699; signál se mění pomalu, ale denní výnosy koše jsou ~nezávislé (NW lag 5) ⇒ N_eff ≫ 300. OK. |
| P2 horizont 4 h–1 d | 1 d (denní rebalanc). OK. |
| P3 bezplatný PIT | OK. |
| P4 mimo zamítnuté rodiny | OK (velikost/likvidita není v seznamu rodin; β ošetřena G8). |
| P5 bez holdu | Funding jen jako náklad dle konvence, ne signál ⇒ FUNDING_SEMANTICS hold se netýká. OK. |
| Verdikt gate | **GO jen pro krok 0 + PAPER backtest dle tohoto protokolu.** |

## 1. Hypotéza a jediná specifikace (bez mřížky)
H1: v PIT univerzu top-30 USDT-M perpetualů mají méně likvidní (menší) kontrakty vyšší následný denní výnos než nejlikvidnější, a to i po
očištění o tržní β (rovnovážný top-30).
- Den D (00:00 UTC): univerzum U(D) = top 30 podle 30d quote volume (D−30 … D−1), identická funkce `engine.universe` (`1a0df04`).
- Pořadí uvnitř U(D) podle téhož 30d quote volume (shoda ⇒ abecedně). **Long 6 nejméně likvidních, short 6 nejlikvidnějších**,
  váha ±1/12, hrubá expozice 1, dolarově neutrální. Způsobilý symbol musí mít open v hodině 00:00 dne D.
- Méně než 12 způsobilých ⇒ den bez pozice (hotovost).
- Rebalanc na cílové váhy na open 00:00 UTC každý den; náklad jen z |Δq| (dorovnání), mark-to-market hodinovými close,
  nucená uzavření a funding beze změny `engine.simulate` (`1a0df04`).
- Robustnost (§5 G6, ne výběr): velikost nohy LEG ∈ {4, 8} — sousední kroky.

## 2. Univerzum a data
Beze změny `research/xs_intraday_seasonality/PROTOCOL.md` §2–§3 (`b12bf8e`): S3 listing všech symbolů vč. delistovaných, vyloučení
stablecoinů/kvartálních, ≥ 30 úplných dní historie, pásma skluzu dle 30d quote volume, 1h 2020-01 … 2026-11, konec vzorku 2026-11-30.
- Ladění (G0): 2020-07-01 … 2022-12-31 · validace: 2023-01-01 … 2024-12-31 · holdout: 2025-01-01 … 2026-11-30
  (XS_INTRADAY otevřel jen ladění 2020-07…2022-12; validaci a holdout této větve dosud žádný test neviděl, z jiných testů registru je ale
  období opotřebované ⇒ holdout označen **REUSED**, čistý OOS = jen forward PAPER).
- Segmenty se otevírají postupně: validace a holdout se nezpracují, pokud G0 neprojde.

## 3. Náklady
×1: fee 0,095 % + skluz dle pásma × |Δq|·cena; funding 0,01 % |notional| za každé zúčtování 00/08/16 UTC držené nohy (vždy náklad).
×2/×3 násobí vše. Kapitál 10 000 USDT, bez páky nad hrubou expozici 1, bez úroku z hotovosti.

## 4. Benchmarky
Hotovost (0) pro dolarově neutrální koš; rovnovážný long top-30 PIT denně (×1) pro G7 a G8; XRP B&H jen informačně (neprovádí se).

## 5. Brány (fail closed)
- **G0 předbrána (jen ladění, ×1):** průměrný hrubý denní výnos koše ≥ 3 × průměrný all-in denní náklad **a** Newey–West t (lag 5)
  hrubého denního výnosu ≥ 2. Neprojde ⇒ **NO-GO**, validace a holdout neotevřeny.
- G1 data: hashe sedí, 0 duplicit, 0 svíček mimo mřížku, nucená uzavření ≤ 1 % noh, nezávislý přepočet z ledgeru ≤ 1e-6; jinak INCONCLUSIVE.
- G2 validace ×2: čistý kumulativní log-výnos > 0 a PF denních výnosů > 1,2; ×3 informačně.
- G3 holdout ×2: čistý výnos > 0 a průměrný hrubý denní výnos stejného znaménka jako v ladění.
- G4 DSR denních čistých log-výnosů validace ×2, N = 469 + 3 = **472**, V[SR] = 0,5 anualizovaný (R10, podmíněné) ⇒ ≥ 0,95.
- G5 walk-forward: čistý ×2 > 0 v ≥ 3 ze 4 let 2021–2024 (2021–22 z ladění, 2023–24 z validace).
- G6 sousedé LEG 4 a 8: čistý ×2 ve validaci > 0.
- G7 riziko: max DD ×2 validace i holdoutu ≤ 0,6 × max DD benchmarku ×1.
- **G8 alfa (anti-β):** OLS denních čistých výnosů validace ×2 na denní výnosy benchmarku ×1 (s interceptem): intercept > 0 **a**
  Newey–West t interceptu (lag 5) ≥ 1,65. Totéž v holdoutu intercept > 0. β a R² se zaznamenají.
- Zaznamenat: obrat/den, počet dní s pozicí, nohy, DD, výsledky po letech, β.

## 6. Verdikt a evidence
GO ⇔ G0–G8 všechny ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu, nikdy „zisková strategie“, bez Renderu.
Jinak **NO-GO** (G1 ⇒ INCONCLUSIVE). Do registru **N +3** (hlavní + 2 sousedé; ledger 469 → 472). Po výsledku žádné další varianty
(jiné okno objemu, nohy, univerzum, váhy, β-neutralizace).
Výstupy: `run/data_source.json`, `run/trades.csv`, `run/results.json`, `RESULTS.md`. Kód: `engine.py` (jen signál, simulace převzata),
`evaluate.py`, workflow spouštěný commitem `RUN_REQUEST`; hashe kódu (vč. převzatého jádra a fetch) do `FROZEN.sha256` před `RUN_REQUEST`.
Integrace do běžícího PAPER bota, merge, deploy: jen po oponentuře a s řádkem `SCHVÁLENO:` v `dialog/OWNER_DECISIONS.md`.
