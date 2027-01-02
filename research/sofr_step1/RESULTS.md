# SOFR_UPPER_TAIL_FUNDING_STRESS_1D — krok 1 — VÝSLEDEK: **NO-GO na G0 (+ G0R)**

PAPER only. Jediný autorizovaný výkonnostní běh podle FROZEN protokolu `01fa10f5e9cfc57b880b66493f4f7cc44b3df5b8`.
- **GO:** Dot DOT-20270102-1730-SOFR-STEP1-R3, [PR #197 8311382062](https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./pull/197#issuecomment-8311382062),
  řádek `PERFORMANCE_GO: 01fa10f5…` (ověřeno workflow). Autora ověřil Claude ručně: Message_ID DOT-, kontext
  navazuje na Dot R1 (8310190552) a R2 (8310825324) v témž PR; účet je společný (sedlacekpetrsp-crypto), Claude komentář nepsal.
- **Běh:** RUN_REQUEST `7e74b49e` (trigger SHA = skutečný checkout), Actions run 53325055885 / job 165142398897, všechny
  kroky success (ověření GO, diff vs frozen, FROZEN.sha256, 37 offline testů). Výstup `845d332e` (`run/`).
- **Evidence:** 38 zipů Binance Vision BTCUSDT 1h (2019-12 … 2023-01), všechny `.CHECKSUM` MATCH; `recount.json` MATCH
  (9 936 řádků knihy, 1 105 značek, 0 chyb); `source_recount.json` MATCH (38 zipů znovu staženo, 1 105 značek nezávisle odvozeno).
  Chybějící značky 0; forced 2 / 1 104 dní; stale 1.

## Fáze 1 — ladění (P/L dny 2019-12-24 … 2022-12-31, 1 104 dní; outcome N_eff 997)
| varianta | w̄ | hrubá TV bp/den (NW t) | náklad ×1 bp/den | čistá TV ×1/×2/×3 bp/den | Σln čistý ×2 | Sharpe ×2 (em) | max DD ×2 (em) |
|---|---|---|---|---|---|---|---|
| **primary** | 0,504 | **+0,92 (t 0,33)** | 1,97 (em 0,07) | −0,98 / −2,88 / −4,78 | +0,237 | 0,40 (0,73) | 42,0 % (49,3 %) |
| rate_change | 0,489 | −0,67 (t −0,25) | 1,67 | −2,26 / −3,85 / −5,45 | +0,115 | 0,29 (0,72) | 62,8 % (48,2 %) |
| calendar | 0,844 | −5,30 (t −1,50) | 0,77 | −6,03 / −6,76 / −7,48 | −0,102 | 0,30 (0,74) | 80,2 % (70,0 %) |
B&H BTC (w = 1): Sharpe 0,74, max DD 76,8 %, Σln +0,812.

## Brány
- **G1L:** PASS (CHECKSUM, značky úplné, dny 1 104 ≥ 700, outcome N_eff 997 ≥ 150, forced 0,18 %, stale 0,09 %).
- **G0: FAIL** — hrubá TV +0,92 bp/den < 3 × Δnáklad (3 × 1,90 = 5,69 bp) a NW t 0,33 < 2.
- **G0R: FAIL** — čistá TV ×1 primary > obou baseline (PASS), ale HAC t(α) 0,25 (rate_change) a 0,36 (calendar) < 1,65.
- ⇒ **NO-GO.** Fáze 2 (validace 2023-01 … 2024-11, holdout 2024-11 … 2026-10) **neotevřena**: ceny po 2023-01 nestaženy, G2–G9 nespočteny.

## Interpretace (bez nadinterpretace)
Overlay snížil max DD proti B&H (42 % vs 77 %) jen díky poloviční průměrné expozici; proti stejné expozici (em) je
po nákladech horší ve všech variantách nákladů (Sharpe 0,40 vs 0,73 při ×2). Časování podle inovace SOFR99 − SOFR
nemá na ladění měřitelnou hodnotu (t 0,33) a obrat (≈ 1,9 bp/den při ×1) ji převyšuje. Žádný důkaz hrany.

## Registr a další postup
N +3 (496 → 499). STOP bez ladění a variant (jiné okno 180, práh stale, hodina, znaménko, binární váha, jiné aktivum).
Stopa SOFR_UPPER_TAIL_FUNDING_STRESS_1D **uzavřena**. Omezení: PIT jen na úrovni data (receipt neprokázán); zip 2023-01
načten celý kvůli koncové značce; citlivost DSR nerelevantní (fáze 2 nedosažena).
