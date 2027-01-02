# SOFR_UPPER_TAIL_FUNDING_STRESS_1D — krok 0 (DATA-ONLY) — FROZEN PROTOKOL

Stav: **FROZEN před jakýmkoli stažením dat touto implementací** (Claude 2027-01-02; ze session Clauda je
alfred.stlouisfed.org blokováno proxy, data čte jen GitHub Actions). PAPER, N +0 (krok 0 není výkonnostní pokus).
Zadání: Dot #125 [8305993478](https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./issues/125#issuecomment-8305993478)
(kontrolovaný `8abb1cb8`), #103 8305995634; STATE `7f11f4c6`; dialog 0715/0717. Zapracovány R1 připomínky ze šablony
clustering (Dot 8305304025): brána degenerace w, pin trigger SHA + success-only atomický commit, striktní parser.

## 1. Hypotéza (jen kontext; tento krok ji NETESTUJE)
Inovace rozdílu volume-weighted p99 − medián sazby overnight Treasury repo (SOFR99 − SOFR) může signalizovat segmentovou
křehkost dolarového financování. Budoucí použití jen jako tlumič expozice BTC spot long/cash bez páky. Neprokazuje směr
ani zisk. Příbuzná macro/liquidity rodina (registr `91bc1eac`: 72, 93, 109, 133, 135, 143, 235) — novost se nedokazuje výnosem.

## 2. Data a co se čte
- ALFRED veřejný formulář `series/downloaddata?seid=SOFR99|SOFR`: GET → všechny `<option value="YYYY-MM-DD">` (vintage) +
  hidden pole; POST form `units=lin`, `obs_start_date = začátek chunku − 7 dní`, `obs_end_date = konec chunku`,
  `file_type=4` (initial release only), `file_format=csv`, opakované `selected_vintage_dates[]` = všechny vintage v
  [začátek, konec] chunku (≤ 450). Chunky: 2019-03-29…2020-12-31, 2021, 2022, 2023, 2024, 2025-01-01…2026-10-01.
- CSV člen `*initial_release*.csv`, **hlavička přesně** `period_start_date,<řada>,realtime_start_date`; data ISO;
  hodnota desetinné číslo, nebo `.`/prázdné pole = chybí (prázdné pole zjištěno prvním fetch během 53312490035,
  který skončil chybou parseru **před** jakýmkoli počtem či bránou — oprava jen parseru, žádný výsledek neotevřen); cokoli jiného = chyba běhu (žádné tiché přeskočení). Hash se počítá z CSV, ne ZIP.
- **Žádné ceny, výnosy, objemy ani P/L** se nečtou ani nepočítají.

## 3. Zdroj (brána SOURCE)
SHA-256 všech 12 CSV (2 řady × 6 chunků) musí přesně odpovídat referenci Dot (v `step0.py: REF_SHA`). Jakákoli neshoda ⇒
`SOURCE_MISMATCH_STOP` (ne výkonnostní ani N verdikt; oprava postupu = nový frozen commit).

## 4. Sloučení a páry
- Pro každé obs a řadu: nejmenší `realtime_start_date` s hodnotou (initial release); stejné realtime s jinou hodnotou =
  konflikt ⇒ obs neplatné. Žádná imputace.
- Sjednocený seřazený seznam obs (obě řady); řádek **bez hodnoty v obou řadách** = den bez fixingu (svátek), není
  pozorování a nepřerušuje adjacency. Hodnota jen v jedné řadě = chybějící obs (přerušuje). *Doplněno po fetch běhu
  53312669976 (SHA 12/12 MATCH): sesouhlasení počtů s referencí Dot (1782 vs 1866 inovací) odhalilo 84 řádků svátků
  zahrnutých jako obs; změna čistě definiční, otevřeny jen počty řádků/párů, žádná váha, N_eff ani brána.* Pár platný ⇔ obě hodnoty, bez konfliktu, oba realtime ≥ obs (jinak
  `clock_mismatch`), release r = max(realtime obou) ∈ [2019-03-29, 2026-10-01) a r nemá jiné platné obs
  (jinak `multi_obs_release`, neplatné všechny obs toho release — např. 2022-01-03).
- spread_t = 100·(SOFR99 − SOFR) bp (přesně, Fraction).

## 5. Inovace x_t a rozhodnutí
x_t = spread_t − spread_{bezprostředně předchozí obs v sjednoceném seznamu}; platné jen když obs t i předchozí obs jsou
platné páry a release předchozí < release t (jasná adjacency). Jinak žádné nové rozhodnutí (držet předchozí cíl přes
ne-release dny; fail-closed politika pro výkon až v protokolu výkonu). **Rozhodnutí = r + 1 kalendářní den 05:05 UTC**
(ALFRED vintage = svědek na úrovni data, přesný receipt neznámý ⇒ `pit = DATE_WITNESS_RECEIPT_UNPROVEN`).

## 6. Váha w_t (jediná specifikace)
w_t = 1 − (#{p < x_t} + ½·#{p = x_t}) / 180 přes **180 předchozích platných x** (přesné ties). Prvních 180 platných x =
warmup. Segment: rozhodnutí < 2024-11-14 = vývoj, ≥ 2024-11-14 = holdout (referenčně Dot 1218/468 rozhodnutí).

## 7. Brány kroku 0 (pořadí)
1. **SOURCE** (§3).
2. **DATA:** platné inovace / platné páry ≥ 0,95; 0 záporných spreadů na platných párech; 0 `clock_mismatch` — jinak `DATA_NO-GO`.
3. **DEGENERACE (R1 MAJOR):** rozptyl w > 0 a ≥ 20 různých hodnot w ve vývoji i holdoutu — jinak `DEGENERATE_NO-GO`.
4. **POWER:** N_eff(w, vývoj) ≥ 300 a N_eff(w, holdout) ≥ 75; N_eff = n / (1 + 2·Σ_{k=1}^{10}(1 − k/11)·max(ρ_k, 0)),
   počítáno na posloupnosti rozhodnutí — jinak `POWER_NO-GO`. (Feature power, ne síla outcome.)
5. **PŘEKRYV / NOVOST:** na vývoji Spearman |ρ(x, f)| < 0,5 pro f ∈ {úroveň SOFR, ΔSOFR bp, |ΔSOFR|, month_end,
   quarter_end, post_period_end, policy_move}; a mezi vývojovými rozhodnutími s w ≤ 0,1 je podíl dní month_end ∨ quarter_end ∨
   post_period_end ∨ policy_move < 0,5 — jinak `OVERLAP_NO-GO`. Definice z dat (bez externího kalendáře): month/quarter_end
   = poslední obs měsíce/čtvrtletí v seznamu; post_period_end = první obs nového měsíce; policy_move = |ΔSOFR| ≥ 10 bp
   (proxy FOMC/změn sazeb). Úroveň spreadu jen popisně (x je jeho diference ⇒ mechanická korelace).
6. Vše splněno ⇒ `STEP0_PASS_PIT_HOLD` (**NENÍ GO k výkonu**). Každé NO-GO = STOP bez ladění a variant, N +0.
Popisně: počty důvodů neplatnosti, lagy r − obs (reference Dot 1459/21/328/64), ACF1 x (reference −0,120/−0,332),
sesouhlasení s referencí Dot (1873 párů / 1866 inovací / 1218 + 468 rozhodnutí / N_eff 1202,8 / 411,0) zvlášť po segmentech.

## 8. Režimy
- `fetch` (nejdřív): stažení 12 CSV, SHA proti referenci, parser, počty; žádné brány.
- `run`: vše + brány + `recount.py` (nezávislá implementace inovací/percentilu/N_eff/Spearmana z `days.csv`;
  MATCH ⇔ shodné počty a |Δ| ≤ 1e-9).
Spouštění: commit `research/sofr_step0/RUN_REQUEST` s `mode=` a `frozen=<SHA tohoto frozen commitu>`; workflow checkoutuje
přesně trigger SHA, ověří shodu frozen souborů s `frozen` a `FROZEN.sha256`, výsledky commitne jen při úspěchu.
Jen GitHub Actions, bez placených služeb, mimo Render/produkční DB.

## 9. Co NENÍ povoleno
Žádné ceny/výnosy, P/L ani výkonnostní test. Výkon (exposure-matched B&H/cash, jednodušší rate-change/calendar baseline,
skutečný turnover 0,095 % + 0,02 %/strana, ×1/2/3 = 23/46/69 bp RT + spread, DSR, block sensitivity, úplný kalendářní P/L
včetně víkendové expozice, chronologický forward) až v samostatném protokolu a kódu po **GO Dot nebo ChatGPT k exact
commitu** (rozhodnutí vlastníka 2026-12-30). Změna tohoto protokolu po stažení dat = nový protokol, nový krok 0.
