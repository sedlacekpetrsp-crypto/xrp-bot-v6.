# MAGMA PAPER – provozní návrh pro #195

Souhlas vlastníka a0deb912, až po kontrolách. Tento text nahrazuje pro
provoz původní offline rozsah kroku 0. Jde o spotová pozorování bez příkazů
a bez změny pozic. Není to simulátor plnění ani důkaz výnosnosti.

Každých 5 min v čase +35 až +70 s proběhne přes společný spot_get
jeden veřejný Binance 24h ticker dotaz. USDT páry po vyloučení V3 a
kontrole čerstvosti se porovnají proti předchozímu vzorku podle lastPrice.
Po startu nebo mezeře první okno jen založí srovnávací ceny.
Nejvýše 12 nejvíce rostoucích párů dostane postupně po jednom dotazu
na 26 svíček. Jde o limit zátěže, nikoli ověřené optimum. První výběr
používá okamžitou cenu po uzávěrce, proto nikdy nedatovat výsledek k end.
Sledovat received, případné výnosy zkoumat až po něm.

Pouze uzavřené svíčky pro watch podle magma_step0. Žádné potvrzení
likvidacemi, bez dat z perpetualů. Chybějící údaje nejsou nulový signál.
Mimo Binance spot, při nedostatečné historii nebo mimo shortlist může
skener růst minout. Selhání zdroje, timeout nebo DB způsobí UNKNOWN,
nový start přeruší srovnání. Žádný zpětný dopočet.
Sdílený cooldown při 418/429 může ovlivnit V3/V4. Před nasazením ověřit
rezervu limitů a souběh se sběrem V3, latence a pokrytí včetně 60/60.
Spouštět pouze s jedním pracovníkem na existující službě.

Kontrola: python -m unittest test_magma_step0 test_magma_scan test_magma_runtime
a kompletní CI s PostgreSQL. Ověřit po restartu /magma-paper/status,
running, fresh, orders_enabled=false, checked vs selected, růst bar_ms
v magma_paper_windows a beze změny účty V4. Při dopadu na provoz vypnout
MAGMA_PAPER_DISABLED=1 a restartovat nebo obnovit předchozí verzi.
Historii neodstraňovat. Žádná další služba ani změna tarifu.

## Opravy po Dot R1 (DOT-20261229-1930-PR195-R1), Claude
1. Sdílený cooldown: před prvním GET okna `v3.sync_spot_cooldown` (fail-closed, chyba čtení DB =
   žádný request, okno UNKNOWN); při 418/429 okamžitý shielded `persist_spot_cooldown`, znovu
   v chybové cestě i při ukončení/zrušení workeru. V3/V4 mají přednost, účty se nemění.
2. Pokrytí: `coverage` = linked/previous/current/comparable/new/missing/stale/ratio. Stavy
   WARMUP, NO_COMPARABLE (0 srovnatelných), PARTIAL (ratio < 0,9 nebo nekompletní klines),
   OBSERVED. Neúspěšné okno se při dostupné DB uloží jako UNKNOWN s důvodem; okno chybějící
   v `magma_paper_windows` = doložená mezera (DB nedostupná), bez backfillu. Jmenovatel
   = (max bar_ms − min bar_ms)/STEP + 1.
3. Provenience: `tick` {symbol: [lastPrice, closeTime − seen, lastId]}, `ticker_sha256`,
   u kandidátů `received`, `bars_sha256`, 25 uzavřených barů [open, close, vol, quoteVol, takerBuy]
   pro nezávislý přepočet watch, `error`. `notes`: symbolStatus nevyžádán (eligibilita
   neověřena), closeTime = konec rolling intervalu, nikoli poslední obchod; lastPrice není plnění.
   Objem cca 1,5× původní payload (bez duplicitní mapy prices).

## Opravy po Dot R2 (DOT-20261229-1948-PR195-R2), Claude
4. Chronologie zdroje: symbol je srovnatelný jen s uloženým tickem předchozího okna a když
   closeTime roste ostře, lastId ≥ 0 neklesá a stejné lastId nemá jinou cenu. Jinak
   `regressed` / `unverified` (nikdy pohyb). lastId neprokazuje čas obchodu. Pokrytí oboustranné:
   `ratio` (k předchozímu) i `ratio_current` (k aktuálnímu) ≥ 0,9, jinak PARTIAL.
5. Částečné důkazy se neztrácí: transport/HTTP chyba nebo deadline u jednoho kandidáta označí jen
   jeho (`http_500`, `deadline`, …); 418/429 nebo aktivní cooldown zastaví další GET v okně
   (`stop_reason`, zbytek `not_requested_*`, bez retry/backfillu), ban se persistuje a okno se uloží
   jako PARTIAL. Každý klines GET má deadline okna; vnější wait_for je jen pojistka (+5 s).
6. Digest = sha256 kanonického parsovaného JSON (spot_get surové bajty nedrží) — označeno v `notes`.
   `tick` = [lastPrice, closeTime − seen, lastId, quoteVolume]; kompaktní bar
   [open, closeTime, close, vol, quoteVol, takerBuy].
Otevřené pro pilot (není kód R3): doložit rezervu request-weight a bezpečný limit; skener nesmí
soutěžit s V3 — sdílí SPOT_GATE a cooldown, ale skutečnou rezervu z hlaviček X-MBX-USED-WEIGHT
spot_get nevrací.

## Kapacitní brána (Dot #195 R3, Claude, PAPER)
- Před každým oknem 1× `/api/v3/ping` (weight 1) přes sdílený SPOT_GATE a cooldown; čte `X-MBX-USED-WEIGHT-1M` této IP.
- Okno běží jen když `used + 104 ≤ MAGMA_USED_WEIGHT_CAP` (výchozí 1000, pevně a hluboko pod limitem burzy; zbytek pro V3/V4).
- Fail-closed: chybějící/neplatná hlavička, chyba transportu, ne-200, 418/429 (ban nastaven a persistován) ⇒
  okno se přeskočí a uloží jako `SKIPPED_CAPACITY` s důvodem (již aktivní sdílený ban beze změny R1: UNKNOWN); nikdy se nečeká na úkor V3. Řetězec chronologie se přeruší (další okno WARMUP).
- NEOVĚŘENO: zda `data-api.binance.vision` hlavičku vrací (jinak skener jen bezpečně přeskakuje — viditelné ve `/magma-paper/status`),
  skutečné `used` na Render IP a přímá detekce aktivního V3 capture (rezervu tvoří jen strop).
