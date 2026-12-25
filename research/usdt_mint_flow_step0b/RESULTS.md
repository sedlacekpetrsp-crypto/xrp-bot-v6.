# USDT_MINT_FLOW_1D krok 0b — VÝSLEDEK POKUSU 3: **INVALID_RUN (formálně, §5)**; popisně **POWER_NO-GO** (holdout 71 < 75), N +0 (485)

Protokol FROZEN `f9a39db`, DODATEK 1 `576723e`, **DODATEK 2 `efc0b8a`** (ETH ze stavu v hraničních blocích přes archivní `eth_call`),
RUN_REQUEST `f398502` → Actions **51714845990** (success) → výsledek `0ed1b87` (`run/`). Zapsáno autopilot běh #293, 2026-12-25 ~08:15 UTC.

| Veličina | audit (`step0b.json`) | recount (`recount.json`) | shoda |
|---|---|---|---|
| platné dny / pokrytí | 2 526 / 100 % | 2 526 | ✅ přesně |
| TRUE dny (vývoj/holdout) | 632 (515/117) | 632 | ✅ |
| epizody celkem / vývoj / **holdout** | **308** / 237 / **71** | 308 / – / 71 | ✅ |
| n_rho | 2 526 | 2 526 | ✅ |
| ρ_s(x, r1) | 0,087144067 | 0,087142631 | ❌ Δ 1,4e-6 > 1e-9 |
| ρ_s(x, r7) | 0,232949417 | 0,232949313 | ❌ Δ 1,0e-7 |

- **Pravidlo §5 (doslova):** nesoulad v ρ na 1e-9 ⇒ **INVALID_RUN**. Zapisuje se tak, bez úpravy tolerance a bez opravy frozen kódu.
- **Diagnostika příčiny (post-hoc, `diag/rho_mismatch.py`, výstup `diag/rho_mismatch.txt`; mimo frozen kód):** obě implementace
  čtou totožná data (SHA OK). `audit.py` převádí každý řetězec zvlášť na float (`ΔC_ETH/1e6 + ΔC_TRON/1e6`), `recount.py` sčítá
  celá čísla a dělí až pak (`(ΔC_ETH+ΔC_TRON)/1e6`). Ve 362 dnech se x liší o ≤ 2,4e-7 USDT (zaokrouhlení float), čímž se rozpadne
  1 skupina shodných nenulových hodnot (86 vs 85 skupin shod) ⇒ jiné průměrné pořadí ⇒ ρ ±1e-6. Skript reprodukuje **přesně obě**
  hodnoty ρ z obou souborů. Nejde o rozdíl v datech, mapě ani logice signálu; je to vada tolerance/agregace v přepočtu.
- **Dopad na rozhodnutí:** pravidla 1–3 v pořadí §5 závisí jen na počtech, které se shodují přesně. DATA_BLOCKED ne (pokrytí
  100 %, n_rho 100 %), MAPPING_SUSPECT ne (měsíční corr ETH+Tron 0,921 ≥ 0,80; ETH 0,950, Tron 0,870; rel. chyba ETH +20 %,
  Tron −28 %), **POWER_NO-GO ano: holdout 71 < 75** (celkem 308 ≥ 300). ρ (bod 4) by se uplatnil až potom a je |ρ| ≤ 0,23 < 0,5
  v obou výpočtech. ⇒ Žádná varianta výpočtu nevede na GO_PERF_PROTOCOL.
- Popisně: ACF(1) TRUE 0,350; délky TRUE úseků Ø 2,05, max 10 (1/2/3/4+: 171/56/38/43); podíl x = 0 10,8 %; Jaccard vs krok 0
  (ne-PIT DefiLlama) 0,257; percentil 70 ⇒ 359/87 epizod, percentil 90 ⇒ 193/34 (jen popis, **ne** ladění — §5 bod 3 zakazuje).
- **Oponentura ChatGPT GPT-ARCHIVE-PIT-20261225-R1** (owner() z `latest` ≠ PIT): bez vlivu na tento závěr — i formálně platný
  běh by skončil POWER_NO-GO; výkonnostní protokol se nezmrazuje.

**Stav hypotézy: UZAVŘENO — USDT_MINT_FLOW_1D krok 0b, formálně INVALID_RUN (ρ recount 1e-6), věcně POWER_NO-GO (holdout 71 < 75).**
N +0 (485). Bez pokusu 4: opakování jen kvůli toleranci ρ by nezměnilo shodné počty, a tedy ani bránu síly (§6 úlohy: neopakovat
bez změny relevantních dat/metodiky). Bez ladění percentilu, okna, finality ani holdoutu. Znovuotevřít jen s novou doloženou
informací (nová hypotéza přes P1–P5). Poučení pro budoucí recounty: srovnávat ρ s tolerancí odpovídající float agregaci
(např. 1e-5) nebo v obou implementacích sčítat celá čísla před převodem — zapsat do dalšího protokolu **předem**.

---

## Předchozí pokusy 1–2 (beze změny)

### Pokusy 1–2: DATA_BLOCKED (Ethereum), N +0 (482)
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
