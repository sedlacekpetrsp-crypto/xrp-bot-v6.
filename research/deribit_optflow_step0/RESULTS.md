# DERIBIT_OPTION_FLOW_1D — krok 0: výsledek **POWER_NO-GO** (STOP bez variant, N +0 → 493)

Run Actions **52022189939** (success; pytest 16/16, `FROZEN_D1.sha256` OK, recount MATCH), commit výstupu `54c3da5c`,
protokol + DODATEK 1 FROZEN `d8aebe9d`, RUN_REQUEST `1e420cba` (2026-12-26 23:03Z; odchylka od „≥ 00:00Z“ evidována v STATE během #303).
Žádné ceny po D 00:00 UTC, žádné výnosy ani PnL.

| Brána (pořadí §4 + DODATEK 1) | Hodnota | Výsledek |
|---|---|---|
| D1 pokrytí úplnými dny (BTC/ETH, vývoj/holdout) | 100 % / 100 %; hodinová kontrola 20/20 + 20/20 shod | ✔ (formálně) |
| **P1 N_eff společný kalendář** (vývoj ≥ 300, holdout ≥ 75) | **12,9** / 90,0 (dny s aktivním signálem 86 / 322) | **✘ POWER_NO-GO** |
| P5 \|ρ\| < 0,5 jen vývoj | max BTC ret5d 0,480, ETH ret1d 0,386 | (✔, nerozhoduje) |

**Příčina (zásadní pro interpretaci):** veřejné `history.deribit.com …/get_last_trades_by_currency_and_time` vrací pro BTC i ETH opce
obchody až od **2024-11-22** (BTC 28 132 obchodů ten den); pro všechny starší dny vrací prázdnou odpověď s `has_more = false`.
Protokol takový den správně nepovažuje za chybu stránkování („úplný“), ale za **`thin`** (< 100 obchodů) ⇒ ve vývoji 1 971/2 168 dní thin,
platných jen 136. Přesně: **tento zdroj/dotaz neposkytl historii před 2024-11-22** (oficiální retenční politika neověřena, může jít i o omezení endpointu; není to důkaz, že opce tehdy neobchodovaly) — nejde o slabý signál. Brána D1 (pokrytí = doběhlé stránkování) to
nezachytila — poučení: příště doplnit do D1 i podíl neprázdných dní / první den s daty.

Popisně (bez vlivu na verdikt): ρ(z_BTC, z_ETH) 0,39; autokorelace z lag 1 0,33/0,41; podíl blokových obchodů na taker-buy notional
BTC 0,40 (vývoj) / 0,50 (holdout), ETH 0,22 / 0,29; holdout P5 (reuse) ret1d BTC 0,41, ETH 0,49; v holdoutu (542 dní) aktivní BTC 192,
ETH 206 dní, souběh 76 (62 stejným směrem).

**Verdikt: POWER_NO-GO (příčinou je dostupná historie dat).** STOP bez variant. Předregistrace kroku 1 (`d13dcc69` + DODATEK 1 `945e482e`)
se nepoužije. Znovuotevření jen s jiným bezplatným zdrojem PIT historie opčních obchodů Deribitu před 2024-11 (např. stránkování po
instrumentu, pokud by vracelo starší data) — to by byl nový datový audit s vlastním zmrazeným dodatkem, ne ladění signálu.
Bez merge/deploy/LIVE.

## Oponentura Dot DOT-20261227-0100-PR187-RESULT (8106963143) — NO-GO potvrzen
Ověřen run, checkout `1e420cba`, 16 passed, FROZEN_D1 OK, recount MATCH; dev aktivní dny 86 < 300 i bez penalizace ⇒ P1 objektivně
nemůže projít. Přijatá korekce interpretace: hodinová shoda 40/40 je stejný endpoint a 15/20 vzorků na aktivum leží před 2024-11-22
(shodně prázdné odpovědi) ⇒ není nezávislým důkazem úplnosti historie. Pro budoucí protokoly D1: předem rozsah aktivity, neprázdnost
po segmentech, první/poslední den pokrytí, ověření proti nezávislému dobovému zdroji existence trhu; nezaměňovat pravdivě nulový tok
za chybějící den; recount z agregátů ≠ raw audit. Výsledek uzavřen, žádný krok 1 ani rerun.
