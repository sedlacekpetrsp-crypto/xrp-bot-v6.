# Okno E — integrita verze (PIPELINE_E §2.2), PŘEDBĚŽNĚ

Autopilot běh #232, výpis Render (read-only) **2026-12-14 23:04:21Z** — PŘED koncem intervalu [E0 − 1 h, E1 + 1 h] =
[2026-12-07 23:00Z, 2026-12-15 01:00Z]. Soubor `e_deploys_PRELIM_*.json` má `complete: false` ⇒ **nesmí vstoupit do RUN_REQUEST_E**.

| | hodnota |
|---|---|
| commit_start (live v E0 12-08 00:00Z) | `aa003a9` (dep-dc9rjuou…, 12-05 07:15Z) |
| commit_end (live k výpisu) | `85abf78` (dep-dces4a4s…, 12-12 21:53Z, ruční) |
| mezikrok | `aa003a9 → bca38a2` beze změny `polymarket_paper/`; `bca38a2 → 85abf78` **změna** (collector.py, service.py; PR #114) |
| instant_pair_code_changed | **true** (`git diff --stat aa003a9 85abf78 -- polymarket_paper/` = 2 soubory, +39/−6) |
| události v okně | deploy 12-08 12:42:54/12:43:34Z, deploy 12-12 21:52:41/21:53:27Z, údržba Render zero-downtime 12-13 12:36:46/12:37:16Z |
| předběžný verdikt integrity | **INVALID_RUN** (DODATEK 2 ř. 53, `eval_d2` integrity_issues) — INVALID_RUN ≠ ztráta, nic o hraně |

Vstupy: `render_events_20261214T2304Z.json` (list_events, typy deploy/restart/redeploy, doslovné záznamy, u deploy_*
zkrácené `details.trigger`), `render_deploys_20261214T2304Z.json` (list_deploys, výtah polí commit.id/startedAt/finishedAt/status).
SHA-256: events `8354d914…9f22`, deploys `e3f4e78f…7f2d`, prelim `81900440…3854`. Testy `test_build_e_deploys.py` 4 passed
(hranice okna, typy událostí, rollback zakrývající změnu, příznak complete).

**Zbývá (běh ≥ 2026-12-15 01:00Z):** znovu list_events/list_deploys, ověřit 0 nových událostí 23:04Z–01:00Z, spustit
`build_e_deploys.py` ⇒ `e_deploys.json` (`complete: true`) + `RESULTS.md` = INVALID_RUN (předběžný, integrita).
**Neodesílat `RUN_REQUEST_E`, nestahovat historii trhů.** Závěr jen v #106. Pipeline (`PIPELINE_E.sha256`) nedotčena.
