# MAGMA – kontrola způsobilosti V4, 29. 12. 2026

PAPER, čtení z Render Postgres. Verze protokolu 4d5d3d6e.

V4 převzala pevný seznam 60 párů z V3 (universe_at 1798225202583,
25. 12. 2026 19:00:02.583 UTC). MAGMAUSDT v něm chybí.
Od 00:00 do 18:10 UTC včetně bylo zaznamenáno 219 různých pětiminutových
oken, 219 očekávalo 60 párů a 155 obsahovalo všech 60. MAGMAUSDT se
objevila v 0 oknech. Zbylých 64 oken má neúplné pokrytí.

Závěr pro V4: mimo sledovaný seznam. Chybí možnost vyhodnotit vstup
na MAGMA v původním výběru. Nelze vykázat nulový signál, zisk ani ztrátu.
Samotné přidání filtru výběr párů nezmění. WINDOW ukládá seznam pozorování,
nikoli objemy a likvidace potřebné pro replay. Dostupnost jiných archivů
zůstává neověřená. Pro samostatný test širšího trhu je třeba rekonstruovat
tehdy dostupné páry pro každý okamžik bez výběru vítězů zpětně.

## Reprodukce (první dotaz čte aktuální stav, zkontrolovat origin)

```sql
SELECT state->>'universe_from' AS origin,
 jsonb_array_length(state->'universe') AS pairs,
 (state->'universe') ? 'MAGMAUSDT' AS magma
FROM spot_led_multi_forward_v4_adaptive_state WHERE id=1;

SELECT count(DISTINCT event->>'window') AS windows,
 count(*) FILTER (WHERE event->'observed' ? 'MAGMAUSDT') AS magma,
 count(*) FILTER (WHERE event->>'expected' = '60') AS expected60,
 count(*) FILTER (WHERE jsonb_array_length(event->'observed') = 60) AS full60
FROM spot_led_multi_forward_v4_adaptive_events
WHERE event->>'kind' = 'WINDOW'
 AND (event->>'window')::bigint BETWEEN 1798502400000 AND 1798567800000
 AND (event->>'window')::bigint % 300000 = 0;
```
