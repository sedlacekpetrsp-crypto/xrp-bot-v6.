# NEW3 A CADENCE_5M_1D — VÝSLEDEK PAPER backtestu

**Verdikt (PROTOCOL §6–§7): NO-GO na G0** — validace a holdout **neotevřeny** (ani nespočteny). N +4 (478 → **482**).
Protokol + kód FROZEN `6955aeb` (FROZEN.sha256 ověřen v Actions), RUN_REQUEST `0b7f6fc`, Actions **50877244742** (success),
výstup `486d163` (`run/results.json`, `run/daily.csv`, `run/trades.csv.gz`, `run/sources.json.gz` = SHA-256 29 571 zipů
s ověřeným `.CHECKSUM`; `run/recount.json` MATCH, 648 dní, max. chyba 0).

## G0 (jen ladění 2020-01-01 … 2022-12-31, primární „strict“)
| | Hodnota | Práh | |
|---|---|---|---|
| Obchodované dny | 294 (síla G1 ≥ 150 PASS) | | |
| Průměrný hrubý denní výnos L/S | **+14,7 bp** | ≥ 3 × c̄ = 70,0 bp (c̄ = 23 bp + 0,3 bp funding) | **FAIL** |
| NW t (lag 5) hrubého | **1,13** | ≥ 2 | **FAIL** |
| Čistý ×1 / ×2 / ×3 (Ø/den) | −8,6 / −31,6 / −54,6 bp | | |
| Σ ln(1 + čistý) ×1 / ×2 / ×3 | −0,312 / −0,990 / −1,669 | | |
| PF ×1 / max DD ×1 | 0,88 / 41,5 % | | |

Hrubá hrana je kladná, ale v šumu (t 1,13) a ≈ 1,6× menší než samotný náklad jednoho round-tripu; po nákladech záporná ve všech
stresových úrovních. G1 data: forced/unresolved výstupy 6/2 940 noh (0,2 %), funding fallback 42/2 940 (1,4 %), přepočet MATCH ⇒ PASS.

## Popisně (nehodnotí se, nic se nevybírá)
- Dny bez obchodu (ladění, 1 096 kal. dní = 294 obchodovaných + zbytek): strict `univ_lt20` 43, `incomplete` 442, `few` 317 (filtr S5 Dot (i) často nechá < 5 kandidátů
  na straně); relaxed: 43 / 215 / 484.
- Mezi top-5/bottom-5 podle cad bez filtru (6 110 noh): S5 = 0 u 0 %, opačné znaménko S5 u **35 %** ⇒ filtr Dot je podstatný.
- Koše jen podle S4 / jen podle S6 (kontroly): hrubě −7,4 / −2,9 bp/den ⇒ 5min skóre je lepší než kontroly, ale pořád v šumu.
- Ø nf long − short 0,069 (nohy se liší i čistým tokem — část signálu může být prostý tok, viz XS_TAKER_FLOW).
- Benchmark EW long top-20 hrubě +20,7 bp/den; XRP perp Σ ln +0,39 (ladění, informačně).

## Závěr
STOP bez variant (jiné k, okno, horizont, nohy, filtr, univerzum, netting, spot) dle PROTOCOL §7. A CADENCE uzavřena NO-GO.
Fronta #125 (4): **C BASKET** — krok 0 nyní povolen (A skončila), povinně reziduál po betě; B USDC_SHARE zůstává HOLD (P3).
Bez merge/deploy/LIVE. Oponentura ChatGPT/Dot asynchronně (draft PR #144).
