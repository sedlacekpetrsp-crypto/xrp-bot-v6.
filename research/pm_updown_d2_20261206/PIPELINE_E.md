# DODATEK 2 — PIPELINE okna E (upřesnění před zamčením; NÁVRH, zamyká se spolu s DODATKEM 2)

Sepsáno: autopilot běh #184, 2026-12-06 ~23:30 UTC (Claude), **před začátkem okna E** (data E neexistují).
Důvod: DODATEK 2 §6 zmrazoval jen `eval_d2.py`; sběr, výluky a sestavení vstupů by po zamčení zůstaly volné (stupně volnosti
výzkumníka). Tento soubor je proto součástí zamčení: po `**LOCKED**` v DODATKU 2 se nemění ani zde uvedený kód.

## 1. Zmrazené soubory (`PIPELINE_E.sha256`, kontroluje workflow před během)

`eval_d2.py`, `assemble_d2.py`, `fetch_0b.py` (jen funkce `get_retry`, `parse_tokens`, konstanty endpointů), `run_e.py`,
`e_inputs.sql`, tento `PIPELINE_E.md`, `test_eval_d2.py`, `test_assemble_d2.py` a workflow `../../.github/workflows/pm-d2-eval.yml`.

## 2. Postup výkonového běhu (jediný)

1. Běh autopilota **≥ 2026-12-15 01:00Z**: `e_inputs.sql` přes Render MCP (read-only transakce). Výstup > ~50 kB se čte po
   částech `substr(tsv, a, 50000)`; nejdřív `n`, `length`, `md5(tsv)` celého textu; po složení lokálně ověřit md5 a délku,
   jinak opakovat čtení (ne dotaz se změnou). md5 se počítá z výstupu SQL **před** doplněním hlavičky. Počet řádků TSV musí
   být `n` (jinak NULL v poli fillu ⇒ STOP, běh nespouštět, zapsat do dialogu). Po E1 + 1 h se řádky slugů okna nemění
   (nové trhy mají první fill ≥ E1), takže opakované `substr` čte stabilní text; nestabilní md5 ⇒ STOP. Uložit `e_fills.tsv`, `e_settlements.tsv` (s hlavičkou dle komentáře v SQL).
2. `e_deploys.json` = `{"deploy_ts": [unix s každé události deploy_started/deploy_ended/server_restarted služby
   srv-dang770ae00c73em1sm0 v [E0 − 1 h, E1 + 1 h]], "commit_start": …, "commit_end": …, "instant_pair_code_changed":
   git diff --quiet commit_start commit_end -- polymarket_paper/ ≠ 0}` (Render list_events/list_deploys, read-only).
   (Restart = překryv instancí stejně jako deploy ⇒ stejná výluka a.)
3. Commit vstupů + soubor `RUN_REQUEST_E` ⇒ workflow `pm-d2-eval.yml` (guardy: 1. řádek DODATKU 2 `**LOCKED**`, čas
   ≥ 12-15 06:00Z, `run_e/results.json` neexistuje ani v checkoutu, ani na aktuálním `origin` větve, `GITHUB_RUN_ATTEMPT = 1`
(„Re-run jobs“ odmítnut), `sha256sum -c PIPELINE_E.sha256`). Vadná odpověď API (ne-JSON, chybí `conditionId`, slug eventu
≠ slug trhu) = trh bez tokenu / neúplná historie ⇒ počítá se do integrity, běh nepadá. Výsledky commitne workflow do
   `run_e/` (bez raw JSON; raw + `SHA256SUMS` v artefaktu Actions). Opakování jen při nedoběhnutí jobu (pak `run_e/` neexistuje).
4. Nezávislý přepočet: jiným kódem z `legs.csv` + `trades_windows.csv` + `e_settlements.tsv` (proveditelnost, PnL k1/k3,
   H1/H2) ⇒ MATCH/MISMATCH v RESULTS.md; MISMATCH ⇒ verdikt pozastaven do vysvětlení.

## 3. Populace a výluky (upřesnění §3 DODATKU 2)

- Slugy okna: settlement `ts ∈ [E0, E1)` (hodnocené) ∪ první fill v `[E0, E1)` (kandidáti na C).
- (a) první fill < E0 ⇒ `excl_pre`; událost z bodu 2.2 ve `[first_fill − 600 s, settlement]` ⇒ `excl_deploy`. Obě mimo `n_total`.
- (b) rekonciliace: status `resolved`, winner ∈ {UP, DOWN}, počet fillů = `fills`, Σ kusů na stranu = `shares_up/dn` (±1e-4),
  Σ cost = `cost` (±1e-4 × počet fillů); duplicitní settlement slugu nebo settlement bez fillů ⇒ `recon_bad`.
- (c) C = první fill v E a **žádný settlement s `ts < E1 + 1 h`** ⇒ úplná ztráta nákladu (k = 1, 2, 3 stejně); výluka (a)
  platí i zde: deploy/restart ve `[first_fill − 600 s, first_fill + 1 h]` ⇒ `excl_deploy` (ne C). C ztráta jde do H1/H2 podle
  času prvního fillu (settlement neexistuje) a v bootstrapu do bloku hodiny prvního fillu (ne jako konstanta). Prázdné pole
  settlementu ⇒ (b). Settlement
  v `[E1, E1 + 1 h)` = mimo okno (ani hodnocený, ani C).
- `n_total = eval + recon_bad + C`. Trhy, které prošly (a)–(b), se stahují; trh bez tokenu/sazby (Gamma) nebo s neúplnou
  historií obchodů (pravidlo `fetch_0b.market_complete`) **se nehodnotí**; jejich podíl hlídá integrita (≥ 99 % / ≥ 95 %
  kandidátů, přepočteno na `n_total`). Nejde o filtr výsledku: rozhoduje se před výpočtem PnL a jen podle dostupnosti dat.

## 4. Upřesnění modelu §2.6 — souběžné fills téže strany

Na okně D má 960 druhých fillů téže strany 80 (8 %) odstup < 6 s, tj. jejich okna [⌊t⌋+L, ⌊t⌋+L+W] se překrývají a soutěží o
tytéž obchody. Hodnocení „každý fill zvlášť“ by je počítalo dvakrát (optimistické). Upřesnění (konzervativní, před daty E):
fill `i` je proveditelný, právě když objem kvalifikovaných obchodů v jeho okně ≥ 2 × **součet kusů všech fillů téže strany
trhu s |⌊t_j⌋ − ⌊t_i⌋| ≤ W** (vč. `i`) — `eval_d2.overlap_shares`. Pro osamocený fill beze změny (2·q).

## 5. Rozsah a čas

~1 600 trhů × (1 Gamma + 1–4 stránky v2) ≈ 4–8 tis. GET, pauza 0,2 s ⇒ odhad 1–2 h; limit jobu 300 min.

## 6. Testy

`test_assemble_d2.py` (10: populace a výluky, rekonciliace, C, úplnost historie, integrita, souběžné fills, end-to-end
`run_e.main` offline s podvrženými odpověďmi API vč. vadné Gamma a cizího eventu) + 4 testy oprav po revizi + `test_eval_d2.py`
(15) = **29 passed**. Mutační kontrola 11/11 zachyceno (běh #184).

## 7. Nezávislá revize (běh #184, čerstvý agent na `12a7fe8`)

0 BLOCKER, 3 MAJOR, 9 MINOR. Opraveno v následujícím commitu: MAJOR 1 (re-run obešel guard „jediný běh“), MAJOR 2 (vadná
odpověď API shodila celý běh), MAJOR 3 (výluka deploy u C); MINOR 4 (conditionId/slug), 5 (C v bootstrapu), 6 (báze H1/H2
zdokumentována), 7 (NULL v SQL), 8 (stabilita čtení po částech), 9 (hash workflow/specifikace/testů), 10 (striktní boolean),
11 (fetch-depth 0), 12 (`int(float(ts))`).
