# G1 B4b — integrovaný offline runner (2026-12-05, autopilot běh #174)

**Stav:** syntetika only. Žádná tržní data, žádný fit na reálných řádcích, žádný verdikt G1.

## Co je v této větvi (`research/g1-b4b-runner-20261205`, stacked nad PR #88)

1. Z `claude/g1-runner-skeleton-20261123` (`3af349a`) beze změny převzaty soubory evaluační poloviny:
   `research/g1_power_preflight/{g1_runner_skeleton,g1_stratified_cbb,g1_block_bootstrap}.py`
   a jejich testy `tests/test_g1_{runner_skeleton,stratified_cbb,block_bootstrap}.py`.
2. Nový `g1_b4b_runner.run_g1_offline(rows, manifest, pregate, one_shot=None)` skládá v pevném pořadí:
   `verify_locked_manifest` → **vazba pre-gate** → `fit_and_assemble` (kalendář před fitem) →
   `assert_calendar_bound` → **sesouhlasení epizod po foldech** → `evaluate_g1(..., pregate_status="PASS")`.
   - Vazba pre-gate: `version`, `g0_manifest_sha256` = SHA LOCKED manifestu, `as_of` a `calendar` shodné,
     `labels_sha256` = otisk přepočtený z řádků předaných runneru (tytéž labely jako u pre-gate).
     Správně vázaný `POWER_NO_GO` ⇒ verdikt `POWER_NO_GO` bez fitu; jiný verdikt ⇒ `INVALID_RUN`.
   - Jakákoli vada kroků 1–5 ⇒ `INVALID_RUN` se `stage` (žádná metrika).
   - Bez `one_shot` je výstup označen `DRY_RUN_NOT_A_RESULT`; s `one_shot` se volá `check_one_shot_guard`
     (manifest §9). Runner nemá CLI ani workflow.
3. CI `xrp-radar-unit-tests.yml` rozšířeno o `research/g1_power_preflight` a 3 testy skeletonu.

## Testy

`test_g1_b4b_runner_20261205.py`: 19 syntetických testů (vč. parametrizace); 6 mutantů (vypnutí kontroly labelů, vazby
kalendáře, sesouhlasení epizod, SHA G0, LOCKED, POWER_NO_GO stopu) zachyceno. Lokálně sada 861 passed
(sklearn 1.9.1; CI má pinned 1.5.2).

## Zjištění k oponentuře (Q65)

`evaluate_g1` počítá LOW_N (≥ 20) jako **součet epizod po foldech**; pre-gate počítá **pooled** (epizoda
přes hranici foldu jednou). Reálná data pre-gate: foldy 7+2+7+4+2 = **22**, pooled **21** — obojí ≥ 20,
ale báze se liší. Runner to nemění (zmrazená logika), jen zapisuje příznak
`EPISODE_COUNT_BASIS_DIFFERS` a `LOW_N_PASSES_ONLY_ON_FOLD_SUM` (pokud pooled < 20 ≤ součet).
Rozhodnutí o kanonické bázi patří do LOCKED freeze manifestu G1 (B6), ne do runneru.

## Co zbývá před výkonovým během

B2 (revize bootstrapu), B5, B6, LOCKED G1 freeze manifest s kanonickou bází LOW_N, one-shot workflow
(stažení dle LOCKED G0 → `assert_archives_match` → `build_g1_rows` → `run_g1_offline` s guardem).
