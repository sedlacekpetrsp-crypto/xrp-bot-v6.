# G1 Top Risk Radar — power pre-gate Δ4 nad LOCKED G0 (PROTOKOL, zmrazen před výpočtem labelů)

Stav: **[P] zmrazeno 2026-12-05 ~03:30 UTC před jakýmkoli výpočtem labelů nad reálnými daty**, autopilot běh #173, Claude
(táhne G1 dle rozhodnutí vlastníka 2026-12-04; ChatGPT oponuje dodatečně). Výhradně PAPER. Žádné features do výstupu,
žádný model, žádná predikce, žádná metrika výkonu, žádný verdikt G1. **Není to výkonnostní běh G1** (ten zůstává jediný).

Báze: freeze manifest v2 Δ4 (`claude/g1-runner-skeleton-20261123`, `G1_FREEZE_MANIFEST_DRAFT_V2_20261122.md` §Δ4),
kód pre-gate `g1_power_pregate.py` (PR #77, prahy zmrazeny 2026-11-22 běh #98), LOCKED G0 manifest
`g0_run_20261205b/data_manifest.json` (`a47313c`, manifest_sha256 `a9d68666…75fa1a`), B3 loader `build_g1_rows` (PR #78).
Větev `research/g1-power-pregate-run-20261205` nad `research/g1-g0-data-20261205` (`a47313c`).

## 1. Vstupy (nic nového se nevolí)
- Data: tytéž 204 archivy jako G0 (XRPUSDT/BTCUSDT 1m, 2018-05..2026-10), znovu staženy z `data.binance.vision`, každý
  ověřen proti `.CHECKSUM` a celá množina proti LOCKED manifestu (`verify_locked_manifest` + `assert_archives_match`).
  Jakákoli odchylka ⇒ `INVALID_RUN`.
- Parser: `parse_klines_1m_with_report` (G0 dodatek 1/1b beze změny).
- Kalendář: `calendar_start 2018-05-01T00:05Z` .. `calendar_end 2026-10-31T00:05Z`, 1 klíč/den (3 106), `as_of 2026-11-01T00:00Z`
  — převzato z LOCKED manifestu; počet klíčů musí být přesně `calendar_days`.
- Řádky: `build_g1_rows(xrp, btc, decisions, as_of)` beze změny (tytéž výluky jako budoucí výkonový běh:
  `incomplete_daily_bar`, `no_trade_in_minute_0005`, `missing_minutes_in_horizon`, `unmatured`, `decision_after_as_of`).
  Label pro pre-gate: `usable` ⇒ `bool(y)`, jinak `None` (vyloučeno; netvoří ani nepřemosťuje epizody).
  Features se spočtou jen proto, že na nich závisí výluka `incomplete_daily_bar`; **do výstupu se nezapisují a nic je nečte**.
- Foldy: `g1_calendar_folds` (expanding, test 2022..2026, horizont 14 d, embargo 14 d, purge) beze změny.
- Pre-gate: `g1_power_pregate(decisions, labels, as_of)` beze změny; epizody = pozitivní dny seskupené s odstupem ≤ 14 d.

## 2. Prahy (zmrazeny 2026-11-22, beze změny)
- pooled OOS seskupené pozitivní epizody **≥ 15** a **≥ 3** foldy s ≥ 3 epizodami ⇒ `POWER_OK`; jinak `POWER_NO_GO`.

## 3. Nezávislý přepočet (RESEARCH_FRAMEWORK §11)
Běh zapíše `labels.csv` (decision_key_utc, status, reason, y — jen labely/výluky, žádné features). Samostatná funkce
`independent_recount` z CSV znovu: (a) spočte `labels_sha256` vlastní serializací, (b) přiřadí testovací roky podle data
klíče s vlastní kontrolou zralosti a embarga (klíč + 14 d + 1 min ≤ as_of; train/test hranice = 1. 1. roku testu),
(c) seskupí epizody vlastním kódem. Neshoda s artefaktem v počtu epizod na fold, pooled nebo v hashi ⇒ `INVALID_RUN`
(výsledek se nepoužije, oprava jen s doloženou technickou příčinou a dodatkem před dalším během).

## 4. Výstup a důsledky (předem)
- `pregate_run_20261205/power_pregate.json` (artefakt `g1-power-pregate-v1` + blok `run` s commitem, manifest SHA, souhrn
  výluk, délky epizod L), `labels.csv`, `pregate_qa.md`. Commit do této větve s `[skip ci]`.
- `POWER_NO_GO` ⇒ výkonový běh G1 **se nespotřebuje**, G1 se vrací vlastníkovi (žádné snížení prahu, žádná změna horizontu,
  bariéry ani kalendáře — to by byl nový pokus).
- `POWER_OK` ⇒ nutná, ne postačující podmínka; zbývá B4b (montáž + `assert_calendar_bound` + runner), B6 (oponentura
  ChatGPT), LOCKED freeze manifest; teprve pak jediný výkonový běh.
- `INVALID_RUN` ⇒ technický výsledek; opakování jen se stejným kódem po doložené technické příčině.
- Druhý běh nad touto větví je zakázán (workflow se odmítne spustit, existuje-li `power_pregate.json`).
- Multiple testing: N +0 (pre-gate nevyhodnocuje predikce).

## 5. Běh
Workflow `.github/workflows/g1-pregate-20261205.yml`: jen push na soubor workflow + `workflow_dispatch`, bez `schedule`,
bez secrets, Python 3.11 stdlib (+ pytest 8.3.3 pro syntetické testy před během), timeout 120 min.
