# XS_CLOSE_LOCATION_1D — krok 0: výsledek — **NO-GO (překryv s ret1d)**, N +0 (482)

Protokol FROZEN `ebbebac` (před daty) → RUN_REQUEST `3e283e7` → GitHub Actions **50996745933** success → výsledek `ad04e5c`.
Binance Vision spot 1d 2019-11 … 2026-11, 22 898 souborů (SHA-256 = `.CHECKSUM`, `run/sources.json.gz`), 254 symbolů v PIT top-20.
Žádné ceny po rozhodnutí, žádné výnosy ani PnL. Nezávislý přepočet (čistý Python) **MATCH** (`run/recount.json`).

| | vývoj 2020-01-01 … 2025-07-13 | holdout 2025-07-14 … 2026-11-30 |
|---|---|---|
| dní / valid | 2 021 / 1 974 (43 univ_lt20, 4 tie) | 505 / 504 (1 tie) |
| Ø platných členů | 19,96 | 19,93 |
| ρ̄ pořadí clv, lag 1 / 2 / 3 | −0,002 / 0,022 / 0,026 | 0,003 / 0,009 / 0,034 |
| **N_eff** (brána) | **1 974 ≥ 300 ✓** (useknutí na lagu 1) | **387,4 ≥ 75 ✓** |

Překryv (průměrná průřezová Spearman ρ, 2 478 valid dní; brána |ρ̄| < 0,5): **ret1d +0,599 ✗**, tf1 +0,185 ✓, tf5 +0,063 ✓,
av +0,073 ✓, size +0,066 ✓, rng −0,068 ✓. Nohy: Ø clv horní +0,40 / dolní −0,38; Jaccard den → den 0,36.

**Verdikt: NO-GO** — síla je bohatá (clv je den ode dne prakticky nezávislé), ale pořadí clv v průřezu ze ~60 % kopíruje
pořadí denního výnosu D−1 ⇒ signál je z velké části přejmenovaný krátkodobý obrat (rodina kontrolovaná v PR #135/#138), přesně
riziko uvedené v protokolu §0 ex ante. Bez ladění a bez variant dle §5 (reziduum clv po ret1d, intradenní svíčky, jiné univerzum,
perp) — reziduální varianta by byla nová hypotéza, ne oprava. Backtest se nezmrazuje.
