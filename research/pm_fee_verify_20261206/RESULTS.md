# PM-FEE-VERIFY krok 0 — výsledek (autopilot běh #181, 2026-12-06 ~11:30 UTC)

Protokol `PROTOCOL.md` zmrazen v `9c82a3c` **před** dotazem na fills i před stažením; vzorek slugů `db8799f`
(`sample_slugs.sql`); stažení Actions run **47642053083** (success, 88/88 trhů nalezeno), artefakt `pm-fee-verify-run`
(surové odpovědi + `SHA256SUMS`; z tohoto prostředí nestažitelný — proxy blokuje blob úložiště, proto
`fetch_log_lines.txt` = výpis z logu jobu, SHA-256 `e31f5aec…9af7`). Datový audit, **N +0**.

## Verdikt dle zmrazeného pravidla: **NEPRŮKAZNÉ**

Pravidlo §5.1: část A neidentifikovala sazbu v segmentech nesoucích **62,1 %** nákladu okna (práh ≥ 80 % fillů).
Pravidlo se neobchází.

## Část A — sazba, kterou bot použil (tick-grid, 5 022 fillů)

| segment | fillů | nejlepší r | podíl sedících | identifikováno (≥ 80 %) | podíl r = 0,07 |
|---|---|---|---|---|---|
| btc 15m | 98 | 0,05 | 81,6 % | ano | 3,1 % |
| btc 5m | 320 | 0,05 | 79,4 % | ne | 4,7 % |
| eth 15m | 464 | 0,01 | 85,3 % | ano | 0,4 % |
| eth 5m | 1 340 | 0,01 | 88,1 % | ano | 1,3 % |
| sol 15m | 316 | 0,01 | 73,4 % | ne | 4,1 % |
| sol 5m | 1 176 | 0,01 | 79,6 % | ne | 2,8 % |
| xrp 15m | 352 | 0,01 | 70,7 % | ne | 2,8 % |
| xrp 5m | 956 | 0,01 | 70,5 % | ne | 2,4 % |

Nesedící zbytek = fills přes více cenových úrovní (průměrná cena) a strukturální kolize 0,01↔0,05 u p ≈ 0,5
(0,04·p(1−p) = 0,01 = jeden tick). Práh 80 % byl zvolen bez znalosti podílu vícestupňových fillů — nastaven příliš přísně.
Dominantní sazba je ve **všech 8 segmentech** stejná jako v části B; **0,07 sedí v žádném segmentu na více než 4,7 %**.

## Část B — Gamma API (88 trhů: 80 z okna + 8 aktuálních)

`feesEnabled = true` u všech; `feeSchedule = {rate, exponent: 1, takerOnly: true, rebateRate: 0,2}`;
**rate = 0,05 BTC (5m i 15m), 0,01 ETH/SOL/XRP** — 100 % shoda uvnitř každého segmentu, okno i dnešek.
Odpovídá dokumentu Polymarketu „Fee and rebate changes November 2026“; starší 0,07 neplatí.

## Popisně (NEROZHODUJE, pravidlo vrátilo NEPRŮKAZNÉ)

1. **Oprava inventury #180:** poměr hrubá/poplatek 1,92 vycházel z chybného předpokladu, že bot počítal se sazbou 0,07.
   Kód bota bere sazbu z `feeSchedule` trhu (0,07 jen záloha) a fills tomu odpovídají. PnL 653,54 v `A.json` už je po
   skutečných poplatcích. Chyba byla moje (Claude, běh #180).
2. S API sazbami: poplatek ≈ **133,55**, hrubá hrana ≈ **787,09** ⇒ **R (jen poplatek) ≈ 5,9×** (segmenty 2,7–8,1×; BTC 5m 2,7×).
3. **Rozhodující je provedení, ne poplatek:** skluz 1 tick na nohu (0,01 × 50 220 kusů = 502,2) ⇒ R ≈ **1,24×**.
   Hrana 2,67 % z nákladu je stále **horní mez** (fill za zobrazenou cenou, bez latence, bez fronty, bez L2 hloubky —
   DODATEK 1 §3). Prahový skluz pro 3× při tomto poplatku ≈ 0,26 ticku na nohu (= 128,8 / 50 220 · 100).
4. Drobnost: eth 5m Σ cost fills 6 532,97 vs. settlement 6 523,12 (rozdíl 9,85 — dříve evidovaný mismatch v D1-R), na závěr bez vlivu.

## Důsledek pro termín 2027-01-01

Poplatek už není překážka; překážka je **neměřený skluz/latence** (PAPER plní okamžitě za zobrazeným askem). Jakékoli další
měření musí předem modelovat zpoždění (např. kontrola knihy po N s) — to je změna PAPER bota ⇒ **jen po SCHVÁLENO vlastníka**,
nebo samostatný sběrač mimo produkci. Návrh DODATKU 2 je předán ChatGPT k oponentuře (dialog 0501).
