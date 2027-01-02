# RSI(2) pullback BEZ filtru SMA200 — výsledky (protokol `PROTOCOL.md`)

**Verdikt: ZAMÍTNUTO**

| kritérium | splněno |
|---|---|
| 1_validation_sharpe_and_dd_beat_bh_x1 | NE |
| 2_validation_trades_ge_30 | ano |
| 3_validation_x2_pf_gt_1_2_and_net_gt_0 | ano |
| 4_validation_x1_net_without_top3_gt_0 | ano |
| 5_final_x2_net_gt_0_sharpe_and_dd_beat_bh | NE |
| 6_final_x2_net_and_sharpe_beat_with_filter | NE |

Nezávislý přepočet z `trades.csv`: MATCH (18 bloků).

## Koš BTC/ETH 2 × 50 %: bez filtru vs s filtrem vs buy & hold

| období | náklady | BEZ filtru výnos % | Sharpe | max DD % | obch. | PF | S filtrem výnos % | Sharpe | max DD % | obch. | B&H výnos % | B&H Sharpe | B&H DD % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tuning | ×1 | -21.4 | -0.00 | 56.2 | 85 | 0.85 | -0.5 | 0.14 | 34.8 | 31 | 108.4 | 0.80 | 76.9 |
| tuning | ×2 | -28.8 | -0.10 | 58.2 | 85 | 0.79 | -4.0 | 0.09 | 34.9 | 31 | 107.9 | 0.80 | 76.9 |
| tuning | ×3 | -35.4 | -0.19 | 60.0 | 85 | 0.74 | -7.3 | 0.04 | 35.1 | 31 | 107.4 | 0.80 | 76.9 |
| validation | ×1 | 34.4 | 0.75 | 22.6 | 71 | 1.74 | 21.2 | 0.59 | 17.1 | 51 | 321.4 | 1.71 | 34.0 |
| validation | ×2 | 23.8 | 0.57 | 23.3 | 71 | 1.50 | 14.1 | 0.44 | 17.5 | 51 | 320.4 | 1.70 | 34.0 |
| validation | ×3 | 14.0 | 0.40 | 23.9 | 71 | 1.29 | 7.5 | 0.28 | 17.9 | 51 | 319.5 | 1.70 | 34.0 |
| final_test | ×1 | 3.0 | 0.20 | 34.6 | 72 | 1.04 | 15.0 | 0.70 | 5.9 | 27 | -24.9 | -0.04 | 60.0 |
| final_test | ×2 | -5.2 | 0.05 | 35.7 | 72 | 0.93 | 11.5 | 0.56 | 6.0 | 27 | -25.1 | -0.04 | 60.0 |
| final_test | ×3 | -12.7 | -0.10 | 36.7 | 72 | 0.84 | 8.2 | 0.41 | 6.5 | 27 | -25.3 | -0.04 | 60.0 |

## Forward 2026-11-07 .. 2026-12-05 (BTC/ETH/XRP/LTC, popisné, NENÍ kritérium)

Buy & hold průměr: -40.0 %.

| varianta | obchody | výhry | čistý P/L | výnos % |
|---|---|---|---|---|
| no_sma200/x1 | 10 | 2 | -3085.08 | -30.85 |
| no_sma200/x2 | 10 | 2 | -3124.95 | -31.25 |
| with_sma200/x1 | 0 | 0 | 0.00 | 0.00 |
| with_sma200/x2 | 0 | 0 | 0.00 | 0.00 |

Není slepý test (validace této varianty byla známa z PR #13). N +1. Výhradně PAPER výzkum; ani kladný verdikt neznamená ziskovou strategii.
