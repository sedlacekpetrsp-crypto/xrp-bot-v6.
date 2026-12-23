# NEW3 A CADENCE_5M_1D — protokol PAPER backtestu (**FROZEN 2026-12-21 ~20:40Z, před stažením cen a fundingu**)

Výhradně PAPER. Hypotéza A ChatGPT GPT-NEW3-20261221-R1 (#125 komentář 7910873447), triáž `6375ba4`, krok 0
`557bc5f` = **GO_FREEZE_PROTOCOL** (N_eff 1 173/144, |ρ| ≤ 0,012; run 50830251308, draft PR #143). Připomínky Dot DOT-NEW3
(#125 7917102572, dialog 0600) zapracovány níže (§1 filtr S5, §2 hranice, §5 N_eff, §8 omezení). Podle rozhodnutí vlastníka
2026-12-13 „POHYB VPŘED“ je oponentura asynchronní a neblokuje PAPER backtest v izolované větvi; je povinná až před sloučením,
nasazením nebo zapojením do běžícího PAPER bota.
**Ceny perpů, funding ani výnosy NEbyly staženy ani prohlíženy** (shell nemá přístup na binance.vision); krok 0 viděl jen spot
1m tok poslední hodiny (bez cen po vstupu). Data stáhne až Actions po commitu `RUN_REQUEST`.
Větev `research/new3-cadence-bt-20261221` z `research/new3-cadence-step0-20261221` @ `b0ac67f`. Skóre `research/new3/core.py`
(`6375ba4`) a datová vrstva/PIT univerzum `research/new3_cadence_step0/audit.py` (`d95d116`) **beze změny** (importují se).

## 0. Novelty a P1–P5
Beze změny triáže `reports/new3-triage-20261221.md` a kroku 0: přímá shoda v registru 0; nejbližší XS_TAKER_FLOW (`c022bb2`,
úroveň 5d toku, NO-GO) — ρ̄ s TF5 0,002; aggressor_sell_burst (tick reverze), K9. P1 N_eff 1 173/144 (pozor: filtr §1 počet dní
sníží — brána síly v G1), P2 1 d, P3 Binance Vision (ZIP ≠ důkaz živé dostupnosti), P4 large_trade_followthrough z klines
nezměřitelné (omezení), P5 funding = skutečný náklad/příjem, ne signál ⇒ FUNDING_SEMANTICS hold se netýká.
**Apriorní očekávání: nízké** (5 XS kandidátů z OHLCV/taker toku NO-GO na G0/validaci; náklad 23 bp/den je vysoký).

## 1. Hypotéza a jediná specifikace (bez mřížky)
H1: v PIT top-20 (spot USDT s perpem) mají členové s nejvyšším skóre 5minutového rytmu agresivních objednávek v poslední hodině
před 00:00 UTC vyšší výnos perpu následujících 24 h než členové s nejnižším skóre. Znaménko pevné (long vysoké, short nízké).
- Formační den D = 2020-01-01 … **2026-11-29** (výstup D+1 00:05 musí ležet v posledním měsíčním zipu 2026-11).
- Univerzum U(D) = `audit.universe` (top-20 podle Σ spot quote volume D−30 … D−1, 30 přítomných dní, perp dostupný v D, vč. zaniklých).
- Člen: x = 60 uzavřených spot 1m minut 23:00–23:59 dne D−1 (`audit.window_x`, platnost beze změny kroku 0).
  cad = `core.cadence(x)`; S_k = `core._score(x, k)` pro k = 4, 5, 6; nf = (2·Σtb − Σq)/Σq.
- **Filtr Dot (i), ex ante:** long-kandidát ⇔ cad > 0 **a** S5 > 0; short-kandidát ⇔ cad < 0 **a** S5 < 0; jinak člen neutrální.
  (Bez filtru by 4min prodejce dal long +0,125 — `tests/test_new3_dot_cases.py`.)
- **Kotace (XS hraniční pravidlo `research/xs_common/boundary.py` @ `a430ed1`, logika převzata do `bt.py` — modul na této větvi není; Dot (ii)):** rozhodnutí v 00:05 UTC dne D. Kandidát je způsobilý,
  jen když perp má 5m svíčku s open time přesně D 00:05 (`tradable_at_open`); jinak se eviduje (`no_quote`) a do řazení nevstupuje.
  Perp = první z (BASE, 1000BASE, 1000000BASE, 1MBASE)USDT s kotací. Data ≥ 00:00 dne D se k rozhodnutí nepoužívají (kromě
  existence kotace v okamžiku vstupu).
- **Pravidlo neplatného člena (primární „strict“, = krok 0 a specifikace ChatGPT):** den se obchoduje jen při |U(D)| = 20 a všech
  20 spot-platných. Long = 5 nejvyšších cad mezi způsobilými long-kandidáty, short = 5 nejnižších mezi způsobilými short-kandidáty
  (remíza symbolem jen pro determinismus). < 5 na kterékoli straně ⇒ bez obchodu (`few`). Remíza na hranici (|c₅ − c₆| ≤ 1e−12
  v seřazeném seznamu strany s > 5 kandidáty) ⇒ bez obchodu (`tie`).
- **Soused „relaxed“ (G6, ne výběr):** totéž, ale den se obchoduje při |U(D)| = 20 a ≥ 15 spot-platných; neplatní jsou neutrální.
  Důvod: krok 0 ukázal, že strict vyřazuje režimy nízké spot likvidity (výběr dní není náhodný).
- Vstup: open 5m svíčky D 00:05; výstup: open 5m svíčky D+1 00:05. Výpadek výstupu ⇒ první dosažitelná kotace (open) ≥ D+1 00:05
  v datech (`forced`); žádná ⇒ ocenění posledním známým close (`unresolved`, jen ocenění, ne plnění). Bez překryvu, bez nettingu
  mezi dny (každý den plný round-trip; Jaccard noh krok 0 ≈ 0,155 ⇒ netting by ušetřil jen ~15 %; konzervativní).
- Váhy ±0,1 na nohu (5 + 5, hrubá expozice 1, dolarově neutrální), kapitál 10 000 USDT, bez páky nad 1, bez úroku z hotovosti.

## 2. Data (jen veřejné Binance Vision, bez klíčů; každý zip ověřen `.CHECKSUM`, SHA-256 do `run/sources.json.gz`)
- Spot 1d + 1m, UM 1d listing/span: přesně jako krok 0 (`audit.py`).
- UM `data/futures/um/monthly/klines/<P>/5m/` pro měsíce D a D+1 všech dní, kdy je spot symbol v U(D) (pro všechny jeho perpy).
- UM `data/futures/um/monthly/fundingRate/<P>/` tytéž měsíce. Funding nohy = Σ sazeb s časem v (vstup, výstup]; long platí,
  short přijímá (znaménko sazby). Chybí-li měsíční soubor pokrývající držení ⇒ **fallback** 0,01 % × 3 jako náklad bez ohledu na
  stranu (evidováno). Notional pro funding = vstupní (zjednodušení).
- Časové razítko > 10^14 ⇒ µs → ms (`audit.ts_ms`, test `test_ts_microseconds_and_day`).
- Segmenty: **ladění** 2020-01-01 … 2022-12-31 · **validace** 2023-01-01 … 2025-07-13 · **holdout** 2025-07-14 … 2026-11-29
  (= holdout kroku 0). Období spotřebovaná jinými XS testy ⇒ holdout **REUSED**; čistý OOS = jen forward PAPER.
  Validace a holdout se **nevyhodnotí**, pokud neprojde G0 (výsledky se ani nezapíší).

## 3. Náklady
×1: 9,5 bp fee + 2 bp skluz = 11,5 bp/stranu ⇒ 23 bp na den (round-trip, hrubá expozice 1). ×2/×3 násobí fee+skluz; funding je
skutečný (nenásobí se; fallback viz §2). **23 bp je předpoklad, ne měřená cena** (bid/ask/hloubka v bezplatných datech nejsou — Dot (iv)).

## 4. Benchmarky
(a) hotovost (0) pro dolarově neutrální koš; (b) **EW long** všech členů U(D) s kotací v 00:05, 00:05 → 00:05, **hrubě** (bez
nákladů a fundingu — přísnější pro G7); (c) XRP perp 00:05 → 00:05 jen informačně.

## 5. Statistiky
Denní řada = obchodované dny (neobchodované = hotovost 0, do DSR/t/PF nevstupují; DD z ekvity obchodovaných dní).
N_eff = počet obchodovaných tržních dní (Dot (iii); autokorelace pořadí v kroku 0 ≈ 0). NW lag 5. DSR (Bailey–López de Prado,
V[SR] 0,5 anualizovaný, 365 d) z denních ln(1 + čistý ×2), **N = 478 + 4 = 482** (primární, soused relaxed, 2 popisné kontroly S4/S6).
Popisně (nehodnotí se, nevybírá se): (a) mezi top-5/bottom-5 podle cad bez filtru podíl noh s S5 = 0 a s opačným znaménkem S5;
(b) koše řazené jen podle S4 a jen podle S6 (strict dny, bez filtru znaménka) — hrubý průměr; (c) průměr nf long − short;
(d) obrat, funding, podíl forced/unresolved/fallback, β k benchmarku, roky.

## 6. Brány (fail closed, jediné vyhodnocení, bez ladění)
- **G0 předbrána (jen ladění, ×1):** průměrný hrubý denní výnos ≥ 3 × c̄, kde c̄ = 0,0023 + max(0, −průměrný funding/den),
  **a** NW t hrubého denního výnosu ≥ 2. Neprojde ⇒ **NO-GO**, validace a holdout neotevřeny.
- **G1 data/síla:** CHECKSUM vše (jinak výjimka), forced + unresolved ≤ 1 % noh, fallback fundingu ≤ 10 % noh, nezávislý přepočet
  denní řady z `trades.csv` ≤ 1e−9; obchodované dny ladění ≥ 150, validace ≥ 300, holdout ≥ 75. Jinak **INCONCLUSIVE**.
- G2 validace ×2: Σ ln(1 + čistý) > 0 a PF denních čistých > 1,2 (×3 informačně).
- G3 holdout ×2: Σ ln(1 + čistý) > 0 a průměrný hrubý stejného znaménka jako v ladění.
- G4 DSR validace ×2 (N 482) ≥ 0,95.
- G5 walk-forward: čistý ×2 > 0 v ≥ 3 ze 4 let 2021–2024.
- G6 soused relaxed: čistý ×2 ve validaci > 0.
- G7 riziko: max DD ×2 validace i holdoutu ≤ 0,6 × max DD benchmarku (b) v témž segmentu.
- G8 alfa: OLS denních čistých ×2 validace na benchmark (b) (obchodované dny, s interceptem): α > 0 a NW t(y − β̂x) ≥ 1,65;
  v holdoutu α > 0.

## 7. Verdikt a evidence
GO ⇔ G0–G8 ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu (ne „zisková strategie“, bez Renderu, bez merge). Jinak **NO-GO**
(G1 ⇒ INCONCLUSIVE). Registr **N +4** (478 → 482). Po výsledku žádné varianty (jiné k, okno, horizont, nohy, filtr, univerzum,
β-neutralizace, spot místo perpu, netting). C BASKET zůstává ve frontě za A (krok 0 jen při ukončení A).
Výstupy: `run/results.json`, `run/trades.csv.gz`, `run/daily.csv`, `run/sources.json.gz`, `RESULTS.md`. Kód `bt.py`, testy
`tests/test_new3_cadence_bt.py`, workflow `.github/workflows/new3-cadence-bt.yml` spouštěný commitem `RUN_REQUEST`; hashe
protokolu a kódu (vč. importovaného `core.py` a `audit.py`) v `FROZEN.sha256` před `RUN_REQUEST`.

## 8. Omezení (vědomě, ex ante)
ZIP ≠ živá dostupnost (živě REST v 00:00); bid/ask a hloubka neměřeny (23 bp předpoklad); funding na vstupní notional; mezery perpu
uvnitř měsíce u universe ignorovány (kotace v 00:05 je ale vyžadována); large_trade_followthrough nezměřitelné; strict výběr dní
není náhodný (proto soused relaxed); 5 předchozích XS testů viděla stejná období (REUSED holdout).
