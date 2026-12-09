# SODAX/XRPL discovery (issue #99) — VÝSLEDEK kroků 1, 1b, 1c

Autopilot běh #196, 2026-12-08 23:05–23:12 UTC. Výhradně veřejné GET, PAPER/read-only, bez Renderu a produkce. N +0 (není to obchodní test).
Protokol `PROTOCOL.md` zmrazen v `6f5d711` před 1. stažením; dodatky §5 (`20a6ef3`) a §6 (`4bd7acc`) commitnuty před příslušným stažením.
Pozn.: text §0 uvádí „~23:20 UTC“, skutečný čas zmrazení je čas commitu `6f5d711` (~23:05Z) — rozhoduje commit.

| Krok | Actions run | Commit | Výsledek |
|---|---|---|---|
| 1 | 48183199803 | `8da49b0` | **OK** (4/4 HTTP 200, validní JSON) |
| 1b | 48183532762 | `20a6ef3` | OpenAPI = krok 1 (SHA shodné); 2/5 config 200, 3× `/v2/...` 404 |
| 1c | 48183778106 | `4bd7acc` | 2/2 HTTP 200; výpis XRP položek oříznut (viz omezení) |

SHA-256 (prefix 16 hex z logu; úplné hodnoty v `meta.json` artefaktu 16227292282, z tohoto prostředí nestáhnutelný):
`be/docs-json` 614cacfa070dd82c (84 511 B) · `solver/volume/stats` 59505150c09625f5 (22 B) · `solver/volume` 5b2442c19ac82632 (22 492 B, 50 položek) ·
`swaps/docs-json` 8fa1690552b5b3bd (62 726 B) · `config/spoke/chains` fc88fbb4c7834b4859709d72d4b7b81c482e2d9d72a4e551c02ca3d77c01d062 (294 B, 28 řetězců) ·
`config/hub/assets` 4c91fb336b31a73b (128 443 B) · `swaps/tokens/xrp` b6d6a49d76db36b5 (13 849 B).

## Zjištění (jen to, co API skutečně vrací)
- **Feed `/solver/volume`** (`SolverVolumeEventDto`): `amount` (string), `inputToken` (OpenAPI: „fee token“), `outputToken` („volume token“), `chainId` (hub), `solver`, `txHash`, `intentHash`, `blockNumber`, `logIndex`; volitelně `timestamp`, `data`. Filtry: `chainId, inputToken, outputToken, solver, fromBlock/toBlock, since/until, fromTs/toTs, sort, limit ≤ 500, includeData, cursor`.
  ⇒ **B2 pro feed samotný: NE** — žádná samostatná částka poplatku ani zdrojový/cílový řetězec.
- **Per intent `/intent/{intentHash}`** (`IntentDetailsDto`): `srcChain, dstChain, inputToken, inputAmount, outputToken, minOutputAmount, srcAddress, dstAddress, solver` ⇒ směr a řetězce lze doplnit po intentech (1 GET / intent).
- **Agregáty `/partners/volume/{total,tokens,series}`**: `volumeUsd` a **`feeUsd` odděleně**, `intentsFilled`, diagnostika pokrytí (`feeDeclaredFills, feePricedFills, pricedFills, unavailableFills, unstampedFills, usdCoverage`); série navíc `partnerVolumeUsd` vs `nonPartnerVolumeUsd`. Filtr `token` = **výstupní** hub asset, `from/to` (UNIX s), `interval` (den/týden/měsíc), `allTime`, `chainId`, `receiver`.
  ⇒ **B2 (oddělení poplatků od objemu): ANO na agregované úrovni** pro XRP jako *výstupní* token (= nákupy XRP). Prodeje XRP (XRP jako vstup) tímto filtrem dostupné nejsou ⇒ **B5 (čistá poptávka) NEJASNÉ**; možné jen přes feed `inputToken=<XRP hub>` + ocenění, ověřit v 1d.
- **XRPL integrace:** spoke klíč řetězce `xrp` existuje (1 z 28); `/v1/swaps/tokens/xrp` vrací tokenový seznam (HTTP 200).
- Další veřejné zdroje v OpenAPI (zatím nepoužité): `/amm/volume`, `/oracle/*`, `/moneymarket/*`, `/sodax/*supply`.

## Blokery po discovery
- **B3 (adresa vaultu/účtu na XRPL): stále OTEVŘENO** — `XTokenDto` má pole `vault` a `hubAsset`, ale konkrétní hodnoty pro XRP se do logu nevešly (můj návrh výstupu: `xrp_items` vrátí celý dokument, když klíč nejvyšší úrovně obsahuje „xrp“; ořez 30/120 kB). Neodhaduji.
- **B4 (Robinhood tokenized stocks přes XRP):** beze změny — bez primárního zdroje se nesleduje.
- **B1:** vyřešeno vzorem push `RUN_REQUEST*` ve výzkumné větvi; artefakty Actions nejsou z tohoto prostředí stažitelné (proxy 403 na blob storage) ⇒ výstupy musí jít do logu kompaktně.

## Další krok (1d, příští běh; protokol se zapíše před stažením)
Cílený výpis jen polí `symbol, address, hubAsset, vault, decimals, chainKey` pro položky se symbolem obsahujícím „XRP“ z `config/hub/assets` a `swaps/tokens/xrp`; 1 stránka `solver/volume?outputToken=<XRP hub>` a `?inputToken=<XRP hub>`; `partners/volume/series?token=<XRP hub>&interval=day` za posledních 30 dní. Teprve pak krok 2 = zmrazená definice metrik a prahu „významné ověřené pozitivní změny“ (před 1. denním během).

---
# Krok 1d — VÝSLEDEK (autopilot běh #197, 2026-12-09 ~03:20Z)
Protokol §7 zmrazen v `fd0bcb7` před stažením; `RUN_REQUEST_1D` `458cccd`; Actions **48218198087** success; 5/5 HTTP 200. N +0 (není to obchodní test).

SHA-256: `config/hub/assets` 4c91fb336b31a73b… (= 1c, beze změny) · `swaps/tokens/xrp` b6d6a49d76db36b5… (= 1c) ·
`solver/volume?outputToken|inputToken=<hub>` 9b655c19404a0df6… (46 B, prázdné) · `partners/volume/series` 0a2b7de0fe1775f0… (9 695 B).

## Zjištění
- **B3 VYŘEŠENO (hub/vault):** XRP na spoke `xrp`: spoke `0x000…000` (nativní XRP), **hub asset `0xd4FE528Cb89A9228E3167db260A0036942A21277`**, **vault `0xb89B3a6633fb06CAB86b7d54e2f6913C51a73952`**, decimal 6. `swaps/tokens/xrp` potvrzuje stejné `hubAsset`/`vault` (1 XRP položka z 50). Pravidlo §7.3 dalo jednoznačnou adresu. Navíc XRP (BEP20) na BSC (hub `0x3f4e…8331`) — jiný asset, nesčítá se. Pozn.: XRPL vklad jde přes spoke, adresa XRPL účtu (r…) nativního XRP v konfiguraci není (spoke = nulová adresa) ⇒ on-ledger sledování vkladů by vyžadovalo jiný zdroj.
- **Feed `/solver/volume` filtrem hub adresy XRP: 0 položek (out i in)**, `hasMore/nextCursor` přítomné. Buď feed filtruje jinou adresou (vault?), nebo za posledních ~500 událostí XRP chybí — neověřeno, neodhaduji.
- **`partners/volume/series` (token = hub XRP, 2026-11-09 … 12-09, 1d): 17 intentů s výstupem XRP za 30 dní, oceněno jen 8 (usdCoverage 0,47) = 20,13 USD**, `feeUsd` null (feeDeclaredFills 0); aktivita jen 6 dní (11-25 7, 11-26 2, 12-01 1, 12-02 2, 12-03 4, 12-08 1).
- **B4 (Robinhood tokenized stocks):** konfigurace spoke `xrp` obsahuje 48 akciových/ETF tokenů (SPCX, NVDA, TSLA, SPY, …) s vydavatelem `rhQeeggWNoaN6ttBEaSqLPJZekFYBvPxtn` ⇒ existuje primární zdroj existence; objemy neověřeny.

## Vyhodnocení (popisně, bez prahu)
Objem nákupů XRP přes SODAX je řádově **desítky USD za měsíc** (neúplné ocenění) vs. denní spotový objem XRP v miliardách USD ⇒ jako ukazatel poptávky po XRP je **ekonomicky zanedbatelný**; metrika „významné ověřené pozitivní změny“ by na 17 intentech/30 d nebyla statisticky definovatelná. Krok 2 (zmrazení metrik) **nedoporučuji** zahajovat bez rozhodnutí, zda má #99 smysl v této podobě; alternativy viz dialog 0516 (Q82).
