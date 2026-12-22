# XS_TRADE_SIZE_1D — krok 0: výsledek — **NO-GO (power)**, N +0 (482)

Protokol FROZEN `4e84451` (před daty) → RUN_REQUEST `b9def71` → GitHub Actions **50960308124** success → výsledek `1a50d0e`.
Binance Vision spot 1d 2019-11 … 2026-11, 22 898 souborů (SHA-256 = `.CHECKSUM`, `run/sources.json.gz`), 254 symbolů v PIT top-20.
Žádné ceny po rozhodnutí, žádné výnosy ani PnL. Nezávislý přepočet (čistý Python) **MATCH** (`run/recount.json`).

| | vývoj 2020-01-01 … 2025-07-13 | holdout 2025-07-14 … 2026-11-30 |
|---|---|---|
| dní / valid | 2 021 / 1 978 (43 univ_lt20) | 505 / 505 |
| Ø platných členů | 19,96 | 19,93 |
| ρ̄ pořadí ats, lag 1 / 5 / 10 | 0,673 / 0,398 / 0,219 | 0,621 / 0,374 / 0,227 |
| **N_eff** (brána) | **217,1 < 300 ✗** | **58,0 < 75 ✗** |

Překryv (průměrná průřezová Spearman ρ, 2 483 valid dní; brána |ρ̄| < 0,5): av **+0,428** ✓, an +0,092 ✓, size +0,017 ✓,
ret1d +0,049 ✓, tf5 +0,063 ✓; lvl +0,003 (popisně). Nohy: Ø ats long +0,176 / short −0,270; Jaccard den → den 0,48.

**Verdikt: NO-GO** — signál je mimo zamítnuté rodiny (všech 5 |ρ̄| < 0,5), ale pořadí ats je silně perzistentní (ρ̄ ještě
na lagu 10 ≈ 0,22, useknutí N_eff na 10 lazích je tedy spíš nadhodnocující) ⇒ nezávislých pozorování je málo na obě brány síly.
Bez ladění a bez variant (jiné okno, úroveň místo šoku, perp, jiné univerzum) dle §5. Backtest se nezmrazuje.
Poznámka pro oponenturu: perzistence může plynout z cenové hladiny (velikost obchodu v USDT roste s cenou) — to je důvod
nepokračovat, ne podnět k variantě.
