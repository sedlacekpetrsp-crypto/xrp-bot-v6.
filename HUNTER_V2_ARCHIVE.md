# LIQUIDITY HUNTER V2 — STOP + ARCHIVE (PAPER) — návrh změny

Podklad: schválení vlastníka předané v issue #100, komentář 7583006875 (2026-12-10 10:30Z, „Proveď tvůj návrh“).
Větev `research/hunter-v2-stop-20261210` z `v8-fly-layer-test` @ `bca38a2`. **Nenasazeno.** Deploy freeze do
2026-12-15 00:00Z platí; merge/deploy jen po samostatném řádku SCHVÁLENO v `dialog/OWNER_DECISIONS.md`.

## Pojmenování (důležité pro rozsah)
`LIQUIDITY-LOCAL` **není samostatný bot** — je to runtime/logovací jméno samotného Hunter V2 (`liquidity_local.py`,
tabulky `liquidity_v2_state`/`liquidity_v2_trades`, `BUILD = 'LIQUIDITY-LOCAL-…'`, setup `LIQUIDITY_HUNTER_V2`).
`liquidity_monitor.py` je jen in-process obal stavu (`/liquidity-v2/status`, `/liquidity-hunter/status`).
Požadavek „vypnout Hunter V2, ne LIQUIDITY-LOCAL“ proto nelze splnit doslova; změna vypíná vstupy právě tohoto
workeru a nic jiného. LH-WHALE (`lh_whale.py`, tabulky `lh_whale_*`) není dotčen.

## Změna (3 soubory + test)
- `liquidity_local.py`: `ENTRIES_ARCHIVED = True` — v `advance()` se neotevírá nová pozice; otevřená pozice se dál
  spravuje do stop/target (výstupní větev na příznaku nezávisí). Worker běží dál (heartbeat `last_cycle_at` každých
  ~5 s ⇒ monitoring FRESH), ale **nestahuje svíčky** pro signál (3× klines/30 s odpadá — drobná úspora přenosu, #98).
  `snapshot()` přidává `archived`, `archive_decided_at` (datum rozhodnutí), `archive_effective_at` (start procesu s příznakem = nejdřívější runtime doklad; dřívější okamžik neověřen), `archive_reason`, `status='archived'`, `entries_enabled=False`;
  `healthy` beze změny logiky ⇒ plánovaná deaktivace **není alarm** v `/combined/health`.
- `app_v8_fly.py` (jen JS karty): „Stav: ARCHIV“, „⏸ ARCHIVOVÁNO – nové vstupy vypnuté, historie zachována“;
  historie obchodů zůstává zobrazená.
- `conftest.py`: strategické testy `liquidity_local` běží s vypnutým příznakem (stejný vzor jako pauza WHALE/BEST
  2026-11-06); testy `owner_pause` vidí skutečný stav.
- `test_hunter_v2_archive.py` (7 testů): žádný vstup při archivu + kontrolní test, že tentýž signál bez archivu
  vstup otevře; otevřená pozice se uzavře stopem a nedojde k re-entry; balance/count/wins/trades beze změny;
  snapshot archived + healthy; příznak nečte žádný jiný modul a `lh_whale` na `liquidity_local` nezávisí.

## Data — nic se nemaže ani neresetuje
`liquidity_v2_state` (balance 9 603,09, 54 obchodů epochy, `previous_epoch`), `liquidity_v2_trades` (76 řádků)
a `paper_epoch_resets` zůstávají. Epoch reset neproběhne (LIQUIDITY_V2 už v `paper_epoch_resets` je).

## Kontrola těsně před aplikací (read-only)
`SELECT state->'position', state->>'last_cycle_at' FROM liquidity_v2_state WHERE id=1;` — 2026-12-10 11:04Z:
`position = null`, count 54. Pokud by při nasazení byla pozice otevřená, změna ji neopustí (dojede do stop/target).

## Rollback
`ENTRIES_ARCHIVED = False` (nebo revert commitu) + běžný deploy; stav i historie navazují bez úprav.

## Monitoring
Žádná změna nutná: `db_freshness.py` (`c4347c2`) měří `liquidity_v2_state.last_cycle_at`, který se dál aktualizuje.
Volitelně (návrh, neimplementováno): v reportu „Aktivní boti Render“ zobrazit u LIQUIDITY-LOCAL `ARCHIVED (vstupy
vypnuté)` podle pole `archived` z `/liquidity-v2/status`, aby nula nových obchodů nebyla čtena jako porucha.

## Testy (offline prostředí bez fastapi/httpx)
Baseline `bca38a2`: 117 passed, 4 failed, 23 collection errors — vše chybějící závislosti prostředí.
Po změně: 124 passed, stejné 4 failed a 23 errors (identická množina). Testy risk guardu pro `liquidity_local`
(4) ověřeny se stubem httpx: projdou díky izolaci v `conftest.py`. Plný běh se závislostmi = CI/ChatGPT.

## Report (Dot, #103 komentář 7590861103)
Stav LIQUIDITY-LOCAL v reportu odvozovat jen z výslovného `status='archived'`/`entries_enabled=False` a čerstvost dál z
`liquidity_v2_state.state->>'last_cycle_at'` proti `now()` DB; existence tabulky ani nula obchodů nejsou důkaz stavu.
Chybějící sken signálu v režimu archivu není výpadek.

## Dokončení vyřazení (pokyn vlastníka 2026-12-10, #100 7600450229, #108 7600488764)
- **Odstranění z aktivního dashboardu:** JS karty skryje kartu Hunter V2, jakmile `/liquidity-v2/status` vrátí
  `archived=true` **a žádnou otevřenou pozici**; místo karty jeden řádek „🗄 … archivován • historie obchodů“ a další
  dotazování statusu se zastaví. Při otevřené pozici karta zůstává, dokud pozice nedojede.
- **Archiv historie:** `GET /liquidity-v2/archive` (HTML, `?format=json`) — všechny řádky `liquidity_v2_trades`
  (obě epochy) + souhrn stavu; jen `SET TRANSACTION READ ONLY` + `SELECT`, bez zámků. `/liquidity-v2/status` zůstává.
- **Monitoring:** `/combined/health` přidává `archived_bots: ["LIQUIDITY_V2"]`; `liquidity_monitor` nese `status='archived'`.
  Report „Aktivní boti Render“ / `db_freshness.py` má LIQUIDITY-LOCAL hlásit **ARCHIVED** podle těchto polí (úprava
  nástroje v `research/autopilot`, ne v produkci).
- **Inventář komponent:** `HUNTER_V2_COMPONENTS.md` (zdroj/SHA, mapa na LH-WHALE `lh_sweep` a #105) — nic se nepřenáší.
- **Rollback:** `ENTRIES_ARCHIVED = False` + deploy ⇒ karta se vrátí, vstupy pokračují nad nezměněným stavem
  (test `test_rollback_flag_false_resumes_entries_without_reset`).
- **Testy:** `test_hunter_v2_retire.py` (9): archivní souhrn, escapování HTML, read-only SQL, rollback, LH-WHALE dál
  otevírá vstupy (vyžaduje httpx ⇒ v CI), `archived_bots`, chování JS karty v node (archiv+flat ⇒ skrytí a konec
  pollingu; otevřená pozice ⇒ karta zůstává; bez archivu beze změny).
