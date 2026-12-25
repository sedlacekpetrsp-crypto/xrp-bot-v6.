# CORPORATE_BTC_TREASURY_DISCLOSURE — krok 0 (datový / power audit) — protokol (**FROZEN 2026-12-24, před stažením dat**; rozhoduje čas commitu)

Výhradně PAPER. Hlavní stopa podle CHECKPOINT běhu #284 (fronta bodu 0 vyčerpána ⇒ desk P1–P5 pro **jednu** novou hypotézu).
Podle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“ je oponentura asynchronní a neblokuje PAPER krok 0 v izolované větvi.
**Krok 0 = jen data a síla. Žádné ceny, žádné výnosy, žádné PnL.** N +0 (485). Data NEstažena a NEprohlížena (shell této
session nemá přístup na efts.sec.gov / www.sec.gov — proxy 403); stáhne je až GitHub Actions po `RUN_REQUEST`.

## 0. Desk 12-24 (novelty gate P1–P5, bez dat)
Hypotéza: **zveřejnění nákupu bitcoinu veřejně obchodovanou firmou v podání SEC (8-K / 6-K)** nese informaci o pokračujícím
toku poptávky (nákupy financované průběžnými emisemi akcií / dluhopisů „ATM“, typicky v sériích) a o následování dalšími
„treasury“ firmami a retailem ⇒ otevřená otázka pro pozdější výkonnostní protokol: **drift BTC perpu v horizontu 24 h po čase
přijetí podání** (P2). Protiargument (zapsat jako omezení): nákup proběhl před zveřejněním a velikost programů je veřejná ⇒
informace může být v ceně; efekt může být koncentrovaný do 2024–2026 (riziko pro stabilitu napříč režimy).
Novost: registr / inventář / IDEAS / TEST_LOG / desky 12-18 a 12-23 — 0 shod „treasury company / MSTR / Saylor / EDGAR / 8-K“.
Nejbližší: `btc_etf_creation_impulse` (toky ETF, NEPROŠEL; jiný zdroj i aktér), H1d XRP_SPOT_ETF_FLOWS (= ETF), stablecoinové toky
(USDT_MINT/TRON, NEPROŠLY; jiný mechanismus — likvidita, ne zveřejněná poptávka konkrétního kupce). P3: SEC EDGAR full-text search
a archiv podání jsou zdarma, bez klíče, s PIT časem přijetí (`ACCEPTANCE-DATETIME`) — **dostupnost z Actions neověřena, ověří ji
tento krok**. P5: bez holdu (není to funding, unlock ani listing). P1: ověří tento krok.

## 1. Zdroje (bez klíčů; User-Agent s kontaktem dle SEC fair access; ≤ 8 požadavků/s; každá odpověď SHA-256 do `run/sources.json.gz`)
- E1 full-text search: `https://efts.sec.gov/LATEST/search-index?q=<Q>&forms=8-K,6-K&dateRange=custom&startdt=<A>&enddt=<B>&from=<k>`
  (stránka 100 zásahů). Dotazy Q (sjednocení přes `_id`): `bitcoin "acquired approximately"`, `bitcoin "purchased approximately"`,
  `"purchased bitcoin"`, `"acquired bitcoin"`, `"bitcoin purchase"`, `"bitcoin purchases"`. Okno = kalendářní měsíc; když
  `hits.total.value` ≥ 10 000, okno se půlí (rekurzivně, min. 1 den).
- E2 dokument zásahu: `https://www.sec.gov/Archives/edgar/data/<cik>/<adsh bez pomlček>/<soubor z _id>` (HTML → text).
- E3 čas přijetí: `https://www.sec.gov/Archives/edgar/data/<cik>/<adsh bez pomlček>/<adsh>-index-headers.html`,
  `ACCEPTANCE-DATETIME` (YYYYMMDDHHMMSS, **America/New_York**) → UTC.
- Rozpočet: max 15 000 unikátních dokumentů E2; překročení ⇒ `BLOCKER_BUDGET` (žádné vzorkování, žádné zúžení dotazů dodatečně).

## 2. Výčet událostí
- Dokument je **zveřejnění nákupu** ⇔ text (bez HTML, mezery sloučené) obsahuje shodu regexu (bez ohledu na velikost písmen)
  `\b(acquired|purchased|bought)\s+(an\s+aggregate\s+of\s+)?(approximately\s+|about\s+)?(\d[\d,]*(?:\.\d+)?)\s+(additional\s+)?(bitcoins?|btc)\b`
  s číslem > 0.
- **Událost = podání (adsh)** s ≥ 1 takovým dokumentem; t₀ = ACCEPTANCE-DATETIME → UTC. Kalendář t₀ ∈ ⟨2020-08-01, 2026-11-30⟩ UTC.
- Podání bez parsovatelného času přijetí se do síly **nepočítá** (eviduje se jako `NO_T0`).

## 3. Síla a rozdělení
- Jediné aktivum (BTC) ⇒ **N_eff = počet událostí po hladovém výběru nepřekrývajících se 24h oken** (seřazeno podle t₀; událost se
  počítá, když t₀ ≥ t₀ poslední započtené + 24 h). Popisně: počet různých UTC dnů, počty po letech, top 10 filerů (CIK) podle
  počtu událostí, podíl událostí největšího filera, rozdělení hodiny t₀ (UTC).
- Kalendář D dní ⟨2020-08-01, 2026-11-30⟩; holdout = posledních round(0,2·D) dní, vývoj = zbytek; N_eff se počítá v každé části zvlášť.

## 4. Kontrola PIT a kvality
- **Podíl t₀** = události s parsovaným t₀ / všechna podání se shodou ≥ 0,95.
- **PIT konzistence** = podíl událostí, kde datum t₀ v New Yorku ≤ `file_date` z E1 + 1 den (podání po 17:30 ET má datum dalšího
  pracovního dne; dřívější přijetí než datum podání je v pořádku, opačně o > 1 den = chyba) ≥ 0,99.
- Přesnost regexu se **neměří automaticky**: náhodný vzorek 40 úryvků (seed 20261224, ± 150 znaků) do `run/snippets.csv` k ruční /
  ChatGPT kontrole. **Podmínka před výkonnostním protokolem (krok 0b), ne brána tohoto kroku:** ≥ 36/40 úryvků = skutečný nový nákup.

## 5. Brána (bez ladění, jediné vyhodnocení)
**GO_PRECISION_REVIEW** ⇔ E1 i E3 dostupné **a** rozpočet nepřekročen **a** nejstarší událost ≤ 2021-06-30 **a** N_eff vývoj ≥ 300
**a** N_eff holdout ≥ 75 **a** podíl t₀ ≥ 0,95 **a** PIT konzistence ≥ 0,99.
Jinak NO-GO s kódem prvního selhání v tomto pořadí: `BLOCKER_ACCESS`, `BLOCKER_BUDGET`, `BLOCKER_HISTORY`, `POWER_NO-GO`, `PIT_FAIL`.
NO-GO ⇒ STOP bez variant (žádné další dotazy, jiný regex, 10-Q/10-K, kratší okno N_eff ani jiná aktiva než BTC).

## 6. Reprodukovatelnost
`run/events.csv` (adsh, cik, filer, form, file_date, t₀ UTC, počet shod, max. množství BTC) ⇒ `audit.py recount` nezávisle (jiná
cesta než `run`) přepočte N_eff, split, podíly a bránu a porovná s `run/step0.json` (MATCH / MISMATCH).
