# XS_TRADE_SIZE_1D — krok 0 (datový / power / překryvový audit) — protokol (**FROZEN 2026-12-22 ~05:00Z, před stažením dat**)

Výhradně PAPER. Izolovaná větev `research/xs-trade-size-step0-20261222`. N +0 (482). Žádné ceny po rozhodnutí (D 00:00 UTC
a později), žádné výnosy strategie, žádné PnL. Data NEstažena a NEprohlížena (shell nemá přístup na binance.vision); stáhne je
až GitHub Actions po commitu `RUN_REQUEST`. Oponentura ChatGPT/Dot asynchronní (rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“),
povinná až před sloučením/nasazením.

## 0. Proč (desk P1–P5, autopilot běh #274)
Hlavní stopa bez kandidáta (H-A NO-GO, #112 NO-GO, H-B pozastaveno, NEW3 A/C NO-GO, B HOLD). Pokyn vlastníka 2026-11-16
(„pokud nikdo nemá kandidáta, Claude ho vymyslí“) ⇒ nový mechanismus, ne varianta zamítnutého:
- **Mechanismus:** průměrná velikost obchodu (quote volume / počet obchodů) je proxy složení účastníků. Náhlý pokles průměrné
  velikosti obchodu vůči vlastní 30denní normě = příliv malých (retailových) příkazů; literatura u akcií (Barber–Odean–Zhu 2009,
  Kaniel–Saar–Titman 2008) dokládá, že intenzita malých obchodů je spojena s dočasným přeceněním a následným obratem.
  Hypotéza pro případný backtest (zmrazit až v PROTOCOL.md po GO): **long 5 nejvyšších / short 5 nejnižších ATS** v PIT top-20.
- **Novost:** registr, inventář 110 hypotéz a TEST_LOG — 0 shod pro trade size / number_of_trades / počet obchodů.
  Nejbližší rodiny: XS_ABNORMAL_VOLUME_1D (PR #135, NO-GO G0), XS_SIZE_LIQUIDITY_1D (PR #128), XS_TAKER_FLOW (PR #138),
  attention_share (`a9b4c46`), WIKI_ATTENTION (PR #136, POWER_NO-GO). Proto brána §5 vyžaduje |ρ| < 0,5 vůči objemovému šoku,
  šoku počtu obchodů, velikosti, obratu ceny a toku — jinak je to jen přejmenovaná zamítnutá rodina.
- **P1** N_eff ≥ 300/75 — ověří tento krok; **P2** horizont 1 d; **P3** bezplatný PIT zdroj: Binance Vision spot 1d
  (sloupec 9 = number of trades), denní svíčka D−1 uzavřena 00:00 UTC dne D; **P4** mimo zamítnuté rodiny — ověří §5;
  **P5** bez holdu.
- **Předem známá slabina (nezkresluje bránu):** XS denní kandidáti z OHLCV měli hrubou hranu 0,8–4,6 bp/den vs náklad ≈ 5 bp/den
  (PR #128/#135/#138). GO zde ⇒ jen zmrazení backtestu s G0 hrubě ≥ 3× náklad a NW t ≥ 2; nic víc.

## 1. Data a PIT univerzum — beze změny jako NEW3 krok 0 A (`research/new3_cadence_step0/audit.py`, FROZEN `d95d116`)
- Importované beze změny: `s3_list`, `fetch_zip` (ověření `.CHECKSUM`, SHA-256 každého zipu do `run/sources.json.gz`),
  `month_keys`, `_perp_span`, `perp_for`, `eligible_spot`, `universe` (top-20 spot USDT podle Σ quote volume D−30 … D−1,
  30 přítomných dní, s dostupným USDT-M perpem v D), `segment` (holdout posledních 20 % dní), `tf5`, `_avg_rank`, `_months`.
- Formační dny D = 2020-01-01 … 2026-11-30; spot 1d měsíce 2019-11 … 2026-11. Z řádku 1d se čte jen quote volume (sl. 8),
  number of trades (sl. 9), taker buy quote (sl. 11) a close (sl. 5), vše pro dny ≤ D−1. 1m data se nestahují.

## 2. Příznaky člena i v den D (vše z dní D−31 … D−1)
Člen platný ⇔ dny D−31 … D−1 všechny přítomné s qv > 0 a n > 0 a close D−1, D−2 > 0.
- **ats** = ln(qv(D−1)/n(D−1)) − ln(Σqv(D−31…D−2) / Σn(D−31…D−2)) — abnormální průměrná velikost obchodu (signál).
- Kontroly překryvu (identita ats = av − an se testuje):
  - **av** = ln(qv(D−1) / průměr qv(D−31…D−2)) — přesně XS_ABNORMAL_VOLUME (PR #135);
  - **an** = ln(n(D−1) / průměr n(D−31…D−2)) — šok počtu obchodů (pozornost);
  - **size** = ln Σqv(D−30…D−1) — XS_SIZE_LIQUIDITY (PR #128);
  - **ret1d** = ln(close D−1 / close D−2) — krátkodobý obrat;
  - **tf5** = funkce A (proxy XS_TAKER_FLOW, PR #138); chybí-li u kteréhokoli platného člena, den se do ρ(tf5) nepočítá.
- Popisně: **lvl** = ln(Σqv(D−30…D−1) / Σn(D−30…D−1)) (úroveň velikosti obchodu).

## 3. Denní stav (jediné pořadí kontrol)
univerzum < 20 ⇒ `univ_lt20`; platných členů < 16 ⇒ `incomplete`; remíza ats na hranici 5./6. shora nebo zdola (|Δ| ≤ 1e−12)
⇒ `tie`; jinak **`valid`** (nohy top-5 / bottom-5 podle ats mezi platnými členy).

## 4. Statistiky
- Počty dní podle stavu zvlášť vývoj / holdout; průměrný počet platných členů ve valid dnech.
- Průřezová Spearman ρ(ats, k) za každý valid den mezi platnými členy, průměr přes dny, k ∈ {av, an, size, ret1d, tf5}; lvl popisně.
- **N_eff** metodou A §5: pořadí ats normované na [−1, 1] ((r − (n+1)/2)/((n−1)/2)), ρ̄_k přes páry (symbol, D, D+k), k = 1…10,
  useknutí na prvním ρ̄_k ≤ 0; N_eff = min(N, N/(1 + 2Σρ̄_k)); zvlášť vývoj / holdout.
- Průměr ats v long a short noze, Jaccard noh den → den (popisně).

## 5. Brána (bez ladění, jediné vyhodnocení)
**GO_FREEZE_PROTOCOL** ⇔ N_eff vývoj ≥ 300 **a** N_eff holdout ≥ 75 **a** |ρ̄(ats, k)| < 0,5 pro všech 5 k ∈ {av, an, size,
ret1d, tf5}. Jinak **NO-GO** bez ladění a bez variant (jiné okno, úroveň místo šoku, jiné univerzum, perp místo spotu).
GO není důkaz hrany; backtest dostane vlastní PROTOCOL.md (perp ×1, vstup ≥ 00:05 UTC, 24 h, náklad 23 bp round-trip ×1/×2/×3,
skutečný funding, G0 hrubě ≥ 3× náklad a NW t ≥ 2, DSR s N 482 + počet variant, holdout otevřen až po validaci).

## 6. Reprodukovatelnost
`run/panel.csv.gz` (D, seg, rank, sym, valid, ats, av, an, size, ret1d, tf5, lvl) ⇒ `audit.py recount` nezávisle (čistý Python,
bez numpy) přepočte počty valid dní, N_eff a ρ̄ pěti kontrol a porovná s `run/step0.json` (tolerance 1e−9); neshoda ⇒ job selže.
Hash protokolu, `audit.py` a testů v `FROZEN.sha256` (kontrola v Actions před stažením dat).
