# USDT_MINT_FLOW_1D — krok 0: power + překryv audit (bez budoucích výnosů) — FROZEN

Stav: **FROZEN 2026-12-22 ~11:30 UTC před stažením jakýchkoli dat.** Výhradně PAPER výzkum, autopilot běh #276 (Claude),
desk P1–P5 (3. ze 3 nových hypotéz dne 2026-12-22). N (DSR) +0, průběžně 482.
Krok 0 **nepočítá žádný budoucí výnos** (žádný P&L, žádná cena po okamžiku rozhodnutí). Čte se jen denní oběžná zásoba USDT
a pro bránu překryvu minulé denní výnosy BTCUSDT (D−1 a D−7…D−1), tj. informace dostupná před rozhodnutím.

## 1. Hypotéza (jen kontext, výkon se netestuje)

Nová emise USDT (růst oběžné zásoby) = primární příliv fiat do krypto ekosystému: autorizovaní klienti Tetheru
(OTC desky, burzy) vkládají USD a dostanou nové USDT, které se v dalších hodinách až dnech nasazují do nákupů BTC/altů.
Kandidátní mechanismus pro pozdější PAPER test: den po neobvykle silné emisi má BTC vyšší výnos (nákupní tlak z nově
vydaných USDT). Literatura: Griffin & Shams (2020, J. Finance, „Is Bitcoin Really Untethered?“) — dopad toků Tetheru
na cenu 2017–18; pozdější práce (Wei 2018; Lyons & Viswanath-Natraj 2023) nacházejí slabší/žádnou předpověď ⇒ výsledek
nepředjímáme. Riziko obráceného směru: emise **reaguje** na předchozí růst ceny (poptávka po USDT po rally) — proto
brána překryvu v §6.

Mechanismus leží **mimo cenu/objem D−1 obchodovaného aktiva** (poučení desku #275): jiný zdroj informace (primární trh
stablecoinu), ne OHLCV.

## 2. Audit P1–P5 (řádek power z `reports/queue-triage-20261214.md`)

| | Kritérium | Hodnocení před daty |
|---|---|---|
| P1 | N_eff ≥ 300, ≥ 75 v holdoutu | **? — rozhodne tento krok** |
| P2 | horizont 4 h–1 d | ✔ denní rozhodnutí D 00:00 UTC, držení 24 h |
| P3 | bezplatný PIT zdroj | ~ emise USDT je on-chain (Ethereum/Tron, PIT, zdarma přes veřejné RPC), sběr drahý ⇒ nejdřív levný odhad z DefiLlama stablecoins (ne-PIT) jako v AAVE krok 0 (i) |
| P4 | mimo zamítnuté rodiny | ✔ 0 shod „tether|mint|issuance|stablecoin supply“ v registru, inventáři 110, TEST_LOG, IDEAS a dialogu (jediná zmínka 0274 = sektorová kapitalizace, ne emise); není funding (FUNDING_SEMANTICS hold), není OI (A3), není OHLCV |
| P5 | žádné blokující rozhodnutí | ✔ |

## 3. Data (pevně předem)

- Zásoba: `GET https://stablecoins.llama.fi/stablecoincharts/all?stablecoin=1` (USDT, součet všech řetězců).
  Pole `date` (unix s, začátek UTC dne) a `totalCirculating.peggedUSD` (počet USDT, ne USD ocenění — nezávisí na
  odchylce od pegu). HTTP chyba po 3 pokusech / chybějící pole ⇒ DATA_BLOCKED. Ukládá se surová odpověď (gzip) + SHA-256.
- S(x) = hodnota záznamu s datem x. ΔS(x) = S(x) − S(x−1), g(x) = ΔS(x) / S(x−1). Chybějící záznam ⇒ UNKNOWN.
- Pro rozhodnutí v D 00:00 UTC se použije **g(D−1)** (záznamy datované D−1 a D−2). Výhrada: DefiLlama není PIT (čas
  snímku v rámci dne a zpětné opravy nejsou doložené) ⇒ výsledek je **orientační odhad síly a překryvu**, ne vstup pro
  výkon; výkon by vyžadoval PIT vrstvu z on-chain událostí emise (krok 0b).
- BTC: Binance Vision spot `BTCUSDT-1d-YYYY-MM.zip` (měsíční, 2018-12 … 2026-11), každý soubor ověřen proti `.CHECKSUM`
  (SHA-256); nesoulad / chybějící soubor ⇒ DATA_BLOCKED. Časové razítko v µs (od 2025) se převede na ms.
  r1(D) = ln(C(D−1)/C(D−2)), r7(D) = ln(C(D−1)/C(D−8)) — jen minulost vůči D 00:00.

## 4. Signál a pozorování

- TRUE(D): g(D−1) > 0 **a** g(D−1) ≥ 80. percentil g z předchozích 365 platných dní (g(D−366)…g(D−2) s platnou hodnotou;
  vyžaduje ≥ 300 platných, jinak UNKNOWN). Percentil = lineární interpolace (numpy default `linear`).
- Pozorování = každý TRUE den (plánované držení 24 h D 00:00 → D+1 00:00, nepřekrývající se okna). N_eff = počet TRUE dní.
  Popisně: počet epizod (přechod FALSE→TRUE; UNKNOWN neresetuje), průměrná délka TRUE úseku.
- Období: D ∈ [2020-01-01, 2026-11-30]. Vývoj: D ≤ 2024-12-31; holdout: 2025-01-01 … 2026-11-30.

## 5. Kvalita dat

- Pokrytí = podíl dní D v období s platným TRUE/FALSE stavem. Pokrytí < 90 % ⇒ DATA_BLOCKED.
- Podíl dní s ΔS(x) = 0 přesně (podezření na přenesenou hodnotu) v období: ≥ 20 % ⇒ DATA_BLOCKED (zásoba USDT se mění
  prakticky denně; tolik nul znamená zamrzlý zdroj).
- Popisně: medián |g|, počet dní g < 0, výsledek pro percentil 70 a 90 (**jen popisně, rozhodnutí z nich nedělá**).

## 6. Rozhodovací pravidlo (zmrazeno před daty)

1. **DATA_BLOCKED** dle §3/§5 ⇒ bez verdiktu síly; zapíše se, další krok jen on-chain 0b, pokud se vejde do rozpočtu.
2. **POWER_NO-GO:** N_eff < 300 celkem **nebo** < 75 v holdoutu ⇒ uzavřít, N +0, bez ladění percentilu.
3. **NO-GO_OVERLAP:** max(|ρ_s(g(D−1), r1(D))|, |ρ_s(g(D−1), r7(D))|) ≥ 0,5 (Spearman přes všechny platné dny období)
   ⇒ emise jen kopíruje minulý výnos BTC (momentum/reakce), ne nová informace; uzavřít, N +0. Reziduum po výnosu = nová
   hypotéza, ne oprava.
4. **GO_STEP0B:** jinak ⇒ další krok = PIT vrstva z on-chain emisí (Ethereum `Issue`/Tron mint přes veřejné RPC) +
   zmrazení výkonnostního protokolu (směr long BTCUSDT perp v TRUE dny vs. všechny platné dny, náklady standard ×1/×2/×3,
   skutečný funding, DSR s N = 482 + varianty). Nic z toho tento krok nespouští.
- Výsledek se nezávisle přepočte z uložených surových dat (`run/raw_*.json.gz`, `run/btc_1d.csv.gz`) příkazem `recount`
  (bez numpy, vlastní percentil a Spearman) a musí se shodovat (MATCH) v N_eff, holdoutu a ρ na 1e-9.
