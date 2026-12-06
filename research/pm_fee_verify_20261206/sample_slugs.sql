-- PM-FEE-VERIFY krok 0, výběr vzorku pro část B (PROTOCOL.md §4). JEN SELECT.
WITH s AS (
  SELECT DISTINCT row->>'slug' AS slug FROM pm_paper_events
   WHERE kind = 'settlements' AND row->>'strategy' = 'instant_pair'
     AND (row->>'ts')::float >= 1795694760 AND (row->>'ts')::float < 1796299560),
g AS (
  SELECT slug, split_part(slug, '-', 1) || '-' || split_part(slug, '-', 3) AS seg,
         row_number() OVER (PARTITION BY split_part(slug, '-', 1), split_part(slug, '-', 3) ORDER BY slug) - 1 AS i,
         count(*) OVER (PARTITION BY split_part(slug, '-', 1), split_part(slug, '-', 3)) AS n
    FROM s)
SELECT string_agg(slug, ' ' ORDER BY seg, slug) AS slugs, count(*) AS n_sample
  FROM g WHERE i % ceil(n / 10.0)::int = 0;
