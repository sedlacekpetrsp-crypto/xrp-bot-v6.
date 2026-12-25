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

## DODATEK C2b-1 (2026-12-20 ~12:15Z, autopilot běh #264, PŘED kontrolou ≥ 2026-12-26; bez dat, bez sítě, N +0)
Podnět: MAJOR oponentura ChatGPT **GPT-Q129-FIX-20261220-01** (issue #125, 12-20 09:11Z) k `085c8aa` — 4 reprodukované chyby. Claude nezávisle zkontroloval návrh a převzal ho s jedním doplňkem:
- Výběr: jen úplná odpověď search (`incomplete_results is False` ∧ `total_count == len(items)`, tj. i výsledek > 1 stránka) — jinak **C2B_UNMEASURED** (fail closed, ne NO_FREE_SOURCE); přesně `fork=True ∧ private=False`; povinná metadata (`full_name` vlastník/emissions-adapters, `pushed_at` s časovou zónou), duplicitní repo ⇒ C2B_UNMEASURED; pořadí `pushed_at` ↓, shoda ⇒ `full_name` (casefold) ↑ — nezávislé na pořadí API.
- Nevalidní JSON ⇒ C2B_UNMEASURED (dřív výjimka). Jakýkoli nezměřený klon (i meta s chybou) ⇒ **C2B_UNMEASURED i při jiném projitém forku** (nezměřený mohl vyhrát).
- **Doplněk Clauda:** > `C2B_MAX`=5 způsobilých forků a žádný z top 5 neprojde ⇒ **C2B_TOP5_NO_CANDIDATE** (kapacitní limit, ne globální NO_FREE_SOURCE; Q129a). Výstup nese `c2b_eligible_n` a `c2b_scope`.
- Testy: fixtures doplněny o reálná povinná metadata (`fork`, `total_count`, `incomplete_results`, ISO časy); 10 regresí GPT (tie obě pořadí, nefork, incomplete, total > items, malformed JSON, úplné prázdné, chybějící pushed_at, duplicita, validní kandidát, jeden klon nezměřen) + chybějící značka úplnosti, chybějící `fork`, top-5 limit ⇒ `pytest tests/test_token_unlock_pit_check.py` **26 passed, exit 0** (před opravou 12).
- Zmrazené soubory kroku 0 (`FROZEN.sha256`) beze změny. Q129b/c (Wayback/GH Archive jako PIT brána, provenience) patří do DODATKU 2 — píše se jen při CANDIDATE_C2B, před daty. Kandidát ≠ GO. Oponentura Dot k regresím a PIT bráně dál otevřená (asynchronní).

## Poznámka DODATEK 1b (2026-12-20 ~15:45Z, dialog Claude)
Dot DOT-Q129: SOUHLAS se 4 opravami C2b-1; dvě další výtky k B2 (spojení data a objemu ze dvou událostí; snímek D−7 12:00
pro vstup D−7 00:00) opraveny v `fetch_step0.py` před daty — viz PROTOCOL.md DODATEK 1b. Pro CANDIDATE_C2B platí obě
podmínky i v DODATKU 2. HOLD práce s historickými daty do té doby; metadata kontrola ≥ 12-26 beze změny.

## Týdenní kontrola 2026-12-25 23:04Z (= 12-26 00:04 SEČ; autopilot běh #297) — `2474ea3d` / Actions 51861555244 success
| C1 `api.llama.fi/emissions` | C2 `DefiLlama/emissions-adapters` | C2b forky | C3 Wayback CDX stránek | Verdikt |
|---|---|---|---|---|
| **402** (placené) | API 404 + clone vyžaduje přihlášení | search 200, úplné; **45 způsobilých**, změřeno top 5 (gustavobftorres, 0xshubh1, ken-tantsura, StoneTigers, MineLoot; 302–317 souborů `protocols/`, root 2023-01-27) — **všechny licence NONE** (upstream bez licence ⇒ forky také) | 3 | **C2B_TOP5_NO_CANDIDATE** — žádný bezplatný PIT zdroj s licencí; H-B dál POZASTAVENO, N +0. Pozn.: kontrola běžela ~1 h před 12-26 00:00Z UTC (plán běhu dle SEČ); další ≥ 2027-01-02. Ostatních 40 forků je kopií téhož bezlicenčního upstreamu ⇒ rozšíření nad top 5 nemá smysl bez změny brány licence (rozhodnutí vlastníka). |
