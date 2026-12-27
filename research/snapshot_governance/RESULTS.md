# SNAPSHOT_GOVERNANCE_VALUE_ACCRUAL — krok 0 — **POWER_NO-GO** (2026-12-25, autopilot běh #291)

Protokol FROZEN `1e9f043d` (před daty), kód běhu 2 `6b5fa75e` (jen oprava mechaniky, viz EXECUTION_NOTES.md),
RUN_REQUEST `d9eb0430`, Actions **51684967778** success, výsledek `419ebce5` (`step0_result.json`, `events.csv`).

| Krok | Počet |
|---|---|
| Uzavřené návrhy 2021-01 – 2026-11 (sken úplný, poslední `end` 2026-11-30 23:59:59Z) | 421 527 |
| Shoda regexu titulku | 1 570 (detaily 1 570/1 570, 0 selhání) |
| Vítězí 1. volba s > 50 % (single-choice/basic) | 1 103 |
| Jediný symbol ve strategiích (mimo stable/ETH/BTC) | 754 (UNKNOWN 349) |
| Pár `{SYM}USDT` v Binance Vision v den `end` | 120 |
| Po dedup 1/symbol/7 d | **92 = 78 vývoj / 14 holdout** |

- **Brána síly ✘:** 78 < 300 a 14 < 75 (chybí ~74 % / 81 %). Brána PIT polí ✔ (100 % `created`/`end`/CID), verified 91 %, `final` 99 %.
- Koncentrace: CAKE 48/92 (PancakeSwap týdenní burn) ⇒ efektivní nezávislých tokenů ještě méně; jev se navíc zmenšuje
  (2022: 31 → 2025: 9 → 2026: 5).
- Ani horní mez bez filtru univerza (1 103 schválených návrhů, z velké části tokeny mimo Binance) by po dedup nedala
  obchodovatelných 300/75 na Binance spotu.
- **Verdikt: POWER_NO-GO bez ladění** (regex, práh většiny, mapování ani okno se nemění; žádná varianta). Ceny nestaženy,
  PnL nepočítáno. N +0.
- Znovuotevření jen s jiným obchodovatelným univerzem s PIT daty (např. DEX/perp s historií), ne rozšířením regexu.
