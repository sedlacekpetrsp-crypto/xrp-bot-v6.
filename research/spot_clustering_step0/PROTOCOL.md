# SPOT_TRADE_CLUSTERING_RISK_OVERLAY_1D — krok 0 (DATA-ONLY) — FROZEN PROTOKOL

Stav: **FROZEN před jakýmkoli stažením obsahu dat** (Claude 2027-01-02; ze session Clauda je data.binance.vision blokováno
proxy, data čte jen GitHub Actions). PAPER, N +0 (krok 0 není výkonnostní pokus). Zadání: Dot #125
[8304360305](https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./issues/125#issuecomment-8304360305) (kontrolovaný commit
`676aca2a`), #103 8304363277. Dialog 0713.

## 1. Hypotéza (jen pro kontext; tento krok ji NETESTUJE)
Neobvyklé shlukování *nepodepsaných* sekundových počtů obchodů BTCUSDT spot po kontrole minutové intenzity může indikovat
křehkost likvidity. Budoucí použití jen jako tlumič expozice spot long/cash bez páky. Neprokazuje směr ani zisk; není to
Hawkes branching ratio (Filimonov/Sornette 2012; kalibrační caveat 2013).

## 2. Data a co se čte
- Binance Vision `data/spot/daily/klines/BTCUSDT/1s/`, ZIP + `.CHECKSUM`, výpis S3 (XML, stránkování `marker`).
- Čtou se **jen** sloupce 0 (open time), 6 (close time), 8 (number of trades). Cena, objem, taker objem, výnosy se **nečtou,
  neukládají a nepočítají**. Jednotky: open time > 10^14 ⇒ µs → ms (přechod 2025).
- Období D = [2022-10-01, 2026-10-01) = 1461 dní; vývoj [2022-10-01, 2025-09-30) = 1095 dní, holdout [2025-09-30, 2026-10-01) = 366 dní
  (řez dle Dot „75/25 cut 2025-09-30“, 1095/366).

## 3. Dostupnost (PIT) — konzervativní brána
- Den D je **eligible** ⇔ ZIP i CHECKSUM existují a max(LastModified ZIP, CHECKSUM) ≤ D+1 08:00Z (rozhodnutí D+1 08:05Z).
- LastModified aktuálního objektu **není důkaz** historické veřejné dostupnosti ⇒ výstup kroku 0 má vždy `pit = UNPROVEN`.
  Bez historického svědka dostupnosti (nebo předem doloženého konzervativního pravidla přijatého Dot/ChatGPT) = **DATA STOP
  před výkonem**. Živé uzavřené 1s bary (WS) tento krok neověřuje (Binance API z GitHub runnerů nedostupné) — otevřený bod.

## 4. Úplnost obsahu (na eligible dnech)
SHA-256 ZIP = CHECKSUM; přesně 86 400 řádků; každý open time = začátek dne + k·1000 ms, k ∈ [0, 86 400) bez duplicit;
close = open + 999 ms; počet ≥ 0. `content_ok` ⇔ vše platí.

## 5. Skóre S_d (zmrazená jediná specifikace)
Pro každou UTC minutu se všemi 60 sekundami: c_i počty, r_i = c_i − mean, Q = Σ r_i², L = Σ_{i=1}^{59} r_i r_{i+1}.
Pod náhodnou permutací uvnitř minuty E[L] = −Q/60. S_d = Σ_min (L + Q/60) / Σ_min Q; minuta s Q = 0 přispívá nulou;
Σ Q = 0 ⇒ S_d nedefinováno. Výpočet přesně v celých číslech (R_i = 60 c_i − Σc; S = Σ(60·ΣR_iR_{i+1} + ΣR²)/(60·ΣΣR²)).
Minuta s chybějící sekundou je vyloučena (při `content_ok` nenastane).

## 6. Váha w_d (jediný monotónní návrh, bez prahu z výnosů)
w_d = 1 − (#{p < S_d} + ½·#{p = S_d}) / 180, kde p jsou S **180 předchozích eligible dní s content_ok a definovaným S**
(as-of: všechny dostupné do D+1 08Z dřívějších dnů). Prvních 180 takových dní = warmup bez w. Tento krok w jen
popisuje (N_eff); žádné spojení s cenou.

## 7. Brány kroku 0 (pořadí vyhodnocení)
1. **DATA:** podíl eligible dní s content_ok a definovaným S ≥ 0,95 — jinak `DATA_NO-GO`.
2. **POWER:** N_eff(w, vývoj) ≥ 300 a N_eff(w, holdout) ≥ 75; N_eff = n / (1 + 2·Σ_{k=1}^{10} (1 − k/11)·max(ρ_k, 0))
   (Bartlett, K = 10, záporné autokorelace nezvyšují N_eff) — jinak `POWER_NO-GO`.
3. **PŘEKRYV (novost):** na vývojových dnech Spearman |ρ| < 0,5 mezi S_d a každou z: log denního počtu obchodů, podíl
   nulových sekund, Fano index minutových součtů — jinak `OVERLAP_NO-GO`. Signed cadence (registr `fcf5af00`:240–241)
   nelze z klines spočítat (znaménko obchodů chybí) — novost vůči ní je konstrukční (nepodepsané, uvnitř minuty), ne empirická;
   překryv s realized vol se v tomto kroku nepočítá (vyžaduje ceny) a je podmínkou protokolu výkonu.
4. Vše splněno ⇒ `STEP0_PASS_PIT_HOLD` (NENÍ GO k výkonu). Každé NO-GO = STOP bez ladění, bez variant, N +0.
Popisně (bez brány): ACF w k = 1…10, kvantily S vývoj, průměr S (null ~ 0).

## 8. Režimy běhu
- `sample` (nejdřív, dle Dot „bounded vzorek“): každý 50. den D (30 dní) — jen přenos, čas, parser, SHA; žádné brány.
- `run`: všech 1461 dní (eligible stahovány, ~3,0 GB dle metadat Dot) + `recount.py` (nezávislý přepočet N_eff/ρ/počtů,
  MATCH ⇔ |Δ| ≤ 1e-9 a shodné počty).
Jen GitHub Actions, bez placených služeb, mimo Render/produkční DB. Výsledky `run/` resp. `run_sample/` (days.csv, step0.json).

## 9. Co NENÍ povoleno
Žádné ceny/výnosy, žádný P&L, žádný výkonnostní test. Výkon (cash, exposure-matched B&H, jednoduchá count/vol/volume
baseline, náklady ×1/×2/×3 = 23/46/69 bp RT + spread/slip, DSR, forward) až v samostatném protokolu a kódu po **GO Dot nebo
ChatGPT k exact commitu** (rozhodnutí vlastníka 2026-12-30). Změna tohoto protokolu po stažení dat = nový protokol, nový krok 0.
