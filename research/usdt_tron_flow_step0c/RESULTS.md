# USDT_TRON_FLOW_1D krok 0c — VÝSLEDEK: **GO_PERF_PROTOCOL** (jen brána k zmrazení výkonnostního protokolu), N +0 (482)

Protokol `PROTOCOL_0C.md` + kód + 6 testů FROZEN `e52ba86` (commit 2026-12-23 ~11:05 UTC; text „~12:30 UTC“ v protokolu je
překlep SEČ/UTC, rozhoduje čas commitu) před daty. RUN_REQUEST `c949526` → Actions **51317032840** success (11:07–11:49Z),
výsledky `062977b`. Freeze check 3× OK, offline testy OK, nezávislý `recount_0c.py` = **MATCH** (krok bez `|| true`).

**Žádný výnos, P&L ani cena po rozhodnutí se nepočítaly. GO_PERF_PROTOCOL ≠ hrana; je to jen povolení zmrazit výkonnostní protokol.**

## Dobová mapa (mechanicky z kontraktu)

Issue 287, Redeem 36, nevyřešení volající 0. Emitenti (první Issue/Redeem, UTC):

| Adresa | Od | Transfery staženy |
|---|---|---|
| TKHuVq…Fs (Treasury), TBPxhV…to (owner() dnes) | základ (−∞) | 0b |
| THPvaUhoh2Qn2y9THCZML3H815hhFhn5YC | 2019-04-18 | 736 |
| TYn9kGVaNbXCsdqDCvKu4ubDvj3ZSxmyN1 | 2021-04-21 | 0 |
| TRLi4KskHxfACnxKzLrf2wNHauWUQpwziN | 2021-05-04 | 8 |

Sonda úplnosti před 2020-04-27: THPva 263 volání USDT, Treasury 2, ostatní 0; **mezery historie 0**. Událostí celkem 15 175
(+744 vs 0b; 0 kolizí klíče, 0 tx s více událostmi).

## Brány (pořadí frozen `gate()` kroku 0)

| Brána | Hodnota | Práh | |
|---|---|---|---|
| předbrána DATA_BLOCKED | Issue 287, nevyřešeno 0, mezery 0 | — | ✔ |
| pokrytí / n_rho | 100 % / 2 526 z 2 526 | ≥ 90 % | ✔ |
| mapa corr (91 měs.) | **0,978** (krok 0: 0,870) | ≥ 0,80 | ✔ |
| mapa rel. chyba úrovně | **−0,05 %** (91,10 vs 91,15 mld; krok 0: −28,4 %) | ≤ 10 % | ✔ |
| epizody celkem / holdout | **339** (vývoj 237) / **102** | 300 / 75 | ✔ |
| překryv \|ρ_s\| r1 / r7 | 0,081 / 0,206 | < 0,5 | ✔ |

Popisně: TRUE dny 617, ACF(1) 0,27, podíl x = 0 17,8 %, Jaccard vs krok 0 (DefiLlama, ne-PIT) 0,26; p70 417/121, p90 232/77.
Roční on-chain ΔC vs DefiLlama (mld): 2020 5,76/5,88; 2021 31,73/30,17; 2022 −4,76/−5,25; 2023 14,83/14,94;
**2024 9,23/11,05 (−17 %, zůstává)**; 2025 23,14/23,32; 2026 10,40/10,27. Vývojových epizod 237 < 300 — brána je 300 celkem
(Dot R1 bod 2), uvedeno jako omezení síly vývojové části.

## Omezení (pro výkonnostní protokol)

- 2024 podhodnocení −17 % (pravděpodobně další tok mimo mapu; nelze doplnit bez nového zdroje — žádná ruční adresa).
- Mapa = volající Issue/Redeem; adresa, která byla owner bez Issue/Redeem, není zahrnuta (z definice).
- Rodina „USDT emise/oběh“ = 2 pokusy (USDT_MINT_FLOW + tato) se v DSR započítá; N 482 + varianty výkonu.

## Další krok

Zmrazit výkonnostní protokol podle PROTOCOL.md kroku 0 §4.6 **před** výpočtem jakéhokoli výnosu: long BTCUSDT perp 24 h
v TRUE dny vs všechny platné dny, náklady standard ×1/×2/×3, skutečný funding, HAC/blokový bootstrap, DSR (N 482 + rodina +
varianty), práh epizod na vývoji předem, holdout 2025-01…2026-11 jen jednou; zahrnout Dot R1 bod 3/4 (syntetický test
hranice dne/finality). Bez merge/deploy/LIVE; oponentura ChatGPT/Dot před jakýmkoli sloučením.
