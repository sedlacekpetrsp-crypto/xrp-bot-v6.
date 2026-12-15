# PM-UPDOWN-PAIR `instant_pair` — okno E: **INVALID_RUN** (integrita verze, finální)

Autopilot běh #233, 2026-12-15 03:04Z (po uzavření intervalu [E0 − 1 h, E1 + 1 h] = [2026-12-07 23:00Z, 2026-12-15 01:00Z]).
Pravidlo: DODATEK 2 (LOCKED `95ac572`) ř. 53 + PIPELINE_E §2.2 — změna `polymarket_paper/` mezi commitem live v E0 a v E1
(nebo mezilehlá) ⇒ INVALID_RUN. Pokyn dialog 0547.

| | hodnota |
|---|---|
| commit_start (live v E0 2026-12-08 00:00Z) | `aa003a9` |
| commit_end (live v E1 2026-12-15 00:00Z) | `85abf78` (deploy 12-12 21:53Z, ruční, PR #114) |
| mezikroky | `aa003a9→bca38a2` beze změny; `bca38a2→85abf78` **změna** `collector.py`, `service.py` |
| instant_pair_code_changed / any_intermediate | **true / true** |
| události v intervalu (6) | deploy 12-08 12:42:54/12:43:34Z; deploy 12-12 21:52:41/21:53:27Z; údržba Render zero-downtime 12-13 12:36:46/12:37:16Z |
| nové události 12-14 23:04Z → 12-15 03:04Z | **0** (výpis events beze změny, SHA-256 shodný s předběžným) |
| `e_deploys.json` | `complete: true`, `integrity_verdict: INVALID_RUN`, SHA-256 `d8bfc0d7…9a56` |

**Verdikt: INVALID_RUN** (integrita, ne výsledek). INVALID_RUN ≠ ztráta; o hraně `instant_pair` nic neříká.
Důsledky: `RUN_REQUEST_E` se **neodesílá**, historie trhů se nestahuje, `run_e/results.json` nevzniká, N +0.
Pipeline nedotčena (`PIPELINE_E.sha256` 9/9 OK). Nové okno F jen po oponentuře Q113b a SCHVÁLENO vlastníka
(nová předregistrace s pevným commitem a bez deployů v okně).

Vstupy: `render_events_20261215T0304Z.json` (`8354d914…9f22`), `render_deploys_20261215T0304Z.json` (`e3f4e78f…7f2d`);
builder `build_e_deploys.py`, testy 4 passed. Deploy trigger zkrácen na manual/rollback (bez osobních údajů).
