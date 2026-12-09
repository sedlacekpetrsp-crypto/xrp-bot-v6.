# SODAX/XRPL discovery — krok 1 (issue #99) — PROTOKOL

Zmrazeno: 2026-12-08 ~23:20 UTC, autopilot běh #196, PŘED prvním stažením. Autor: Claude. Výhradně PAPER / read-only.

## 1. Účel (jen discovery, žádná metrika ani signál)
Ověřit, co veřejná SODAX API skutečně vracejí, aby šlo v kroku 2 zmrazit definice metrik (dialog 0509, blokery B2, B5).
Tento krok **nehodnotí** žádnou změnu, žádný práh, žádnou obchodní hypotézu (N +0) a nespouští žádné upozornění.

## 2. Zdroje (jen veřejné GET bez autentizace, bez tajných hodnot)
Pevný seznam URL (`fetch_discovery.py`, konstanta `TARGETS`); nic jiného se nestahuje:
1. `https://api.sodax.com/v1/be/docs-json` — OpenAPI backendu (zdroj schématu volume feedu).
2. `https://api.sodax.com/v1/be/solver/volume/stats`
3. `https://api.sodax.com/v1/be/solver/volume` — 1 stránka (bez kurzoru, bez filtrů).
4. `https://api.sodax.com/v1/swaps/docs-json` — kandidát OpenAPI swap API (URL neověřená; 404 je platný výsledek „neexistuje“).
Žádné odhadování chain key pro `/tokens/:chainKey` — správný klíč se zjistí z OpenAPI/odpovědí a použije se až v kroku 2.

## 3. Provedení
- GitHub Actions `sodax-discovery.yml`, spuštění pushem souboru `RUN_REQUEST` do větve `research/sodax-discovery-20261208` (dispatch vyžaduje workflow na `main`, kam se nezapisuje).
- Timeout 20 s/URL, max 8 MB/odpověď, 1 pokus/URL (bez opakování), User-Agent identifikuje výzkumný skript.
- Uloží: surové tělo, `meta.json` (URL, HTTP status, content-type, bajty, SHA-256, UTC čas), `summary.json` (seznam cest OpenAPI; klíče a typy první položky volume feedu; klíče stats).
- Bez Renderu, bez DB, bez produkce, bez objednávek.

## 4. Vyhodnocení kroku 1 (předem)
- `OK` = (1) i (3) vrátí HTTP 200 s validním JSON. Pak se z OpenAPI/první položky zapíše, zda feed nese zdrojový/cílový řetězec, token, částku a poplatek odděleně (B2: ANO/NE/NEJASNÉ — neodhaduje se).
- `PARTIAL` = jen některé z (1)/(3) OK. `FAILED` = žádné. Opakování jen jednou a jen při síťové chybě/5xx; jiný výsledek se nepřepisuje.
- Výsledek do `RESULTS.md`, dialogu a komentáře #99. B3 (XRPL adresa) a B4 (Robinhood) tento krok neřeší.

## 5. DODATEK 1b (zapsán 2026-12-08 po kroku 1, PŘED 2. stažením; krok 1 se nepřepisuje)
Krok 1 (run 48183199803, `8da49b0`) = OK. Feed `/solver/volume` nenese poplatek ani src/dst řetězec ⇒ k ověření B2/B3 je potřeba:
- parametry (query/path) operací `/solver/volume`, `/intent/{intentHash}`, `/partners/volume/tokens`, `/partners/volume/series`, `/partners/volume/total` z již stažené OpenAPI (znovu staženo, SHA-256 se porovná s krokem 1),
- konfigurace bez parametrů: `/v1/be/config/spoke/chains`, `/v1/be/v2/config/spoke/all-chains-configs`, `/v1/be/config/hub/assets`, `/v1/be/v2/config/swap/tokens`, `/v1/be/v2/config/relay/chain-id-map`.
Výstup do logu: jen položky, jejichž JSON obsahuje „xrp“ (bez ohledu na velikost písmen), + seznam klíčů nejvyšší úrovně. Stejné limity jako §3. Žádné hodnocení, žádný práh. Výsledek doplní `RESULTS.md`.

## 6. DODATEK 1c (zapsán po 1b, PŘED 3. stažením)
1b (run 48183532762, `20a6ef3`): OpenAPI shodná s krokem 1; spoke klíč `xrp` existuje; výpis XRP položek `/config/hub/assets` se do logu nevešel (ořez 120 kB, artefakt z tohoto prostředí nestáhnutelný). 1c stáhne jen `/v1/be/config/hub/assets` a `/v1/swaps/tokens/xrp` (cesta `/swaps/tokens/{chainKey}` z OpenAPI swap, klíč `xrp` z 1b) a do logu vypíše jen XRP položky (stejná funkce `xrp_items`), max 30 kB. Poslední discovery stažení v tomto běhu; pak RESULTS.md.

## 7. DODATEK 1d (zapsán 2026-12-09 ~03:15Z, běh #197, PŘED 4. stažením; kroky 1–1c se nepřepisují)
1c (run 48183778106, `4bd7acc`): `xrp_items` u `/config/hub/assets` vrátil celý dokument (klíč nejvyšší úrovně `xrp`) ⇒ ořez 30 kB, XRP položka nevypsána. Struktura ověřena z logu: `{chainKey: {spokeAddress: {asset, decimal, vault, symbol, name}}}` (`asset` = hub asset na Sonicu, chainId 146).
1d (`fetch_1d.py`, max 7 veřejných GET, stejné limity jako §3):
1. `/v1/be/config/hub/assets` ⇒ vypsat jen řádky `chainKey, spoke, asset, vault, decimal, symbol, name`, kde `chainKey == "xrp"` NEBO `symbol` obsahuje „xrp“ (bez ohledu na velikost písmen).
2. `/v1/swaps/tokens/xrp` ⇒ počet položek + kompaktní pole (`symbol, address, hubAsset, vault, decimals, chainKey`, jen přítomná) pro položky se `symbol` obsahujícím „xrp“.
3. **Pravidlo výběru hub adresy XRP (předem):** množina `asset` z řádků bodu 1 s `chainKey == "xrp"` a `symbol` přesně „XRP“ (case-insensitive). Pokud není právě 1 adresa ⇒ `HUB_XRP_AMBIGUOUS`, body 4–5 se nestahují (výsledek = neprůkazné, nic se neodhaduje).
4. `/v1/be/solver/volume?outputToken=<hub>&limit=100` a `?inputToken=<hub>&limit=100` ⇒ n položek, min/max `timestamp`, `hasMore`/cursor přítomen, první 3 položky celé.
5. `/v1/be/partners/volume/series?token=<hub>&interval=1d&from=1794182400&to=1796774400` (2026-11-09 00:00Z – 2026-12-09 00:00Z, pevně) ⇒ celé tělo (ořez 12 kB).
Výstup jen do logu (`RESULT_1D`, max 30 kB). Žádná metrika, práh ani signál; nic se neladí. Další krok 2 (zmrazená definice metrik) až po vyhodnocení 1d v `RESULTS.md`.
