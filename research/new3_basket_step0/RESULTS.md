# NEW3 C BASKET — krok 0 (datový / power audit) — VÝSLEDEK

**Verdikt brány (PROTOCOL_STEP0 §5): NO-GO** — dvě kontroly selhaly (síla holdoutu a překryv s betou toku). Bez ladění, bez variant.
Bez cen po vstupu, bez výnosů/PnL. N +0 (482). Protokol + kód FROZEN `1fe5c9b` (FROZEN.sha256 ověřen v Actions),
RUN_REQUEST `bbcdbb6`, Actions **50921515375** (success), výstup `b73513a` (`run/step0.json`, `run/panel.csv.gz`
SHA-256 `d097cdc8…a8ea3f`, `run/sources.json.gz` = SHA-256 všech 25 117 zipů, CHECKSUM ověřen; `run/recount.json`).

## Brána
| Kontrola | Hodnota | Práh | |
|---|---|---|---|
| N_eff vývoj (2020-01-01 … 2025-07-13) | 338,1 (valid 1 148 / 2 021) | ≥ 300 | PASS |
| **N_eff holdout** (2025-07-14 … 2026-11-30) | **37,6** (valid 141 / 505) | ≥ 75 | **FAIL** |
| ρ̄(basket, nf) — tok bez synchronizace | −0,312 | \|ρ\| < 0,5 | PASS |
| ρ̄(basket, Σx) | −0,380 | \|ρ\| < 0,5 | PASS |
| ρ̄(basket, TF5) | −0,102 | \|ρ\| < 0,5 | PASS |
| ρ̄(basket, beta_p 30 d) | −0,051 | \|ρ\| < 0,5 | PASS |
| **ρ̄(basket, bflow = beta toku × tržní tok)** | **+0,539** | \|ρ\| < 0,5 | **FAIL** |
| ρ̄(basket, ret1h) — obrat ceny posl. hodiny | −0,084 | \|ρ\| < 0,5 | PASS |
| ρ̄(basket, ret1d) | −0,037 | \|ρ\| < 0,5 | PASS |
Nezávislý přepočet (čistý Python) z `panel.csv.gz`: **MATCH** (N_platných, N_eff, všech 7 ρ̄).

## Popisně (bez ladění)
- **Perzistence skóre:** autokorelace pořadí basket k = 1…10 je kladná po celé délce (vývoj 0,10–0,14, holdout 0,09–0,20),
  na rozdíl od A (≈ 0). Useknutí K* = 10 je tedy dolní mez sumy ⇒ skutečné N_eff je spíš **nižší** než uvedené (FAIL holdoutu
  tím jen zesiluje; PASS vývoje 338 je hraniční). Jaccard noh den→den 0,21 / 0,19 (náhodně ≈ 0,14).
- **Překryv s betou:** basket se rozkládá na bflow (beta toku člena × tok ostatních) a bresid (reziduál) — oba s ρ̄ ≈ +0,54.
  Polovina pořadí je tedy „kdo má vyšší betu k tržnímu toku“, přesně riziko z triáže `6375ba4` a výhrada ChatGPT R1.
  Cenová beta 30 d s basket nesouvisí (−0,05) — překryv je v toku, ne v ceně.
- Pokrytí: z 1 317 úplných dní má epizodu (≥ 15/19 prodávajících minut) prakticky každý (no_episode 4, partial 24 — v nich
  Ø 11 členů bez skóre); medián max. prodejních minut 8/60, ve valid dnech Ø 6,9 min na člena.
- Strany (Dot): long noha Ø nsell 6,5, beta_p 0,89, nf −0,053; short 7,4 / 0,95 / +0,033 — bez výrazné asymetrie pokrytí.
- Stejné omezení jako A: „všech 20 platných“ vyřadí 805/2 021 dní vývoje a 361/505 holdoutu (minuty s nulovým objemem);
  holdout je proto krátký už z konstrukce (141 valid dní) a autokorelace ho dál zmenší pod bránu.

## Závěr a další krok
**C BASKET = NO-GO na kroku 0**, STOP. Nezkoušet varianty (jiný práh, částečné dny, reziduál jako nové skóre — to by byla
post-hoc varianta bez nové informace). Fronta NEW3 #125 je vyčerpaná: A NO-GO (G0, `4088212`), B HOLD (P3), C NO-GO (krok 0).
N beze změny 482. Bez merge/deploy/LIVE.
