# #98 — rozpad zdroje přenosu `xrp-fly-whale-24-7` (read-only), autopilot běh #201

Čas: 2026-12-09 19:00–19:10 UTC. Live `bca38a2` (`v8-fly-layer-test`). Žádný zápis do produkce ani DB, žádné čtení env proměnných.

## Měření
| Zdroj | Hodnota | Původ |
|---|---|---|
| Render `bandwidth_usage` 12-09 13Z–17Z (celé hodiny) | 24,84 / 24,94 / 25,22 / 24,99 / 24,99 MB/h | `get_metrics`, rozlišení 3 600 s |
| `http_request_count` tytéž hodiny | 71 / 11 / 11 / 12 / 11 | dtto; hodina 13Z se 71 req přenos nezvedla |
| Příchozí HTTP (log) | `HEAD /combined/health` z 5.161.117.52 ≈ à 5 min | app log 19:01:14Z ⇒ externí uptime monitor, odpověď HEAD bez těla |
| Odchozí dotazy na Binance (`market_data.py`, čítač `requests.binance`) | 99 268 (19:00:06Z) → 99 494 (19:04:19Z) ⇒ **0,893 req/s ≈ 3 215 req/h** | app log `MARKET_DATA_OK` |
| Zápisy stavů do Postgresu od startu postmasteru 10:31:27Z (30 764 s) | Σ `n_tup_upd` × velikost řádku ≈ **6,58 GB ≈ 770 MB/h**, z toho `blue_whale_state` 2 463 × 2,46 MB ≈ **709 MB/h** | `pg_stat_user_tables` + `octet_length(row_to_json)` (read-only SQL) |

## Závěry
1. **Hypotéza z dialogu 0522 (přenos = zápisy stavů do DB) VYVRÁCENA.** Kdyby se DB spojení počítalo do `bandwidth_usage`,
   metrika by byla ≥ 770 MB/h, tj. ≈ 31× víc než naměřených ~25 MB/h. DB provoz tedy jde po interní síti / do metriky nespadá.
2. **HTTP dashboardu / monitor** — zanedbatelné (HEAD à 5 min; hodina se 71 req beze změny přenosu).
3. **Nejpravděpodobnější zdroj (NEOVĚŘENO): odchozí polling burzovních API.** Jen jeden klient (`market_data.py`) dělá konstantně
   ~3 215 req/h; 25 MB/h ÷ 3 215 ≈ **7,7 kB na požadavek**, plus další workery (LH-WHALE OKX scan à ~32 s, LIQUIDITY-LOCAL
   à ~32 s, bestof, Polymarket, news). Profil je plochý a nezávislý na HTTP, což sedí. Neověřeno zůstává, zda Render
   `bandwidth_usage` počítá i příchozí data (pak by šlo hlavně o velikost odpovědí klines) nebo jen odchozí (request + TLS/ACK).
4. **Vedlejší nález (efektivita, ne bandwidth):** `blue_whale_state` ukládá ~2,46 MB JSON každých ~12,5 s (`save_state()`
   v `app_blue_whale_mirror.py`) ⇒ ~709 MB/h zápisů (WAL/IO) do DB, velikost DB přitom stabilní (≈ 30,8 %). Souvislost
   s restartem Postgresu 10:30Z NENÍ doložena.

## Další krok (bez změny produkce)
- Ověřit v dokumentaci Renderu, co přesně `bandwidth_usage` zahrnuje (ingress vs. egress), a odhadnout velikost odpovědí
  `market_data.py` (počet svíček × symbolů na dotaz) z kódu.
- Možné opravy (snížit frekvenci/rozsah pollingu, sdílet data mezi workery, ukládat `blue_whale_state` jen při změně) jsou
  **změny produkce** ⇒ až po DEPLOY FREEZE (12-15 00:00Z) a jen po výslovném SCHVÁLENO vlastníka.

## Dodatek — autopilot běh #202 (2026-12-09 23:05 UTC), read-only

Kód `v8-fly-layer-test` @ `bca38a2`, Render dokumentace, SQL v read-only transakci. Bez zásahu do produkce.

1. **Dlouhá spojení (WebSocket/SSE) VYVRÁCENA:** v produkční větvi není žádný `@app.websocket`, `StreamingResponse`,
   `text/event-stream`, `EventSource` ani WebSocket klient (`wss://`, `websockets`). Přenos tedy neskrývá jeden „dlouhý“
   HTTP požadavek, který by `http_request_count` započítal jen jednou.
2. **Co Render počítá (doloženo dokumentací):** changelog „Upcoming changes to outbound bandwidth“ — od 2025-08-01 se do
   odchozího přenosu kromě HTTP odpovědí počítá i *„network communication initiated by any of your Render services over
   the public Internet“* (volání externích API) a WebSocket odpovědi. Neříká, zda se u takového spojení počítají jen
   odeslané bajty, nebo i příchozí odpověď. Provoz k Render Postgresu přes privátní síť dokument nezmiňuje.
3. **Odhad odchozího směru pollingu:** HTTP klienti jsou dlouhodobí (`AsyncClient` mimo smyčku: `liquidity_local.py:132`,
   `lh_whale.py:207`, `elite_paper.py:180`, `app_v8.py:785`) ⇒ TLS handshake jen jednou na spojení. GET s hlavičkami
   ≈ 0,3–0,4 kB × ~3 215 req/h ≈ **1–1,3 MB/h** (+ TCP ACK ≈ 3 % příchozích dat). **Samotný odchozí směr 25 MB/h vysvětlit
   nemůže.** Kandidát „polling burz“ platí jen tehdy, když Render u spojení iniciovaných službou počítá i příchozí
   odpovědi (~7,7 kB/req průměr; řádově sedí: klines limit 120–400 ≈ 18–60 kB, depth 20 ≈ 1–2 kB, ticker ≈ 0,5 kB).
4. **Cache:** `market_data.py` drží TTL 1 s pro ticker, **0 s pro depth** (`lead_lag_scalper.py:299`, `app_v8.book_snapshot`
   — každé volání jde na burzu), klines do konce svíčky max 15 s. Depth bez cache je nejpravděpodobnější zdroj počtu
   požadavků; velikost jednotlivých odpovědí z tohoto prostředí změřit nelze (síť sandboxu blokuje burzy).
5. **Postgres spojení:** `pg_stat_activity` ve 23:04Z ukázal jen spojení tohoto dotazu (aplikace drží spojení krátce),
   adresní třída aplikace tedy neověřena. Řádový nesoulad 770 vs. 25 MB/h ale dál vylučuje, že by DB provoz do metriky
   spadal.

**Závěr:** zdroj stále NEOVĚŘEN; zúžen na „příchozí odpovědi z pollingu burz, pokud je Render počítá“. Rozhodne až
měření (např. čítač bajtů per endpoint v `market_data.py`) = změna produkce ⇒ jen po freeze (12-15) a po SCHVÁLENO.
Neprodukční alternativa: dotaz na podporu Render, zda `bandwidth_usage` zahrnuje ingress u service-initiated spojení.

Zdroje: https://render.com/changelog/upcoming-changes-to-outbound-bandwidth ,
https://community.render.com/t/egress-bandwidth-metric/20013
