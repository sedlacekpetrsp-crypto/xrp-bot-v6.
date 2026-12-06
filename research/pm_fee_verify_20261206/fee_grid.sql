-- PM-FEE-VERIFY krok 0, část A (PROTOCOL.md §3). JEN SELECT. Okno vypořádání [1795694760, 1796299560).
WITH s AS (
  SELECT DISTINCT ON (row->>'slug') row->>'slug' AS slug
    FROM pm_paper_events
   WHERE kind = 'settlements' AND row->>'strategy' = 'instant_pair'
     AND (row->>'ts')::float >= 1795694760 AND (row->>'ts')::float < 1796299560
   ORDER BY row->>'slug', id),
f AS (
  SELECT DISTINCT row->>'slug' AS slug, row->>'side' AS side, row->>'ts' AS fts,
         (row->>'shares')::float8 AS shares, (row->>'cost')::float8 AS cost
    FROM pm_paper_events WHERE kind = 'fills' AND row->>'strategy' = 'instant_pair'),
j AS (
  SELECT split_part(f.slug, '-', 1) AS asset, split_part(f.slug, '-', 3) AS tf, f.shares, f.cost, f.cost / f.shares AS c
    FROM f JOIN s USING (slug) WHERE f.shares > 0),
r AS (SELECT unnest(ARRAY[0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07]::float8[]) AS r),
p AS (
  SELECT j.asset, j.tf, r.r, j.shares, j.cost,
         CASE WHEN r.r = 0 THEN j.c
              ELSE ((1 + r.r) - sqrt((1 + r.r) ^ 2 - 4 * r.r * j.c)) / (2 * r.r) END AS p
    FROM j CROSS JOIN r)
SELECT asset, tf, r, count(*) AS n_fills,
       count(*) FILTER (WHERE abs(100 * p - round(100 * p)) < 0.01) AS n_fit,
       round(sum(cost)::numeric, 2) AS cost,
       round(sum(cost - shares * p) FILTER (WHERE abs(100 * p - round(100 * p)) < 0.01)::numeric, 4) AS fee_fit,
       round(sum(shares * p * (1 - p)) FILTER (WHERE abs(100 * p - round(100 * p)) < 0.01)::numeric, 4) AS spq_fit
  FROM p GROUP BY asset, tf, r ORDER BY asset, tf, r;
