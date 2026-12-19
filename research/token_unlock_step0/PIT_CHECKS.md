# H-B — týdenní kontroly bezplatných PIT zdrojů (rozhodnutí vlastníka 2026-12-14; jen metadata, N +0)

| Datum (UTC) | Commit / run | C1 `api.llama.fi/emissions` | C2 `DefiLlama/emissions-adapters` | C3 Wayback CDX stránek | Verdikt |
|---|---|---|---|---|---|
| 2026-12-19 11:05 | `4e8a31c` / Actions 50479639644 | 402 (placené) | **404 — nezměřeno** (token Actions na cizí repo) | 3 | runner napsal NO_FREE_SOURCE, ale C2 nezměřeno ⇒ správně **C2_UNMEASURED**; opraveno (anonymní opakování, nový stav), opakováno níže |
| 2026-12-19 11:08 | `4fca63f` / Actions 50479915354 | 402 | token 404 → anonymně **403** (pravděpodobně limit sdílené IP runneru) ⇒ nezměřeno | 3 | **C2_UNMEASURED** — H-B dál POZASTAVENO; další pokus při příští týdenní kontrole (≥ 2026-12-26), případně přes jiný kanál (návrh: metadata C2 zapsat ručně z veřejné stránky, nebo autentizovaný dotaz s PAT jen ke čtení — rozhodnutí vlastníka, nespěchá) |
| 2026-12-19 15:04 | `da1061b` / Actions 50502536094 | 402 | API 404 s tokenem; fallback anonymní `git clone` → „could not read Username“ ⇒ repo `DefiLlama/emissions-adapters` pod tímto jménem **veřejně neexistuje** (smazané/soukromé/přejmenované bez přesměrování) | 3 | **NO_FREE_SOURCE** (změřeno; runner od `1b66401` klasifikuje 404+auth-prompt jako NO_FREE_SOURCE, 403 dál C2_UNMEASURED). H-B dál POZASTAVENO, N +0. Další kontrola ≥ 2026-12-26: C1 stav + hledat nástupce C2 (jiný bezplatný veřejný repozitář vestingových definic) — zdroj zvolit a zapsat před kontrolou |

## Předregistrace nástupce C2 = C2b (2026-12-19 ~20:15Z, autopilot běh #261, PŘED kontrolou ≥ 2026-12-26; bez dat, N +0)
- **C2b = veřejné forky `*/emissions-adapters`** (forky zůstávají veřejné po zneveřejnění/smazání upstreamu a nesou jeho git historii). Spouští se jen když C2 neprojde.
- Pravidlo (kód `pit_source_check.py` blok C2b, 3 nové offline testy, 12 passed): GitHub search `emissions-adapters in:name fork:true` → jen `name == emissions-adapters`, veřejné, pushed_at sestupně, max 5 → anonymní blobless clone → stejné brány jako C2 (licence, ≥ 60 souborů `protocols/`, root commit ≤ 2023-12-31) → výběr: nejvíc souborů, pak nejdřívější root, pak název.
- Verdikty: `CANDIDATE_C2B` (⇒ DODATEK 2 před daty; PIT z commit dat forku je slabší — committer date lze přepsat ⇒ DODATEK 2 musí přidat křížovou kontrolu, např. Wayback C3 / GH Archive push události), `C2B_UNMEASURED` (fail closed), `NO_FREE_SOURCE`.
- Kandidát ≠ GO. Placené zdroje (Messari, Tokenomist, The Tie) vyloučeny rozhodnutím vlastníka 12-14.
