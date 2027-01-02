# Krok 0b — DODATEK 1 (jen získání dat Ethereum; analýza a brány beze změny)

Datum: 2026-12-22 ~15:35 UTC, autopilot běh #277. Důvod: pokus 1 (Actions **51091938343**, `1086dbb` → `9c7c36b`, uloženo
v `run_attempt1/`) skončil **DATA_BLOCKED (ETH)**: veřejné RPC odmítly `eth_getLogs` i v rozsahu 781 bloků (poslední chyba
`1rpc.io: limited to 0 - 50 blocks range`; chyby ostatních endpointů původní kód přepisoval). Tron kompletní (14 517 událostí,
z toho 1 318 DestroyedBlackFunds, SHA-256 `f797b86d…15de1`), DefiLlama ETH/Tron staženo. **Signál, epizody ani ρ nebyly
spočítány** (analýza se při blokovaném řetězci nespouští) ⇒ dodatek nevzniká se znalostí výsledku.

Změny (jen §3 Data, Ethereum):
1. Primární zdroj ETH = keyless Etherscan-kompatibilní API Blockscout `eth.blockscout.com/api?module=logs&action=getLogs`
   (stejné filtry: Transfer s topic1 = adresa T, Transfer s topic2 = adresa T, pro každou adresu T zvlášť; DestroyedBlackFunds);
   čas = `timeStamp` bloku v odpovědi. Strop 1 000 logů na dotaz ⇒ při plném výsledku se rozsah dělí (/4), dokud není < 1 000;
   žádný úsek se nepřeskakuje. Záloha = původní veřejné RPC (nyní s logováním chyb všech endpointů).
2. Úplně stažený Tron z pokusu 1 se znovupoužije (ověření SHA-256), aby se neopakovalo 10 min stahování; ETH zdroj se zapíše do
   `run/sources.json` (`source`).
3. PIT mapa, finalita, signál, epizody, brány §5 a nezávislý přepočet **beze změny**. Selže-li i Blockscout ⇒ DATA_BLOCKED
   (zapsat, neobcházet placeným API ani klíčem).

Hashe před dodatkem (FROZEN `f9a39db`):
```
885a5a23b87d9c6cafd3beffb16d57cab24c3166107048be0b703a65b3b04bfb  research/usdt_mint_flow_step0b/PROTOCOL_STEP0B.md
7ec0a6962f0458ea12fe7cba5dbde92452a85d2e0706bb53a4a0bb42792d34fe  research/usdt_mint_flow_step0b/audit.py
a3acb205b0f31a10b39026ab226a3ecadca273e8aeeb532c0c3b46f4be70d494  research/usdt_mint_flow_step0b/recount.py
d91a25674be80c4ce59c1380a5401c311bc60dca1d3acc5b041e79056a977f40  tests/test_usdt_mint_flow_step0b.py
b9137346dca30307d348a9b5d847fc19c76d068990fe496d9c5fe317d2545309  .github/workflows/usdt-mint-flow-step0b.yml
```
Testy: +2 (parse Blockscout, dělení rozsahu bez mezer) ⇒ 16.
