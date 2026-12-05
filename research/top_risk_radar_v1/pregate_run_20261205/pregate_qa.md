# G1 power pre-gate Δ4 — POWER_OK

Run `g1-pregate-run-v1`, code `96873a0d52f36d237d404a3d8d421eb8ca0c9055`, G0 manifest `a9d68666b4699c7136b67b1b4b62ee52a0423d774562ac0298d0a6988375fa1a`.

Pooled OOS grouped positive episodes: **21** (threshold ≥ 15); evaluable folds: **3** (threshold ≥ 3 folds with ≥ 3 episodes).
Reasons: none.

| test year | test rows | evaluated | excluded label | unmatured | episodes | evaluable |
|---|---:|---:|---:|---:|---:|---|
| 2022 | 365 | 365 | 0 | 0 | 7 | True |
| 2023 | 365 | 351 | 14 | 0 | 2 | False |
| 2024 | 366 | 366 | 0 | 0 | 7 | True |
| 2025 | 365 | 365 | 0 | 0 | 4 | True |
| 2026 | 290 | 290 | 0 | 14 | 2 | False |

All calendar rows 3106: usable 2739, positive days 466, excluded {"decision_after_as_of": 0, "incomplete_daily_bar": 34, "missing_minutes_in_horizon": 319, "no_trade_in_minute_0005": 0, "unmatured": 14}.
OOS episode length L (positive days): {"max": 45, "mean": 11.429, "median": 11, "min": 1, "n": 21}.
Independent recount: MATCH; labels_sha256 `4fe2355749d059abddce14a6822ec0f385ba23667eef002876246f6eb9cd88b1`.

POWER_OK is necessary, not sufficient (B4b, B6, LOCKED freeze manifest remain). No model, no prediction, no metric. PAPER research only.
