-- PM-UPDOWN-PAIR vyhodnocení po 7 dnech — ZMRAZENO 2026-12-03 03:xxZ (autopilot #161) PŘED koncem okna.
-- JEN SELECT, spouštět read-only přes Render query_render_postgres (dpg-dabi7rou01pc73b3lt10-a).
-- Okno (podle času vypořádání row.ts): [2026-11-26 12:06:00Z, 2026-12-03 12:06:00Z) = [1795694760, 1796299560).
-- Poloviny: H1 < 2026-11-30 00:06:00Z (1795997160) <= H2.
-- Dvě nezávislé cesty: A = pnl/cost ze settlement řádků, B = přepočet z jednotlivých fills + vítěz.
-- Shoda A vs B: |pnl_A - pnl_B| <= 1e-6 * n (jinak INVALID_RUN).
-- Stres (B): k = 2,3 ⇒ extra poplatek (k-1) * 0.07 * shares * p * (1-p) na nohu (0.07 = horní mez sazby
-- z dokumentace, p ≈ cost/shares nohy); skluz +0.01 USDC/ks na nohu.

-- ===== Dotaz A: settlement =====
WITH s AS (
  SELECT DISTINCT ON (row->>'strategy', row->>'slug')
         row->>'strategy' AS strategy, row->>'slug' AS slug, (row->>'ts')::float AS ts,
         (row->>'cost')::numeric AS cost, (row->>'pnl')::numeric AS pnl, (row->>'realized')::numeric AS realized,
         row->>'status' AS status
    FROM pm_paper_events
   WHERE kind = 'settlements' AND (row->>'ts')::float >= 1795694760 AND (row->>'ts')::float < 1796299560
   ORDER BY row->>'strategy', row->>'slug', id)
SELECT strategy,
       count(*) AS n, count(*) FILTER (WHERE status <> 'resolved') AS n_not_resolved,
       sum(pnl) AS pnl, sum(cost) AS cost, round(100 * sum(pnl) / nullif(sum(cost), 0), 4) AS ret_pct,
       count(*) FILTER (WHERE pnl > 0) AS n_win,
       count(*) FILTER (WHERE ts < 1795997160) AS n_h1, sum(pnl) FILTER (WHERE ts < 1795997160) AS pnl_h1,
       count(*) FILTER (WHERE ts >= 1795997160) AS n_h2, sum(pnl) FILTER (WHERE ts >= 1795997160) AS pnl_h2,
       min(pnl) AS pnl_min, sum(realized) AS realized_sum,
       (SELECT count(*) FROM pm_paper_events e WHERE e.kind = 'settlements' AND e.row->>'strategy' = s.strategy
          AND (e.row->>'ts')::float >= 1795694760 AND (e.row->>'ts')::float < 1796299560) - count(*) AS dup_rows
  FROM s GROUP BY strategy ORDER BY strategy;

-- ===== Dotaz B: fills (nezávislý přepočet) + stres =====
WITH s AS (
  SELECT DISTINCT ON (row->>'strategy', row->>'slug')
         row->>'strategy' AS strategy, row->>'slug' AS slug, (row->>'ts')::float AS ts, row->>'winner' AS winner
    FROM pm_paper_events
   WHERE kind = 'settlements' AND (row->>'ts')::float >= 1795694760 AND (row->>'ts')::float < 1796299560
   ORDER BY row->>'strategy', row->>'slug', id),
f AS (
  SELECT DISTINCT row->>'strategy' AS strategy, row->>'slug' AS slug, row->>'side' AS side, row->>'ts' AS fts,
         (row->>'shares')::numeric AS shares, (row->>'cost')::numeric AS cost
    FROM pm_paper_events WHERE kind = 'fills'),
m AS (
  SELECT s.strategy, s.slug, s.ts,
         sum(f.cost) AS cost,
         sum(f.shares) FILTER (WHERE f.side = s.winner) AS win_shares,
         sum(f.shares * (f.cost / f.shares) * (1 - f.cost / f.shares)) FILTER (WHERE f.shares > 0) AS pq,
         sum(f.shares) FILTER (WHERE f.shares > 0) AS legs_shares,
         count(f.*) AS n_fills, bool_or(f.shares < 0) AS has_sell
    FROM s JOIN f ON f.strategy = s.strategy AND f.slug = s.slug
   GROUP BY s.strategy, s.slug, s.ts)
SELECT strategy, count(*) AS n, count(*) FILTER (WHERE has_sell) AS n_with_sell,
       sum(coalesce(win_shares, 0) - cost) AS pnl_b, sum(cost) AS cost_b,
       sum(coalesce(win_shares, 0) - cost - 1 * 0.07 * pq) AS pnl_fee_x2,
       sum(coalesce(win_shares, 0) - cost - 2 * 0.07 * pq) AS pnl_fee_x3,
       sum(coalesce(win_shares, 0) - cost - 0.01 * legs_shares) AS pnl_slip_1tick,
       sum(coalesce(win_shares, 0) - cost - 2 * 0.07 * pq) FILTER (WHERE ts < 1795997160) AS pnl_fee_x3_h1,
       sum(coalesce(win_shares, 0) - cost - 2 * 0.07 * pq) FILTER (WHERE ts >= 1795997160) AS pnl_fee_x3_h2
  FROM m GROUP BY strategy ORDER BY strategy;

-- ===== Dotaz C: trhy s fills bez vypořádání v okně (kontrola výběru) =====
SELECT f.row->>'strategy' AS strategy, count(DISTINCT f.row->>'slug') AS slugs_with_fills_no_settlement
  FROM pm_paper_events f
 WHERE f.kind = 'fills' AND (f.row->>'ts')::float >= 1795694760 AND (f.row->>'ts')::float < 1796299560 - 1800
   AND NOT EXISTS (SELECT 1 FROM pm_paper_events s WHERE s.kind = 'settlements'
                     AND s.row->>'strategy' = f.row->>'strategy' AND s.row->>'slug' = f.row->>'slug')
 GROUP BY 1 ORDER BY 1;
