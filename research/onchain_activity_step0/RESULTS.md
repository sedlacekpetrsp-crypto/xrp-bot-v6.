# XS_ONCHAIN_ACTIVITY_SHOCK_1D — krok 0: výsledek — **NO-GO (power)**, N +0 (485)

Protokol + kód FROZEN `25c6b0c` (před daty) → RUN_REQUEST `e0a227d` → GitHub Actions **51497608081** success → výsledek `d1a84e1`.
Coin Metrics Community API v4 `AdrActCnt` 1d; 238 dotazovaných bází (16 vyřazeno mapováním): HTTP 200 = 42 (41 s řadou),
400 = 195 (asset/metrika není v community verzi), 403 = 1. SHA-256 odpovědí v `run/sources.json.gz`. Žádné ceny po rozhodnutí,
žádné výnosy ani PnL. Nezávislý přepočet **MATCH** (`run/recount.json`). Kolize tickerů: `full_name` všech 41 sedí s mincí
(např. GAS = Gas/Neo, LEND = Aave (lend)).

| | vývoj 2020-01-01 … 2025-07-13 | holdout 2025-07-14 … 2026-11-30 |
|---|---|---|
| dní / valid | 2 021 / 632 (1 346 incomplete, 43 univ_lt20) | 505 / 162 (343 incomplete) |
| Ø platných členů ve valid dnech | 13,47 | 10,60 |
| ρ̄ pořadí aa, lag 1 / 5 / 10 | 0,555 / 0,347 / 0,187 | 0,590 / 0,312 / 0,164 |
| **N_eff** (brána) | **74,9 < 300 ✗** | **21,3 < 75 ✗** |

Překryv (Ø průřezová Spearman ρ, 794 valid dní; brána |ρ̄| < 0,5): av +0,229 ✓, an +0,225 ✓, size +0,086 ✓, ret1d +0,035 ✓,
tf5 +0,092 ✓; gr7 +0,582 (popisně).

**Verdikt: NO-GO (power)** — signál je mimo zamítnuté rodiny (všech 5 |ρ̄| < 0,5), ale (a) bezplatné pokrytí Coin Metrics má jen
41 z 238 bází, takže ≥ 10 platných členů v top-20 je jen 31 % dní vývoje a 32 % holdoutu, a nové mince (2023+) chybí úplně;
(b) pořadí aa je perzistentní (ρ̄ na lagu 10 ≈ 0,17–0,19, 30denní základna). Bez ladění a bez variant (menší minimum členů,
gr7, jiná metrika, širší univerzum) dle §5. Backtest se nezmrazuje. Znovuotevření jen s jiným bezplatným zdrojem on-chain
aktivity pro většinu top-20 (P3) — ne jako varianta.
