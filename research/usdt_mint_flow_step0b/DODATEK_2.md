# Krok 0b — DODATEK 2 (jen získání dat Ethereum: STAV místo událostí; definice, signál a brány beze změny)

Datum: 2026-12-25 ~04:40 UTC, autopilot běh #292 (Claude). Výhradně PAPER, N +0 (485).

## Důvod
Pokusy 1–2 (Actions 51091938343, 51096585387; `run_attempt1/`, `run_attempt2/`) skončily DATA_BLOCKED (ETH): hromadné
`eth_getLogs` a Blockscout z IP GitHub Actions odmítnuty. Podle §6 úlohy se stejný typ přístupu **neopakuje** (žádné další
endpointy pro getLogs). **P3 probe vlna 3** (větev `research/p3-host-probe-20261224`, kód `94ce802`, Actions **51714227583**,
`probe_result_wave3.json`) ověřila jiný typ přístupu: **archivní `eth_call` v historickém bloku** (7 000 000, 2019-01) bez klíče
odpovídá na 4 endpointech (`eth.drpc.org`, `eth-mainnet.public.blastapi.io`, `eth-pokt.nodies.app`, `cloudflare-eth.com`) se
shodnou hodnotou `totalSupply` i `balanceOf(Treasury)` na všech, latence ≈ 70–330 ms/volání. Jedna hodnota zásoby v jednom bloku
2019 nic neříká o signálu ⇒ dodatek nevzniká se znalostí výsledku. Signál, epizody ani ρ dosud nebyly spočítány (Tron stažen
v pokusu 1, analýza bez ETH neběžela).

## Změna (jen §3 Data, Ethereum)
1. Pro každou hranici `b(x) = x 00:00 UTC − 30 min`, x = 2019-01-01 … 2026-12-01, se najde **B(x) = poslední blok s timestamp < b(x)**
   (k-ární hledání přes `eth_getBlockByNumber`; kontrola `ts(B) < b(x) ≤ ts(B+1)` uložena, jinak DATA_BLOCKED).
2. V bloku B(x) archivní `eth_call` na kontrakt USDT: `totalSupply()` a `balanceOf(a)` pro každé a ∈ T_ETH (mapa §2 beze změny:
   Tether Treasury + aktuální `owner()` čtený v `latest`). Oběh `C(x) = totalSupply − Σ balanceOf(T)`.
3. **ΔC_ETH(x) = C(x+1) − C(x)** = čistý tok v okně finality `[b(x), b(x+1))` — přesně okno §3. Chybějící hranice ⇒ den chybí
   (nikdy 0); nedotažená hranice po všech endpointech ⇒ celý řetězec DATA_BLOCKED (§3 beze změny).
4. Uloženo `run/state_eth.json.gz` (blok, ts, ts(B+1), totalSupply, zůstatky; SHA-256 v `run/sources.json`, `source: archive_state`).
   Předchozí výstup `run/` přesunut beze změny do `run_attempt2/` (nic se nemaže). Tron se znovupoužije z `run_attempt1/` (SHA).
5. `recount.py` počítá ETH nezávisle ze stejného stavového souboru (`state_flows`, bez numpy, bez importu `audit.py`).

## Ekvivalence a rozdíly vůči §1 (doloženo testy)
- Stavový rozdíl = Σ Transfer(T→mimo T) − Σ Transfer(mimo T→T) − Σ DBF(mimo T) + mint/burn mimo T — identita §1 (test
  `test_state_equals_events_random`, 3 000 náhodných událostí vč. mint/burn/DBF, shoda na 1e-6).
- Výhoda: USDT na ETH emituje `Issue` **bez** události Transfer; stav zachytí emisi na adresu mimo T (např. historický `owner`
  odlišný od dnešního) v okamžiku emise, jak §1 předepisuje („mint přímo na adresu mimo T“). Událostní implementace by ji viděla
  až při převodu ven. Brána mapy §5.2 (korelace s DefiLlama ≥ 0,80) beze změny a zůstává pojistkou proti neúplné mapě T.
- Ztráta (jen popisná): pro ETH není k dispozici top-10 protistran T (vyžaduje události) ⇒ uvede se jen pro Tron.
- Signál §4, rozhodovací pravidlo §5 (pořadí, prahy 300/75, ρ < 0,5, pokrytí 90 %, n_rho 0,9, mapa 0,80) a nezávislý přepočet
  **beze změny**. Selže-li i archivní stav ⇒ DATA_BLOCKED, zapsat, neobcházet placeným API ani klíčem; pak hypotéza zůstává
  POZASTAVENA bez dalších pokusů o přístup.

## Hashe před dodatkem (FROZEN `576723e`)
```
885a5a23b87d9c6cafd3beffb16d57cab24c3166107048be0b703a65b3b04bfb  research/usdt_mint_flow_step0b/PROTOCOL_STEP0B.md
c673baad33e123da04ce3e7fdd5757c844c46a66b9c8e0d7bee9300128d2f0f7  research/usdt_mint_flow_step0b/DODATEK_1.md
47693f6120d3981871ebc23c8e7d4fad35785dd5c0fcba756c36dfdc3d9ec418  research/usdt_mint_flow_step0b/audit.py
a3acb205b0f31a10b39026ab226a3ecadca273e8aeeb532c0c3b46f4be70d494  research/usdt_mint_flow_step0b/recount.py
0fc0dafeecf2f6135b08044b051d49e59a6d85b6c44d67cd3c4e3b844b700924  tests/test_usdt_mint_flow_step0b.py
b9137346dca30307d348a9b5d847fc19c76d068990fe496d9c5fe317d2545309  .github/workflows/usdt-mint-flow-step0b.yml
```
Testy: +5 (ekvivalence stav = události, chybějící hranice, k-ární hledání, recount stavu, fake řetězec) ⇒ 21 passed.
