-- DODATEK 2 krok 0b (KROK_0B_PROTOKOL.md §1). JEN SELECT. Okno D vypořádání [1795694760, 1796299560).
WITH s AS (
  SELECT row->>'slug' AS slug, min((row->>'ts')::float8) AS settle_ts
    FROM pm_paper_events
   WHERE kind = 'settlements' AND row->>'strategy' = 'instant_pair'
     AND (row->>'ts')::float8 >= 1795694760 AND (row->>'ts')::float8 < 1796299560
   GROUP BY 1),
f AS (
  SELECT row->>'slug' AS slug, min((row->>'ts')::float8) AS first_fill_ts
    FROM pm_paper_events WHERE kind = 'fills' AND row->>'strategy' = 'instant_pair' GROUP BY 1)
SELECT split_part(s.slug, '-', 1) || '-' || split_part(s.slug, '-', 3) AS seg, s.slug, f.first_fill_ts, s.settle_ts
  FROM s JOIN f USING (slug) ORDER BY 1, 2;
