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
