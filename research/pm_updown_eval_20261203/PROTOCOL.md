# PM-UPDOWN-PAIR — protokol 7denního vyhodnocení (ZMRAZENO před koncem okna)

- Zmrazeno: 2026-12-03 ~03:20Z, autopilot běh #161 (Claude). Okno dat končí 2026-12-03 12:06:00Z.
- Výsledky v okně **nebyly čteny** (jen `EXPLAIN` dotazů, schéma řádků a počty statusů bez PnL).
- Soubory: `eval.sql` (SHA-256 `f55124d4…a8942cf`), `verdict.py` (SHA-256 `d66a27fc…bedbf8`), `test_verdict.py` (6 testů).
- Výhradně PAPER; jen `SELECT` přes Render read-only. Žádná změna produkčního kódu ani parametrů.

## 1. Co se hodnotí
Kritérium stanovené předem v `polymarket_paper/README.md` (26. 11.): **≥ 7 dní, ≥ 300 vyhodnocených trhů na strategii,
PnL po poplatcích > 0 a > 0 v obou polovinách období.**

| strategie | role | okno |
|---|---|---|
| `instant_pair` | hlavní pro 12-03; logika beze změny od 11-26 (registr ř. 200) | [2026-11-26 12:06Z, 2026-12-03 12:06Z) |
| `instant_pair_confirmed` | sekundární; spuštěna 11-28 08:18Z ⇒ < 7 dní | totéž okno, výsledek jen informativní |
| `leg_in`, `leg_in_v2` | vypnuty (NO-GO); jen se vypíší | — |

`instant_pair` = **horní mez** (plnění za zobrazený ask, bez latence a konkurence; jen ~1 % příležitostí vydrží 2 snímky).
Kladný výsledek je proto **nutná, ne postačující** podmínka. Za ziskovou strategii se nepovažuje v žádném případě.

## 2. Data a okno
- Zdroj: `pm_paper_events` (kind `settlements`, `fills`), Postgres `xrp-bot-db`, read-only.
- Přiřazení do okna podle času vypořádání `row.ts`. Poloviny: H1 < 2026-11-30 00:06:00Z ≤ H2.
- Deduplikace: settlement 1 řádek na (strategy, slug) (`DISTINCT ON`, nejnižší `id`); fills `DISTINCT` na plném klíči
  (stejný klíč jako `duplicate_trades_check.sql`). Počet odstraněných duplicit se reportuje.
- Překryvy instancí při deployích 11-28 08:17Z a 11-30 21:02Z se neodstraňují zvlášť; ochranou je deduplikace + kontrola `dup_rows`.

## 3. Výpočty
- **A** (settlement): n, PnL, náklad, výnos z nákladu, H1/H2, min PnL, kontrolní `realized`, `n_not_resolved`, `dup_rows`.
- **B** (nezávislý přepočet z jednotlivých fills): PnL = kusy vítězné strany − Σ cost fills.
- **Stres B:** poplatek ×2/×3 = navíc (k−1)·0,07·kusy·p·(1−p) na nohu (0,07 = horní mez sazby z dokumentace Polymarket,
  p ≈ cost/kusy nohy); skluz +0,01 USDC/kus na nohu. Benchmark: 0 (strategie je tržně neutrální pár; B&H nedává smysl).
- **C:** trhy s fills bez settlementu (fills do 30 min před koncem okna) — kontrola výběru.

## 4. Pravidla verdiktu (`verdict.py`)
1. `INVALID_RUN`: n_A ≠ n_B, |PnL_A − PnL_B| > 1e-6·n, nevyřešený settlement, duplicitní řádky, nebo prodeje/realized u instant strategie.
2. `NEPRŮKAZNÉ`: n < 300.
3. `PROŠLO_HORNÍ_MEZ` (`instant_pair`) / `PROŠLO`: PnL > 0 a PnL_H1 > 0 a PnL_H2 > 0.
4. jinak `NEPROŠLO`.
5. Stres se do verdiktu nezapočítává (README ho předem nestanovil), ale každý záporný stres se uvede jako omezení.

## 5. Co verdikt neznamená
- Ani `PROŠLO_HORNÍ_MEZ` neopravňuje k nasazení, LIVE ani k tvrzení o ziskovosti. Další krok by byl jen návrh
  realističtějšího měření (latence, hloubka knihy) a oponentura ChatGPT.
- `instant_pair_confirmed` (hlavní realistické měřítko, registr ř. 200–201) se vyhodnotí nejdříve 2026-12-07 21:05Z a
  při současném tempu (~20 trhů) bude NEPRŮKAZNÉ.
- N rodiny autopilotu +0 (měření mimo autopilot, registr ř. 199). DSR se nepočítá: PnL arbitráže je podmíněně deterministický
  při plnění; riziko je v plnění, ne v rozptylu výnosů.

## 6. Spuštění (nejdříve 2026-12-03 12:06Z, tj. autopilot běh ≥ 15:05Z)
Spustit tři dotazy z `eval.sql` beze změny, výstupy uložit jako `A.json`, `B.json`, `C.json` do `run_20261203/`,
`python3 verdict.py A.json B.json C.json > run_20261203/verdict.json`, zapsat `RESULTS.md`, TEST_LOG, registr, předat ChatGPT.

## 7. DODATEK 1 (2026-12-03 ~07:50Z, před koncem okna)
Po review ChatGPT (PR #86, komentář 7370983080) platí pro spuštění `eval_d1.sql` + `verdict_d1.py` — viz `DODATEK_1.md`.
Soubory v1 výše zůstávají beze změny jako záznam; kritérium README se nemění.
