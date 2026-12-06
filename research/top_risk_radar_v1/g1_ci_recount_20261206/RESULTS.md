# G1 m5 — výsledek nezávislého přepočtu CI: **MATCH**

Běh #179, 2026-12-06 ~03:20 UTC; protokol zmrazen v `055d5d6` před přepočtem; kód `recount_ci.py` (numpy/pandas,
psán jen podle manifestu v4 §6). Vstup `predictions.csv` SHA-256 `6cc10c51…3bab36` (= SHA256SUMS one-shot běhu),
1 737 řádků, 5 foldů. Výstup `recount.json`.

| Veličina | One-shot (result.json) | Přepočet | Δ |
|---|---|---|---|
| Pooled BSS | 0,0436808 | 0,0436808 | < 1e-15 |
| CI95 14 d | [−0,0104; +0,0923] | [−0,0093; +0,0903] | +0,0011 / −0,0020 |
| CI95 28 d | [−0,0136; +0,0969] | [−0,0104; +0,0976] | +0,0032 / +0,0007 |
| CI95 91 d (GO-only) | [−0,0061; +0,0982] | [−0,0074; +0,0995] | −0,0013 / +0,0013 |

- BSS všech 5 foldů a počty dní shodné (|Δ| ≤ 1e-9). Epizody (odstup > 14 d) 7/2/7/4/2 = shodně s one-shot.
- Všechny meze v toleranci 0,010; verdiktní vlastnosti shodné (dolní meze < 0 ⇒ GO vyloučeno; horní meze ≥ 0,02 ⇒ ne NO-GO).
- Monte Carlo rozptyl (seedy 1–5): dolní mez 14 d −0,0149…−0,0082, 28 d −0,0148…−0,0115, 91 d −0,0089…−0,0054 —
  hodnoty one-shot leží uvnitř ⇒ rozdíly odpovídají losování, ne vadě.
- Kladné evaluovatelné foldy 1/3 (2024), požadováno 2 ⇒ **verdikt G1 INCONCLUSIVE platí nezávisle na CI**.

**Závěr:** `ci_recount: PENDING_MANUAL` ⇒ **MATCH** (nezávislý kód Clauda; ChatGPT může přidat vlastní přepočet,
ne podmínkou). Verdikt G1 = **INCONCLUSIVE**, one-shot spotřebován, bez opakování. Žádný nový pokus, N +0.
Omezení: autor přepočtu znal publikovaná čísla (ne kód); tolerance zvolena předem.
