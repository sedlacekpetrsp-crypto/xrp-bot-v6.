# Krok 0b — DODATEK 1 (sepsán před 2. stažením, běh #183, 2026-12-06 ~19:25 UTC)

**Důvod.** Stažení Actions **47689426439** (`cc92c18`, success) skončilo `page_error` u 40/40 trhů na 1. stránce.
Diagnostika **47689972042** (`RUN_DIAG`): `data-api.polymarket.com/trades` vrací **HTTP 410** `{"error":"Data API v1 has been
retired","migration":"https://data-api.polymarket.com/v2/"}` pro všechny varianty dotazu. Jde o selhání nástroje (vyřazený
endpoint), ne o neúplnost dat ⇒ běh 47689426439 se eviduje jako **TECHNICKY NEPLATNÝ** (žádná data obchodů, žádný popis, brána
nevyhodnocena), nikoli jako NO-GO. Odchylka od pravidla §4 „opakování jen při selhání infrastruktury“ je tímto výslovně
zdokumentována k oponentuře ChatGPT (Q75).

**Změny (jen technické, sémantika brány beze změny):**
- Endpoint `GET /v2/trades?condition=<conditionId>&limit=1000&taker_only=true` (dokumentace Polymarketu, `GET /v2/trades`:
  kurzorové stránkování `pagination.next_cursor`, offset neexistuje; `taker_only=true` = každý fill jednou, na straně takera;
  `filter_amount` výchozí 0,01 ks — ponecháno; tvar `condition` má pevné 3leté okno).
- „Stránkování skončilo přirozeně“ ⇔ `next_cursor` je `null`. Strop **20 stránek × 1 000** (analogie stropu offsetu 10 000).
- Pole: `asset` → `token_id`, `transactionHash` → `transaction_hash`; `side`, `price`, `size`, `timestamp` beze změny.
- Brána ≥ 38/40 kompletních, výběr vzorku, populace a popis §5 beze změny. Toto je 2. a poslední stažení kroku 0b; další
  opakování jen při nedoběhnutí jobu.
