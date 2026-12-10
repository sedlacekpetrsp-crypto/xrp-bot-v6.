-- DODATEK 2 okno E (PIPELINE_E.md §2). JEN SELECT, spouští autopilot přes Render MCP (read-only transakce) v běhu
-- ≥ 2026-12-15 01:00Z (E1 + 1 h). Výstup = dva TSV texty (sloupec tsv) uložené beze změny jako e_fills.tsv / e_settlements.tsv
-- (hlavička se doplní ručně podle prvního řádku komentáře u každého dotazu). Okno E = [1796688000, 1797292800).
-- Slugy okna: vypořádané v E, nebo s prvním fillem v E. Kontrola před commitem: počet řádků TSV = n (jinak NULL v poli
-- fillu/slugu/ts ⇒ STOP, zapsat do dialogu, běh nespouštět). Prázdná pole settlementu (coalesce) ⇒ nesoulad (b).
-- Dotaz 1 (e_fills.tsv; hlavička: slug	side	ts	shares	cost)
WITH f AS (SELECT row->>'slug' AS slug, min((row->>'ts')::float8) AS ff FROM pm_paper_events
            WHERE kind = 'fills' AND row->>'strategy' = 'instant_pair' GROUP BY 1),
     s AS (SELECT DISTINCT row->>'slug' AS slug FROM pm_paper_events
            WHERE kind = 'settlements' AND row->>'strategy' = 'instant_pair'
              AND (row->>'ts')::float8 >= 1796688000 AND (row->>'ts')::float8 < 1797292800),
     w AS (SELECT slug FROM s UNION SELECT slug FROM f WHERE ff >= 1796688000 AND ff < 1797292800)
SELECT string_agg(e.row->>'slug'||chr(9)||(e.row->>'side')||chr(9)||(e.row->>'ts')||chr(9)||(e.row->>'shares')||chr(9)||(e.row->>'cost'),
                  chr(10) ORDER BY e.row->>'slug', (e.row->>'ts')::float8, e.id) AS tsv, count(*) AS n
  FROM pm_paper_events e JOIN w ON w.slug = e.row->>'slug'
 WHERE e.kind = 'fills' AND e.row->>'strategy' = 'instant_pair';
-- Dotaz 2 (e_settlements.tsv; hlavička: slug	ts	winner	cost	shares_up	shares_dn	fills	status) — stejné CTE w
WITH f AS (SELECT row->>'slug' AS slug, min((row->>'ts')::float8) AS ff FROM pm_paper_events
            WHERE kind = 'fills' AND row->>'strategy' = 'instant_pair' GROUP BY 1),
     s AS (SELECT DISTINCT row->>'slug' AS slug FROM pm_paper_events
            WHERE kind = 'settlements' AND row->>'strategy' = 'instant_pair'
              AND (row->>'ts')::float8 >= 1796688000 AND (row->>'ts')::float8 < 1797292800),
     w AS (SELECT slug FROM s UNION SELECT slug FROM f WHERE ff >= 1796688000 AND ff < 1797292800)
SELECT string_agg(e.row->>'slug'||chr(9)||(e.row->>'ts')||chr(9)||coalesce(e.row->>'winner','')||chr(9)||coalesce(e.row->>'cost','')||chr(9)||
                  coalesce(e.row->>'shares_up','')||chr(9)||coalesce(e.row->>'shares_dn','')||chr(9)||coalesce(e.row->>'fills','')||chr(9)||
                  coalesce(e.row->>'status',''),
                  chr(10) ORDER BY e.row->>'slug', (e.row->>'ts')::float8, e.id) AS tsv, count(*) AS n
  FROM pm_paper_events e JOIN w ON w.slug = e.row->>'slug'
 WHERE e.kind = 'settlements' AND e.row->>'strategy' = 'instant_pair';
