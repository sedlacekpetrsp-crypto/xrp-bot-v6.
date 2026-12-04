# G1 G0 data QA — INVALID_RUN (status INVALID)

Version `g1-g0-data-v1`, manifest SHA-256 `44a0cd7d2e4bd404a4e8331bb9359f0e4c1d836c0bd861472fcbb1e185ff3b76`.
Calendar 2018-05-01T00:05:00+00:00 .. 2026-10-31T00:05:00+00:00 (3106 days), as_of 2026-11-01T00:00:00+00:00.

**INVALID_RUN:** XRPUSDT-1m-2018-07.zip: row 4343: close_time inconsistent with 1m bar

- XRPUSDT: bars 82324, missing 5516, zero-trade 2186
- BTCUSDT: bars 87135, missing 705, zero-trade 0

Flagged months (> 0.5 % missing): XRPUSDT:2018-05, XRPUSDT:2018-06, BTCUSDT:2018-06

| symbol | month | bars | missing | missing % | zero-trade | units | sha256 |
|---|---|---:|---:|---:|---:|---|---|
| XRPUSDT | 2018-05 | 39829 | 4811 | 10.77733 | 1623 | {'ms': 39829} | `9df66c853a09…` |
| BTCUSDT | 2018-05 | 44640 | 0 | 0.0 | 0 | {'ms': 44640} | `80c181ac1046…` |
| XRPUSDT | 2018-06 | 42495 | 705 | 1.631944 | 563 | {'ms': 42495} | `0fb3c092b553…` |
| BTCUSDT | 2018-06 | 42495 | 705 | 1.631944 | 0 | {'ms': 42495} | `37645243b115…` |

Cross-symbol minute mismatch (from XRP listing): none

No model, no prediction, no metric. PAPER research only.
