# G1 m5 — nezávislý přepočet CI jiným kódem (protokol zmrazen PŘED přepočtem)

Autopilot běh #179, 2026-12-06 ~03:15 UTC. Výhradně PAPER, bez tržních dat, bez nového pokusu (N +0): jde o
kontrolu již spotřebovaného one-shot běhu 47581612443 (PR #92), ne o nový test ani ladění.

## Vstup (jediný)
- `research/top_risk_radar_v1/g1_oneshot_run/predictions.csv` @ `research/g1-oneshot-20261205`,
  SHA-256 `6cc10c519cd70e4e6a6a2f9ce061dd77433fcfa059f3fd066d5d2debc23bab36` (= `SHA256SUMS` one-shot běhu).
- Hodnoty k ověření z `result.json` (SHA-256 `fcc05ddc…d3be615`): pooled BSS 0,043680752716; CI95 blok 14 d
  [−0,010409; +0,092292], 28 d [−0,013613; +0,096879], GO-only 91 d [−0,006137; +0,098221]; BSS po foldech.

## Nezávislost
Kód `recount_ci.py` je napsán jen podle textu manifestu v4 §6 (ne podle `g1_block_bootstrap.py`,
`g1_stratified_cbb.py` ani `g1_runner_skeleton.py`, které autor tohoto přepočtu nečetl). Používá jen numpy/pandas.

## Specifikace (manifest v4 §6, vlastní implementace)
- Brier_i = (p − y)²; kandidát = `p_candidate`, reference = `p_reference` (řádkově, reference dle foldu).
  Kontrola: `p_candidate == p_b3`; `p_reference` == sloupec `p_<reference_name>`.
- Pooled BSS = 1 − ΣBrier(kand.)/ΣBrier(ref) přes všechny řádky všech foldů.
- Fold-stratifikovaný párový circular block bootstrap: v každém foldu (řádky seřazené podle `decision_key_utc`) se
  losuje ⌈n/L⌉ startů rovnoměrně z {0..n−1}, bloky délky L kruhově uvnitř foldu, ořez na n; páry (kand., ref.) se
  losují společně; žádný blok přes hranici foldu. Replika = 1 − ΣBrier_k/ΣBrier_r přes všechny foldy.
- 2 000 replik, `numpy.random.default_rng(20261112)`, percentil 2,5/97,5 (numpy `linear`). Bloky 14, 28, 91 d.
- Popisně (bez vlivu na kritérium): rozptyl mezí přes 5 dalších seedů 1–5.

## Kritérium shody (zmrazeno předem)
- Bodové: pooled BSS i BSS každého foldu |Δ| ≤ 1e-9 ⇒ MATCH.
- CI: každá ze 6 mezí |Δ| ≤ 0,010 (Monte Carlo + rozdíly v implementaci losování) **a** shodné verdiktní vlastnosti:
  znaménko dolní meze 14/28/91 vůči 0 a horní mez 14/28 vůči 0,02 ⇒ `MATCH`; jinak `DISCREPANCY` (předat ChatGPT,
  verdikt G1 se znovu neinterpretuje bez rozboru).
- Verdikt G1 (INCONCLUSIVE) je nezávislý na CI, pokud kladných evaluovatelných foldů (≥ 3 epizody) zůstane < ⌈2·3/3⌉ = 2;
  i to se ověří z BSS po foldech.
