# ETH_FEE_RELIEF_V1 — krok 0: **POWER_NO-GO** (2026-12-17)

Výhradně PAPER. Protokol FROZEN `1a85723` + DODATEK 1 `684ba0c` (jen implementace). Actions 50092751272, výstup `8c253c6`
(`run/step0.json`, `run/hourly_fee.csv.gz` SHA-256 `bd04918e9e0cddbe5b43a34c7801a9546f5fcd9996cf2b3a845464968237be58`). **Výnosy nepočítány.** N +0 (472).

| | Hodnota |
|---|---|
| Bloky | 15 537 394 … 26 531 057 (10 736 bloků délky 1024; vše z `eth.drpc.org`) |
| Křížová kontrola | 108 vzorků z `cloudflare-eth.com`, **0 neshod** |
| Hodiny | 36 868 / 36 901 platných (99,91 % ≥ 95 %); nejednoznačné bloky vyřazeny 264 132 (≈ 2,4 %) |
| Binance Vision ETHUSDT 1h | 51 měsíců, CHECKSUM 0 neshod |
| **Spouštěč (zpoždění 15 min)** | **N_eff 17** (vývoj 3, holdout 14; 2024: 3, 2025: 8, 2026: 6) |
| info: zpoždění 0 | N_eff 13 (3 / 10) |
| kontrola: jen ETH 4 h ≤ −2 % | N_eff 473 (222 / 251) |

**Verdikt dle §5: POWER_NO-GO** — 17 ≪ 300 (holdout 14 < 75). Backtest se nespouští, prahy (3× / 1,5× / −2 %) se neuvolňují.
Data P3 obstála (bezplatný zdroj, bit-shoda), selhal P1: kombinace „špička poplatku a odeznění během 1 h“ s propadem ETH je vzácná
(0 případů 2022–2023, před EIP-4844). Kontrola bez poplatkové podmínky = obyčejná reverze, ta je v registru zamítnutá rodina.

Endpointy: publicnode vyžaduje token pro archivní dotazy, llamarpc HTTP 525, cloudflare max. rozsah 10 ⇒ pro budoucí použití
spolehlivý jen `eth.drpc.org` (429 při zátěži, s opakováním OK).
