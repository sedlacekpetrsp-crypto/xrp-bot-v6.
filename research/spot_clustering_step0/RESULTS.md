# SPOT_TRADE_CLUSTERING_RISK_OVERLAY_1D — krok 0 — VÝSLEDEK: **POWER_NO-GO** (STOP bez ladění, N +0)

Protokol FROZEN `369541c8` (před daty) · sample run 53286037135 → `7fb866a1` · plný run 53286301998 (`b2181869`) → `74b31440`
· recount **MATCH** (`run/recount.json`). Čteny jen open/close time a počet obchodů; ceny ani výnosy nečteny.

| Brána | Hodnota | Práh | Stav |
|---|---|---|---|
| ZIP+CHECKSUM existují | 1461/1461 | — | ✓ |
| Eligible (max LastModified ≤ D+1 08Z) vývoj/holdout | 843/362 | — | (shoda s Dot 8304360305) |
| DATA: content_ok ∧ SHA MATCH ∧ S definováno | 1205/1205 = 1,00; SHA mismatch 0; 3 042 219 527 B | ≥ 0,95 | PASS |
| POWER: N_eff(w) vývoj (raw 663 po warmup 180) | **209,0** | ≥ 300 | **FAIL** |
| POWER: N_eff(w) holdout (raw 362) | 128,1 | ≥ 75 | PASS |
| PŘEKRYV ρ_S: log počet / nulové sekundy / Fano min. | −0,144 / −0,088 / +0,183 | \|ρ\| < 0,5 | PASS |
| PIT | UNPROVEN (LastModified aktuálního objektu) | — | HOLD |

Popisně: ACF w vývoj k=1…10 = 0,27 0,25 0,20 0,21 0,19 0,19 0,21 0,16 0,16 0,23 (perzistentní režim, pomalé odeznívání);
S vývoj průměr 0,184 (kvantily 5/25/50/75/95 %: 0,116 / 0,144 / 0,170 / 0,213 / 0,297) — kladné ve všech dnech vzorku,
tj. shlukování uvnitř minuty je strukturální, variace mezi dny je pomalá ⇒ málo nezávislé informace.

Verdikt dle §7: `POWER_NO-GO` — STOP, žádné varianty (jiné K, okno warmup, symbol, řez) se nezkouší. N +0.
