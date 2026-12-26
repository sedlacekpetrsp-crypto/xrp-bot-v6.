# XS_REALIZED_SKEW_1D — krok 1 PAPER backtest: výsledek (autopilot běh #300, 2026-12-26)

**Verdikt dle zmrazených bran: NO-GO na G0 i G0R (ladění 2020–2022).** Validace a holdout **neotevřeny** (ani nespočteny).
N +3 (490 → 493). Bez variant (PROTOCOL §7). Výhradně PAPER; žádný merge/deploy/Render/LIVE.

- Protokol + kód FROZEN `25f1e018` před cenami perpů → RUN_REQUEST `80bf6456` → Actions 51938930536 (success; pytest, `sha256sum -c`
  FROZEN OK) → výstup `3e4c357e`. Binance Vision 4 468 souborů (CHECKSUM, SHA-256 v `run/sources.json.gz`).
- **G1 data ✔:** 1 039 obchodovaných dní ladění (≥ 150), 10 390 noh primary; forced/unresolved 7 (0,07 %), fallback fundingu 89
  (0,86 %), no_quote členo-dnů 16; nezávislý přepočet z `trades.csv.gz` 3 114 dní **MATCH** (max chyba 0,0).
- **G0 ✘ (primary, ×1):** průměrný hrubý **−7,7 bp/den** (NW t **−1,31**) — **opačné znaménko** než hypotéza; c̄ = 16,9 bp/den
  (obrat 1,47/den × 11,5 bp; funding ≈ 0). Práh 3 × c̄ = 50,6 bp. Čistý ×1 −24,5 bp/den, ×2 −41,4, ×3 −58,3; Σ ln ×2 −4,52; max DD ×2 98,9 %.
- **G0R ✘ (anti-reverze):** resid hrubý −3,4 bp/den (t −0,64); baseline ret1d hrubý −3,3 bp/den (t −0,49); primary − baseline
  čistý ×1 = **−4,4 bp/den** (< +5 bp).
- Benchmark EW long top-20 hrubě +12,4 bp/den; BTC perp Σ ln +0,22 (ladění, informačně).
- Popisně: plné RT 23 bp × 2 (`net2_full_rt`) primary −53,7 bp/den — netting nic nezachraňuje.

**Závěr:** loterijní prémie z realizované šikmosti 5m spotových výnosů se v PIT top-20 kryptoměn na horizontu 24 h neprojevila
(hrubá hrana mírně záporná, v šumu), daleko pod náklady. Rodina XS denních OHLCV kandidátů: 6. NO-GO na G0. Nedokládá nic o
jiných horizontech; nové varianty se nespouští.
