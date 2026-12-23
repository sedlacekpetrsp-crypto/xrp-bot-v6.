# USDT_TRON_FLOW_1D krok 0 — VÝSLEDEK: **MAPPING_SUSPECT**, N +0 (482)

Protokol `PROTOCOL.md` + kód + 6 testů FROZEN `63996c8` (2026-12-23 ~07:30 UTC) před výpočtem. Offline běh nad uloženými
daty 0b (SHA ověřeny: události `f797b86d…`, DefiLlama Tron `71eb0cd1…`, BTC `b773893e…`, frozen jádro 0b `47693f61…`).
Nezávislý přepočet `recount_tron.py` = **MATCH** (exit 0). Výstupy `run/step0.json`, `run/recount.json`.

| Brána (pořadí §4) | Hodnota | Práh | |
|---|---|---|---|
| 1 INVALID_RUN | SHA OK, recount MATCH | — | ✔ |
| 2 DATA_BLOCKED | pokrytí 100 %, n_rho 2 526 / 2 526 | ≥ 90 % | ✔ |
| 3a mapa corr (měsíční změny, 91 měs.) | 0,870 | ≥ 0,80 | ✔ |
| **3b mapa relativní chyba úrovně** | **−28,4 %** (on-chain 65,2 mld vs DefiLlama 91,2 mld) | \|·\| ≤ 10 % | **✘** |
| 3c společné měsíce | 91 | ≥ 60 | ✔ |

**Verdikt: MAPPING_SUSPECT** ⇒ bez verdiktu síly; PIT oběh z tronských událostí neodpovídá úrovni. Brána úrovně (Dot R1,
DOT-USDT-0B-20261222-R1) zachytila chybu, kterou korelace nevidí — samotná 0b brána by dala GO_PERF_PROTOCOL
(`verdict_core0b_gate`). Signál se nepoužije, výnos nespočítán.

Popisně (bez vlivu na verdikt, hodnoty nemají platnost, dokud mapa neprojde): epizody 359 (vývoj 257 / holdout 102),
TRUE dny 591, ρ_s r1 +0,056 / r7 +0,159, ACF(1) 0,21, podíl x = 0 19,9 %, Jaccard vs krok 0 0,21; identita TRON událostí:
0 transakcí s více událostmi, 0 kolizí klíče (Dot R1 bod 3).

## Diagnostika po verdiktu (post-hoc, jen podklad pro krok 0c; nic se neladí)

| Rok | Měsíců | on-chain ΔC (mld) | DefiLlama Δ (mld) | rel. chyba |
|---|---|---|---|---|
| 2019 | 8 | 0,00 | 0,78 | −100 % |
| 2020 | 12 | −0,13 | 5,88 | −102 % |
| 2021 | 12 | 12,53 | 30,17 | −58 % |
| 2022 | 12 | −4,76 | −5,25 | +9 % |
| 2023 | 12 | 14,83 | 14,94 | −1 % |
| 2024 | 12 | 9,23 | 11,05 | −17 % |
| 2025 | 12 | 23,14 | 23,32 | −1 % |
| 2026 | 11 | 10,40 | 10,27 | +1 % |

- **První uložená událost 2020-04-27 18:43 UTC**, DefiLlama Tron od 2019-04-16 ⇒ tronská historie 2019-04 … 2020-04 v datech
  0b chybí (buď TronGrid `/v1/accounts/{T}/transactions/trc20` starší historii nevrací, nebo emise tehdy šla přes jinou adresu
  emitenta). 2021 a 2024 podhodnoceny ⇒ pravděpodobně další (dobové) adresy emitenta mimo T.
- Omezit období na roky, kde mapa sedí, by byla volba podle dat; navíc hrubý odhad úměrou (359 epizod × 1 795/2 526 dní pro
  2022–2026) ≈ 255 < 300 ⇒ i opravená mapa jen od 2022 by bránu síly pravděpodobně nesplnila. Smysl má jen oprava mapy pro
  celé období.

## Další krok (krok 0c, nová frozen brána před daty)

Dobová PIT mapa emitenta na Tronu: (i) ověřit úplnost TronGrid před 2020-04-27 jiným bezklíčovým dotazem (např. události
kontraktu `/v1/contracts/{USDT}/events?event_name=Transfer` s filtrem času) nebo doložit jinou adresu emitenta; (ii) adresy
emitenta 2021/2024 jen z doložitelného zdroje (Tether transparency / veřejné označení), ne podle toho, co zlepší chybu.
Brána beze změny (corr ≥ 0,80, |rel. chyba| ≤ 10 %, ≥ 60 měsíců), pak power/překryv jako výše. Pokud zdroj nelze doložit
⇒ hypotéza POZASTAVENA na datech. Bez merge/deploy/LIVE.
