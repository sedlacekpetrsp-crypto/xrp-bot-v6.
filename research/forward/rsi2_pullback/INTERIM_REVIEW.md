# Forward RSI(2) — průběžná kontrola (PRELIM)

Protokol `INTERIM_REVIEW_PROTOCOL.md` (zmrazen před výpočtem). Signální dny 2026-11-07 … 2026-12-14. Jen shoda s backtestem + stop-loss pravidlo; **nehodnotí ziskovost**. Post-hoc výjimka, B6 nesplněno.

| aktivum | BT způsobilé dny | BT signály | p/způs. den | FWD způsobilé dny | FWD signály | BT obchody ×1 |
|---|---|---|---|---|---|---|
| BTCUSDT | 1308 | 111 | 0.0849 | 5 | 0 | 57 |
| ETHUSDT | 1262 | 96 | 0.0761 | 1 | 0 | 52 |
| XRPUSDT | 1181 | 94 | 0.0796 | 0 | 0 | 49 |
| LTCUSDT | 950 | 80 | 0.0842 | 1 | 0 | 45 |

- **K1 četnost signálů | režim:** SOULAD (μ = 0.58, S = 0, p = 1.000)
- **K2 mechanika:** OK (vstupy ×1 vč. otevřených 0)
- **K3 průměrný obchod:** nelze (n < 5) (n = 0, BT Ø 0.68 % ± 7.65 %)
- **K4 skluz:** shodný model, neměřitelné v PAPER bez exekuce
- **K5 stop-loss:** nespuštěno (×2 0.00 %, ztráty po sobě 0)
- I1 (informace): nepodmíněně očekáváno 3.43 obchodů za 38 dní, P(0) = 0.033 — nerozhoduje (ignoruje režim).

**Rozhodnutí:** pokračovat beze změny do hlavního vyhodnocení (≥ 30 obchodů, nejdřív 2027-01-05).

Výhradně PAPER výzkum. Není to zisková strategie.

**Nezávislý přepočet (DODATEK 1, `interim_verify.py`, 416 archivů se SHA-256):** SHODA
