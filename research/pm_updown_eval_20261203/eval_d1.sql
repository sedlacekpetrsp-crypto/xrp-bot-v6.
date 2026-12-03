-- PM-UPDOWN-PAIR — DODATEK 1 k eval.sql (review ChatGPT PR #86, komentář 7370983080). Zmrazeno 2026-12-03 ~07:45Z,
-- PŘED koncem okna 12:06Z; výsledky v okně nečteny. eval.sql (v1) zůstává beze změny jako záznam; platí tento soubor.
-- JEN SELECT, read-only. Okno podle času vypořádání: [1795694760, 1796299560) = [11-26 12:06Z, 12-03 12:06Z);
-- poloviny dělí 1795997160 (11-30 00:06Z). Pravidla verdiktu: verdict_d1.py, DODATEK_1.md.

-- ===== D1-A: settlement agregát na strategii =====
WITH raw AS (
  SELECT id, row FROM pm_paper_events
   WHERE kind = 'settlements' AND (row->>'ts')::float >= 1795694760 AND (row->>'ts')::float < 1796299560),
s AS (
  SELECT DISTINCT ON (row->>'strategy', row->>'slug')
         row->>'strategy' AS strategy, (row->>'ts')::float AS ts, (row->>'cost')::numeric AS cost,
         (row->>'pnl')::numeric AS pnl, (row->>'realized')::numeric AS realized, row->>'status' AS status
    FROM raw ORDER BY row->>'strategy', row->>'slug', id)
SELECT strategy, count(*) AS n,
       count(*) FILTER (WHERE status IS DISTINCT FROM 'resolved') AS n_status_bad,
       count(*) FILTER (WHERE pnl IS NULL OR cost IS NULL) AS n_null,
       sum(pnl) AS pnl, sum(cost) AS cost, count(*) FILTER (WHERE pnl > 0) AS n_win,
       count(*) FILTER (WHERE ts < 1795997160) AS n_h1, coalesce(sum(pnl) FILTER (WHERE ts < 1795997160), 0) AS pnl_h1,
       count(*) FILTER (WHERE ts >= 1795997160) AS n_h2, coalesce(sum(pnl) FILTER (WHERE ts >= 1795997160), 0) AS pnl_h2,
       min(pnl) AS pnl_min, coalesce(sum(abs(realized)), 0) AS realized_abs,
       (SELECT count(*) FROM raw r WHERE r.row->>'strategy' = s.strategy) - count(*) AS dup_rows
  FROM s GROUP BY strategy ORDER BY strategy;

-- ===== D1-R: per-slug rekonciliace settlement × fills + nezávislý PnL/cost + stres =====
WITH s AS (
  SELECT DISTINCT ON (row->>'strategy', row->>'slug')
         row->>'strategy' AS strategy, row->>'slug' AS slug, (row->>'ts')::float AS ts, row->>'winner' AS winner,
         (row->>'cost')::numeric AS cost, (row->>'pnl')::numeric AS pnl,
         (row->>'shares_up')::numeric AS su, (row->>'shares_dn')::numeric AS sd
    FROM pm_paper_events
   WHERE kind = 'settlements' AND (row->>'ts')::float >= 1795694760 AND (row->>'ts')::float < 1796299560
   ORDER BY row->>'strategy', row->>'slug', id),
f AS (
  SELECT DISTINCT row->>'strategy' AS strategy, row->>'slug' AS slug, row->>'side' AS side, row->>'ts' AS fts,
         (row->>'shares')::numeric AS shares, (row->>'cost')::numeric AS cost
    FROM pm_paper_events WHERE kind = 'fills'),
fl AS (  -- čistá cena nohy p: z c = p + r·p(1−p); konzervativně max p(1−p) přes r ∈ {0; 0,07}
  SELECT f.*, f.cost / nullif(f.shares, 0) AS c FROM f),
fp AS (
  SELECT fl.*,
         greatest(c * (1 - c),
                  ((1.07 - sqrt(1.07 * 1.07 - 0.28 * c)) / 0.14) * (1 - (1.07 - sqrt(1.07 * 1.07 - 0.28 * c)) / 0.14)) AS pq1
    FROM fl WHERE shares > 0),
fpa AS (
  SELECT strategy, slug, sum(shares * pq1) AS pq, sum(shares) AS legs_shares FROM fp GROUP BY strategy, slug),
m AS (
  SELECT s.strategy, s.slug, s.ts, s.cost AS cost_s, s.pnl AS pnl_s, s.su, s.sd,
         sum(f.cost) AS cost_f,
         sum(f.shares) FILTER (WHERE f.side = s.winner) AS win_f,
         sum(f.shares) FILTER (WHERE f.side = 'UP') AS up_f,
         sum(f.shares) FILTER (WHERE f.side = 'DOWN') AS dn_f,
         count(f.slug) AS n_fills,
         coalesce(bool_or(f.shares < 0), false) AS has_sell,
         max(fpa.pq) AS pq, max(fpa.legs_shares) AS legs_shares
    FROM s
    LEFT JOIN f ON f.strategy = s.strategy AND f.slug = s.slug
    LEFT JOIN fpa ON fpa.strategy = s.strategy AND fpa.slug = s.slug
   WHERE s.strategy IN ('instant_pair', 'instant_pair_confirmed')
   GROUP BY s.strategy, s.slug, s.ts, s.cost, s.pnl, s.su, s.sd)
SELECT strategy, count(*) AS n,
       count(*) FILTER (WHERE n_fills = 0) AS n_no_fills,
       count(*) FILTER (WHERE has_sell) AS n_with_sell,
       count(*) FILTER (WHERE cost_f IS NULL OR abs(cost_f - cost_s) > 1e-6) AS n_cost_mismatch,
       count(*) FILTER (WHERE cost_f IS NULL OR abs((coalesce(win_f, 0) - cost_f) - pnl_s) > 1e-6) AS n_pnl_mismatch,
       count(*) FILTER (WHERE up_f IS DISTINCT FROM dn_f OR up_f IS DISTINCT FROM su OR dn_f IS DISTINCT FROM sd) AS n_share_mismatch,
       sum(coalesce(win_f, 0) - cost_f) AS pnl_b, sum(cost_f) AS cost_b,
       sum(coalesce(win_f, 0) - cost_f - 1 * 0.07 * pq) AS pnl_fee_x2,
       sum(coalesce(win_f, 0) - cost_f - 2 * 0.07 * pq) AS pnl_fee_x3,
       sum(coalesce(win_f, 0) - cost_f - 0.01 * legs_shares) AS pnl_slip_1tick
  FROM m GROUP BY strategy ORDER BY strategy;

-- ===== D1-C: fills v okně (≥ 30 min před koncem) bez settlementu UVNITŘ okna =====
SELECT f.row->>'strategy' AS strategy, count(DISTINCT f.row->>'slug') AS slugs_with_fills_no_settlement
  FROM pm_paper_events f
 WHERE f.kind = 'fills' AND f.row->>'strategy' IN ('instant_pair', 'instant_pair_confirmed')
   AND (f.row->>'ts')::float >= 1795694760 AND (f.row->>'ts')::float < 1796299560 - 1800
   AND NOT EXISTS (SELECT 1 FROM pm_paper_events s WHERE s.kind = 'settlements'
                     AND s.row->>'strategy' = f.row->>'strategy' AND s.row->>'slug' = f.row->>'slug'
                     AND (s.row->>'ts')::float < 1796299560)
 GROUP BY 1 ORDER BY 1;
