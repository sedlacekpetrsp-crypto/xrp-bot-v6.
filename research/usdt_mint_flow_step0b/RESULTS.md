# USDT_MINT_FLOW_1D krok 0b — VÝSLEDEK: **DATA_BLOCKED (Ethereum)**, N +0 (482)

Protokol `PROTOCOL_STEP0B.md` FROZEN `f9a39db` (pozn.: v hlavičce protokolu je překlep „~16:40 UTC“ — skutečný čas zmrazení je
čas commitu `f9a39db` = 2026-12-22 15:10 UTC, před stažením dat), DODATEK 1 `576723e` (jen získání dat ETH).

| Pokus | Actions | Commit → výsledek | Ethereum | Tron | Verdikt |
|---|---|---|---|---|---|
| 1 | 51091938343 | `1086dbb` → `9c7c36b` (`run_attempt1/`) | veřejné RPC: getLogs odmítnut i pro 781 bloků | ✅ 14 517 událostí (13 199 + 277 převodů T, 1 318 DBF), SHA `f797b86d…` | DATA_BLOCKED |
| 2 | 51096585387 | `9e284ed` → `run/` | Blockscout HTTP 403; publicnode 403, llamarpc 525, drpc 400, 1rpc ≤ 50 bloků | znovupoužit (SHA OK) | DATA_BLOCKED |

- `eth_call`/`eth_getBlockByNumber` fungují (owner `0xc6cd…a828`, bloky 6 988 494 … 26 531 391), blokované je jen hromadné
  `eth_getLogs` z IP GitHub Actions. Tron owner `TBPxhVAsuzoFnKyXtc1o2UySEydPHgATto` + treasury `TKHuVq1o…6fQgFs`.
- **Signál, epizody, ρ ani výnos nespočítány** (analýza při blokovaném řetězci neběží). Tron sám signál netvoří (chybějící
  řetězec ≠ 0, §1/§5) ⇒ žádná náhradní „Tron-only“ varianta (byla by to nová hypotéza, ne oprava).
- Dvě selhání stejného typu ⇒ dle §6 úlohy žádné další opakování s jinými veřejnými endpointy; nic se neobchází (žádné
  falšování User-Agent, žádné placené API).

**Stav hypotézy: POZASTAVENO na datech (DATA_BLOCKED 0b ETH), ne NO-GO.** Obnovit lze jen se zdrojem ETH logů bez placení,
např. bezplatný klíč Etherscan API uložený vlastníkem jako Actions secret (rozhodnutí vlastníka), nebo jiný doložený
bezklíčový zdroj. Pak stačí nový RUN_REQUEST (Tron i DefiLlama se znovupoužijí, protokol beze změny).
