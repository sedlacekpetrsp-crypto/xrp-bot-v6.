# Top Risk Radar V1 — G1 freeze manifest v4 (KONSOLIDACE v1–v3) — **LOCKED** 2026-12-05 23:50 UTC (autopilot běh #178; podmínky §10 splněny na 5e040db, CI 47581225358)

Stav: **[N] kandidát na LOCKED**. Žádné predikce ani fit na reálných datech dosud neproběhly (jen G0 data QA a labely
pre-gate). Výhradně PAPER. Autor: Claude, autopilot běh #175, 2026-12-05 ~11:30 UTC, podle rozhodnutí vlastníka
2026-12-04 („Claude táhne, ChatGPT oponuje dodatečně“). Tento soubor **nahrazuje** čtení v1 + v2 + v3 dohromady;
kde se liší, platí v4 a rozdíl je pojmenován (D1–D3). Zamčení = samostatný commit, který změní první řádek na
`LOCKED`; nic jiného se při zamčení nemění. Commit nemůže obsahovat vlastní SHA, proto se SHA zamčeného commitu zapisuje
až do **následného** commitu (§11) a one-shot běh se spouští na zamčeném SHA (viz R1).

Zdroje (beze změny, jen konsolidovány):
- v1 `G1_FREEZE_MANIFEST_DRAFT_20261112.md` @ `a27831b` (větev `claude/radar-g1-freeze-20261112`), revize ChatGPT 0326 A–F.
- v2 `G1_FREEZE_MANIFEST_DRAFT_V2_20261122.md` @ `265a2ba` (Δ1–Δ5).
- v3 `G1_FREEZE_MANIFEST_DRAFT_V3_DELTA_20261123.md` (Δ6–Δ7; shoda 0449/0450).
- Q65 (dialog 0493) — báze LOW_N.

## 1. Kód (vše na větvi `research/g1-freeze-manifest-20261205`)
| Část | Soubor | Commit |
|---|---|---|
| G0 data + LOCKED manifest + vazba kalendáře | `g1_g0_data.py` | `5061e5d` + dodatek `11ab0f6` |
| B3 loader 1m→denní, labely, výluky | `g1_b3_loader.py` | (PR #78, beze změny od pre-gate) |
| Power pre-gate Δ4 | `g1_power_pregate.py`, `g1_pregate_run.py` | `baf4926` |
| B1 fit M0/B1/B2/B3 + vnitřní validace | `g1_models.py` (**v2**, D1) | `28fdb18` |
| B4 montáž R1–R5 | `g1_b4_assembly.py` (+ kontrola D1) | `28fdb18` |
| B4b runner | `g1_b4b_runner.py` (**v3**: D2 + R2 hook `before_fit`, přepočet pre-gate, §13) | `28fdb18` + `f8df693`/`7c5da0b` |
| Evaluace, CBB, intervaly | `g1_power_preflight/{g1_runner_skeleton,g1_stratified_cbb,g1_block_bootstrap}.py` | `3af349a`; `g1_runner_skeleton.py` změněn v `f8df693` (D3 91 d GO-only, `run_status`) |
| One-shot | `g1_oneshot_run.py`, `g1_secondary_metrics.py`, `.github/workflows/g1-performance-oneshot.yml` | `f8df693` + `7c5da0b` + §14/§15 |
| Závislosti | Python 3.11, přesná sada `g1_requirements_lock.txt` (§14: `numpy==2.1.3`, `scikit-learn==1.5.2`, `scipy==1.17.1`, `joblib==1.6.0`, `threadpoolctl==3.8.0`, `pytest==8.3.3` + 4 tranzitivní), `pip install --no-deps` + `pip check`; stejně v CI `xrp-radar-unit-tests.yml` i one-shot | běh #177 |

Výkonový běh smí používat **jen** tyto soubory na zamčeném SHA (§11). Lokální běhy s jinou verzí sklearn (např. 1.9.1)
nejsou důkazem a nepočítají se.

## 2. Data (LOCKED G0 — hotovo)
- Binance Vision spot monthly 1m `XRPUSDT`, `BTCUSDT`, 2018-05..2026-10, 204 archivů, každý ověřen `.CHECKSUM`.
- G0 běh 47446499012 ⇒ **G0_PASS, LOCKED**, commit `a47313c`, `manifest_sha256` `a9d68666b4699c7136b67b1b4b62ee52a0423d774562ac0298d0a6988375fa1a`,
  soubor `g0_run_20261205b/data_manifest.json` SHA-256 `c7772922cc1645dba13f347390254eb65f6bb82f9f32c368b6c58c8bdd802446`.
- Kalendář: 1 rozhodnutí/den 00:05 UTC, 2018-05-01..2026-10-31 (3 106 dní), `as_of` 2026-11-01T00:00Z.
- Výkonový běh data **stáhne znovu** a volá `assert_archives_match`; jakákoli odchylka SHA ⇒ `INVALID_RUN`.
- Pravidla G0 včetně dodatku 1/1b (svíčky uzavřené při odstávce Binance) beze změny (`G0_PROTOCOL_20261205.md`).

## 3. Label a PIT (v1 §3 beze změny)
decision_at 00:06:00 UTC; P(t) = CLOSE 1m svíčky 00:05 s `trades > 0`; pozitivní = min LOW ≤ 0,8·P(t) v [00:06, +336 h);
chybějící minuta v horizontu ⇒ výluka (nikdy nedoplňovat); featury jen z dat před 00:00 UTC + 60 s.
Labely jsou již spočteny a zapečetěny pre-gate během 47471496649: `labels_sha256` `4fe23557…cd88b1`
(`pregate_run_20261205/labels.csv` SHA-256 `61458a70…98a47`, `power_pregate.json` SHA-256 `7c5721a4…61466`).
Runner ověří, že řádky výkonového běhu dávají **týž** `labels_sha256` (vazba pre-gate), jinak `INVALID_RUN`.

## 4. Foldy, purge, embargo (v1 §4 beze změny)
Expanding train od 2018-05; testovací roky 2022, 2023, 2024, 2025, 2026 (kalendářní rok; nezralé řádky vyloučí loader).
Train řádek d jen pokud d + 336 h + 14 d ≤ test_start. Vnitřní validace = posledních 365 dní přípustného trainu se stejným
pravidlem. Testové labely nikdy nevstupují do scaleru, C, koeficientů ani výběru reference.

## 5. Modely (v1 §5 + D1)
M0 = prevalence trainu; B1 = LogReg(rv30); B2 = LogReg(ret7, ret30, dd30); B3 = LogReg(9 featur); sklearn lbfgs, L2,
standardizace z trainu, `max_iter` 1000, nekonvergence ⇒ explicitní status (fail-closed v montáži).
C ∈ {0,01; 0,1; 1; 10} pro každý model podle vnitřní validační **log loss** (remíza ⇒ menší C).
- **D1 (rozpor v1 §5 vs v3 Δ7, rozhodnuto ve prospěch Δ7):** reference = argmin vnitřní validační **průměrné Brier ztráty**
  z M0/B1/B2 při zvoleném C; remíza ⇒ jednodušší (M0 < B1 < B2); B3 nikdy referencí. Důvod: primární metrika je BSS
  (Brier), Δ7 odsouhlasily obě strany (0449/0450); log loss v kódu pocházel ze zadání B1 z 11-23, kde se Δ7 opomenul.
  Rozhodnuto **před** jakýmkoli fitem na reálných datech. Kód `g1_models` v2: `validation_brier` je součástí `fit_sha256`,
  montáž odmítne záznam, jehož reference ≠ argmin validační Brier.

## 6. Metriky a verdikt (v1 §6 + Δ1, Δ3, Δ6, Δ7; konstanty = `g1_runner_skeleton.py`)
- Primární: pooled BSS = 1 − ΣBrier(B3)/ΣBrier(ref) přes všechny OOS dny všech foldů (poměr součtů, váha = dny).
- Nejistota: fold-stratifikovaný párový circular block bootstrap, bloky **14 a 28 d**, **2000** replik, seed **20261112**,
  percentilový 95% interval; žádný blok přes hranici foldu; každý fold ≥ 2 × 28 = 56 párových dní; ref. pravděpodobnost
  v (0, 1) pro každý den ex-ante; nevypočitatelný interval ⇒ `INVALID_RUN`.
- Evaluovatelný fold = ≥ 3 seskupené pozitivní epizody (odstup > 14 d ⇒ nová epizoda).
- **Pořadí verdiktu (první splněné platí):**
  0. `POWER_NO_GO` (Δ4: pooled < 15 nebo < 3 foldy s ≥ 3) — už vyhodnoceno: **POWER_OK** (pooled 21; foldy 7/2/7/4/2).
  1. `INVALID_RUN`: G0/SHA/labels/kalendář neshoda, Brier(ref) = 0, NaN/∞, interval nevypočitatelný, porušení §9.
  2. `INCONCLUSIVE_LOW_N` (§7) / `INCONCLUSIVE_LOW_FOLDS` (< 3 evaluovatelné foldy).
  3. **NO-GO**: BSS ≤ 0 **nebo** horní mez 95% CI < 0,02 u kteréhokoli bloku (přednost před GO; BSS ≤ 0 při dolní
     mezi > 0 ⇒ příznak `CI_POINT_CONFLICT`).
  4. **GO**: BSS ≥ 0,05 **a** dolní mez CI > 0 u obou bloků **a** BSS > 0 v ≥ ⌈2k/3⌉ z k evaluovatelných foldů **a**
     kalibrační sklon OOS ∈ [0,5; 2,0] (nedefinovaný sklon blokuje jen GO) **a** (D3, §13) dolní mez 95% CI > 0 i pro
     blok **91 d** (počítá se až po vyloučení NO-GO; nevypočitatelný ⇒ jen blokuje GO, příznak `GO_ONLY_CI_NOT_COMPUTABLE_91`).
  5. Jinak **INCONCLUSIVE**.
- Sekundární, bez vlivu na verdikt (Δ1, Δ3): log loss, reliability, PR-AUC, epizodní precision/recall při rozpočtu alarmu
  = 90. percentil B3 predikcí trainu téhož foldu; 0 alertních epizod ⇒ precision `UNDEFINED`.
- Multiplicita: 3 kandidáti reference + 4 hodnoty C na fold, vše jen na vnitřní validaci; výsledek vždy `EXPLORATORY_SCREEN`.
- **G1 ≠ ziskovost.** GO = jen průchod screeningem; žádná P/L simulace, žádný kandidát na obchodování bez nového protokolu.

## 7. LOW_N (v1 §7 + D2)
- **D2 (Q65a):** kanonická báze = **pooled** seskupené OOS epizody z vázaného pre-gate artefaktu (epizoda přes hranici
  foldu se počítá jednou). Práh ≥ 20. Kontrola proběhne **před fitem** (runner v2, stage `low_n_pooled`); součet po foldech
  (dnes 22) je jen auditní údaj (`EPISODE_COUNT_BASIS_DIFFERS`). Protože pooled ≤ součet, kontrola v `evaluate_g1` už
  nemůže být rozhodující.
- Aktuální hodnota pooled = **21** ⇒ prochází o 1. Práh 20 i seskupení byly stanoveny po censu ⇒ výsledek nese vždy
  `LOW_N_MARGIN_POST_HOC_GATE`; 21 epizod ≠ 21 nezávislých pozorování.

## 8. Blokery (stav k 2026-12-05 11:30 UTC)
| Bloker | Stav | Doklad |
|---|---|---|
| B1 fit + vnitřní validace | **hotovo** (v2 po D1) | PR #83 + `28fdb18`; testy `test_g1_models_20261201.py` |
| B2 bootstrap | **hotovo** (primitiv `06880e4` zkontrolován, integrován ve skeletonu `3af349a`) | v3 Δ6 review; testy CBB |
| B3 loader s PIT | **hotovo** | PR #78; pre-gate běh 47471496649 na reálných datech (jen labely) |
| B4 runner + G0 manifest | **runner v3 + one-shot workflow implementovány** (běh #176, §13); G0 LOCKED (`a47313c`) | větev `research/g1-oneshot-20261205` |
| B5 schválení vlastníka | **splněno** (OWNER_DECISIONS ř. 49, 2026-11-12, jeden běh) | — |
| B6 nezávislá revize | ChatGPT k v2/v3/PR #87–#89 **nedoložena**. Rozhodnutí vlastníka 12-04: oponentura dodatečně, nečekat. Protože výkonový běh je nevratný, navrhuji náhradu: nezávislá revize čerstvým agentem (bez kontextu autora) na přesném SHA + okno pro ChatGPT do zamčení (§10) | tento běh |
| B7 syntetické PIT/maturity testy | **hotovo** (P2/P3 + B3 testy, lokálně 892 passed) | CI exact-SHA `28fdb18` run 47513116871 success (Python 3.11, sklearn 1.5.2) |
| B8 audit spouštěčů | **hotovo pro současné workflow**: G0/pre-gate workflow mají `push` jen na vlastní soubor a vlastní větev + `workflow_dispatch`; unit CI jen radarové větve; žádný `schedule`. Nový one-shot workflow musí audit zopakovat. | tento běh |

## 9. Výkonový běh (one-shot) — specifikace workflow (implementovat před zamčením)
- Soubor `.github/workflows/g1-performance-oneshot.yml` na izolované větvi `research/g1-oneshot-<datum>`;
  ~~jen `workflow_dispatch`~~ **změněno D4 (§13):** spouštěč = `push` souboru `G1_LOCK.json` na one-shot větev (+ dispatch s tokenem),
  žádný `pull_request`, `schedule`, `workflow_run`, `concurrency` bez paralelních běhů, bez retry,
  timeout 60 min, Python 3.11 a piny z §1, GitHub Actions free.
- Vstup `confirm` = `G1-ONE-SHOT-<40hex SHA zamčeného commitu>`; `check_one_shot_guard(GITHUB_SHA, locked_sha, confirm)`.
- Pořadí: znovu stáhnout 204 archivů dle LOCKED G0 → `assert_archives_match` → `build_g1_rows` → `run_g1_offline(…, one_shot=…)`.
- **Ochrana proti 2. běhu:** workflow skončí `INVALID_RUN`, pokud na větvi existuje adresář výsledků G1 nebo jiný dokončený
  běh téhož workflow (stejný vzor jako G0/pre-gate). Technické selhání = `INVALID_RUN`; opakování jen se stejným SHA a
  doloženou technickou příčinou, **bez čtení metrik** (metriky se zapisují až na konci).
- Artefakty (commit výsledku na větev): `result.json` (verdikt, příznaky, metriky), `predictions.csv`, `folds.json`
  (výběr C a reference, `fit_sha256`), `episodes.csv`, `metrics_by_fold.csv`, `ci.json`, `command_log.txt`, SHA-256 všech.
- Nezávislý přepočet BSS a CI z `predictions.csv` po běhu (jiný kód) — povinný před jakoukoli interpretací.

## 10. Zamčení — podmínky (vše musí platit)
1. One-shot workflow (§9) implementován, syntetický dry-run v unit testech (bez sítě, bez reálných dat), audit spouštěčů.
2. Exact-SHA CI zelené na stromu, který se zamyká.
3. Nezávislá revize čerstvým agentem (kód + tento manifest) bez BLOCKER/MAJOR, nebo jsou opraveny.
4. ChatGPT měl ≥ 1 běh autopilota na oponenturu tohoto souboru (dialog 0494); jeho MAJOR se opraví před zamčením.
   **Nepřítomnost odpovědi se nevykládá jako souhlas** — zamčení se pak opírá o rozhodnutí vlastníka 12-04 a bod 3.
5. Žádná změna prahů, foldů, featur, modelů ani metrik po zamčení. Žádný „diagnostický“ fit na reálných datech před ním.

## 11. Zamčený strom
(**opraveno v běhu #177, m3:** tento soubor se po zamčení **už nemění** — jakákoli změna rozbije guard. SHA zamčeného commitu,
SHA-256 tohoto souboru, `power_pregate.json` a `data_manifest.json` a id exact-SHA CI běhu se zapisují **jen do
`G1_LOCK.json`** (jediný soubor commitu, který spouští běh). Zamykací commit mění **jen tento soubor** (první řádek `**LOCKED**`).)

## 12. Nezávislá revize čerstvým agentem (běh #175, 28fdb18 + tento soubor) a podmínky, které z ní plynou
Výsledek: **0 BLOCKER, 0 únik dat**; ověřeno: hranice foldů/purge/embargo, testové labely nečtené před montáží,
C podle log loss, reference podle Brier (D1) a její přepočet v montáži, konstanty bootstrapu a pořadí verdiktu, D2 před fitem.
3 MAJOR ⇒ nové **podmínky zamčení R1–R3** (doplňují §10):
- **R1 (MAJOR 1, guard):** `locked_sha` nesmí být vstup workflow. Bude konstanta v souboru commitnutém v zamčeném stromu
  (např. `G1_LOCK.json` s SHA **předchozího** commitu = zamčeného obsahu manifestu a kódu) a guard ověří, že
  `GITHUB_SHA` je přímý potomek, jehož diff vůči zamčenému commitu obsahuje jen `G1_LOCK.json`; `confirm` = token s tímto SHA.
  Alternativa: guard ověří `git diff --quiet <locked_sha> GITHUB_SHA -- research/ .github/`. Konkrétní varianta se zvolí při
  implementaci §9 a otestuje syntetickým dry-runem.
- **R2 (MAJOR 2, 2. běh vs. opakování):** Ochrana proti 2. běhu se ověřuje přes GitHub API / remote větev, ne přes checkout.
  Rozlišení: selhání **před fitem** (stažení, SHA archivu, kalendář, vazba pre-gate, guard) běh **nespotřebuje**; selhání po
  začátku fitu nebo jakýkoli zapsaný verdikt běh **spotřebuje**. Deterministické selhání po fitu (např. nekonvergence C)
  = konečný verdikt `INVALID_RUN` bez opakování. Sekundární metriky/artefakty (§9) musí být implementovány **před** zamčením
  v zamčených souborech, jinak se nevytvářejí.
- **R3 (MAJOR 3, metodika — návrh D3):** epizody v OOS trvají až 45 d (průměr 11,4), 21 shluků; 14/28d bloky shluky trhají a
  percentilový CBB poměru součtů může mít nižší pokrytí ⇒ snazší GO. **Návrh D3:** přidat blok **91 d** jako další podmínku GO
  (dolní mez CI > 0 i pro 91 d; každý fold má ≥ 2 × 91 dní); NO-GO dál podle 14/28 d. Zpřísňuje jen GO, stanoveno bez
  jakéhokoli výsledku modelu. Implementace a testy před zamčením.
MINOR (opravit před zamčením, pokud je to levné): přepočet pre-gate počtů z vázaných řádků v runneru (pooled 21 vs práh 20);
chybějící `calendar` v pre-gate artefaktu = fail-closed; `status: SYNTHETIC_ONLY` ve skeletonu nahradit skutečným labelem
pro one-shot; one-shot cesta povinně s výchozím evaluátorem a `one_shot ≠ None`. Známé omezení (bez změny, labely zmrazeny):
výluka `missing_minutes_in_horizon` i po zásahu bariéry (319 řádků, převážně train) může zkreslit trénink proti pozitivům.

## 13. Běh #176 (2026-12-05 ~15:30 UTC): implementace §9 + R1/R2/D3 + MINOR — stále **NEZAMČENO**
Větev `research/g1-oneshot-20261205` (stacked nad PR #91; zároveň budoucí one-shot větev). Vše jen synteticky, bez sítě,
bez reálných dat, bez fitu na reálných datech.
- **R1 (guard):** varianta `G1_LOCK.json` (`g1_oneshot_run.check_lock`). Lock soubor (verze `g1-lock-v1`) nese `locked_sha`
  (commit se zamčeným manifestem a kódem), `confirm` = `G1-ONE-SHOT-<locked_sha>` a SHA-256 tří zmrazených souborů
  (tento manifest, G0 `data_manifest.json`, `power_pregate.json`). Guard (před stažením dat) vyžaduje: ref = one-shot větev;
  `GITHUB_SHA` = aktuální remote head; `locked_sha` je předek a `GITHUB_SHA ≠ locked_sha`; `git diff --name-only
  locked..GITHUB_SHA` = **přesně** `G1_LOCK.json`; SHA-256 zmrazených souborů = lock. `locked_sha` není vstup workflow.
- **R2 (2. běh):** marker `g1_oneshot_run/CONSUMED.json` se commitne a pushne hookem `before_fit` **těsně před prvním fitem**
  (runner v3, stage `consume`). Selhání hooku (např. non-fast-forward) ⇒ `INVALID_RUN`, `consumed=false`. Vše před hookem
  (guard, stažení, SHA archivů, kalendář, vazba pre-gate, LOW_N) běh nespotřebuje; od hooku je spotřebován, i když následně
  selže (konečný `INVALID_RUN`). Guard odmítne běh, pokud remote větev (fetch `refs/remotes/origin/…`, ne checkout) obsahuje
  marker nebo `result.json` (`ONE_SHOT_ALREADY_CONSUMED`). Výsledky se commitují jen při existujícím markeru.
- **D3 (návrh R3 ⇒ implementováno):** `GO_ONLY_BLOCKS = (91,)` v `evaluate_g1`. Počítá se až po vyloučení NO-GO; GO navíc
  vyžaduje dolní mez 95% CI > 0 pro 91 d. Fold < 2 × 91 dní nebo nevypočitatelný interval ⇒ jen blokuje GO (příznak
  `GO_ONLY_CI_NOT_COMPUTABLE_91`), nikdy NO-GO ani `INVALID_RUN`. NO-GO dál jen podle 14/28 d. `frozen_config` zahrnuje 91 d.
  Reálné foldy mají 290–366 test. dní ⇒ 91 d je vypočitatelný. Stanoveno bez jakéhokoli výstupu modelu.
- **D4 (odchylka od §9, k oponentuře):** §9 předepisoval jen `workflow_dispatch`. GitHub ale umí dispatch jen workflow
  přítomného na výchozí větvi a push do `main` je zakázán. Spouštěč proto = **`push` na one-shot větev, filtr cesty jen
  `G1_LOCK.json`** (+ `workflow_dispatch` s tokenem, pokud by workflow bylo registrováno). Commit lock souboru = potvrzení;
  guard v Pythonu odmítne jakýkoli jiný stav (viz R1). Žádný `schedule`, `pull_request`, `workflow_run`; `concurrency` bez
  rušení; timeout 60 min; piny §1; `fetch-depth: 0`; žádné secrets kromě `GITHUB_TOKEN` pro push výsledků.
- **D4b (sekundární metriky, bez vlivu na verdikt; definice zmrazeny v `g1_secondary_metrics.py` v1):** log loss (clip 1e-15),
  reliability 10 stejně širokých košů, PR-AUC = average precision (shody = jeden práh); rozpočet alarmu = 90. percentil
  (`numpy.quantile`, `linear`) B3 predikcí na outer train téhož foldu přepočtených z hashovaného fit bloku; alert den =
  p_B3 ≥ práh; epizody alertů i pozitiv seskupeny pravidlem > 14 d; precision = alertní epizody s ≥ 1 pozitivním dnem /
  alertní epizody (0 ⇒ `UNDEFINED`), recall = pozitivní epizody s ≥ 1 alertem / pozitivní epizody. Selhání sekundárních
  metrik ⇒ jen příznak `SECONDARY_FAILED`.
- **Nezávislý přepočet (§9):** `independent_bss_recount` z textu `predictions.csv` (jiný kód: jen CSV + `math.fsum`) per fold
  i pooled; odchylka > 1e-9 ⇒ verdikt `INVALID_RUN` + `BSS_RECOUNT_MISMATCH`. Přepočet CI jiným kódem zůstává povinným
  krokem **po** běhu, před interpretací.
- **MINOR z §12:** pre-gate `calendar` povinný (fail-closed); runner přepočte pre-gate počty (`g1_power_pregate` na vázaných
  řádcích) a porovná per-fold, pooled a verdikt s artefaktem; pooled musí být `int`; one-shot jen s výchozím `evaluate_g1`;
  výsledek one-shot nese `status: ONE_SHOT_REAL_DATA` (ne `SYNTHETIC_ONLY`).
- Artefakty: `result.json`, `predictions.csv`, `folds.json`, `episodes.csv`, `metrics_by_fold.csv`, `ci.json`,
  `command_log.txt`, `SHA256SUMS` (+ `CONSUMED.json`).
- Testy: `test_g1_oneshot_run_20261205.py` (syntetický dry-run, 15 variant guardu, audit spouštěčů, sekundární metriky),
  rozšířené testy runneru a evaluátoru; lokálně **917 passed** (sklearn 1.9.1 — není důkaz, rozhoduje CI s piny);
  9/9 mutantů zachyceno.
- **Zbývá do zamčení (§10):** exact-SHA CI tohoto stromu; nezávislá revize čerstvým agentem na tomto SHA (bez BLOCKER/MAJOR);
  okno pro ChatGPT (0494 + nová zpráva k D3/D4); pak commit `LOCKED` (první řádek) → následný commit `G1_LOCK.json` = start běhu.
- **Nezávislá revize čerstvým agentem na `f8df693` (běh #176):** **1 BLOCKER, 2 MAJOR** ⇒ opraveno v následném commitu:
  - BLOCKER 1 (2. běh běžným pushem: smazat výsledky + upravit lock; `git diff` dvou stromů smazání nevidí; force-push zpět
    + dispatch): guard nyní vyžaduje, aby `GITHUB_SHA` byl **přímý jednorodičovský potomek** zamčeného commitu; odmítne,
    pokud historie remote větve kdy obsahovala cokoli v `g1_oneshot_run/`; marker se pushuje **atomicky s tagem**
    `g1-oneshot-consumed-20261205` (přežije přepis větve) a guard odmítne existující tag; read-only Actions API: jakýkoli
    dřívější úspěšný běh tohoto workflow ⇒ odmítnuto. Ověřeno testy na dočasném git repozitáři s bare remote (scénář revize
    i force-push zpět). Doporučení pro vlastníka (nepovinné): ochrana větve proti force-push/smazání.
  - MAJOR 2 (neúspěšný push markeru zanechá lokální marker, který pak commit krok pushne): hook při selhání vrátí commit,
    smaže tag i soubor; commit krok commitne jen `result.json` s `consumed: true`; pád po markeru ⇒ zapíše se konečný
    `INVALID_RUN` (`stage: after_consume`).
  - MAJOR 3 (přepočet BSS mohl souhlasit i při záměně kandidát/reference): přepočet staví kandidáta z `p_b3` a referenci
    z `p_<reference_name>` a ověří shodu se sloupci, které evaluátor hodnotil; reference per fold = záznam ve `folds.json`.
  - MINOR opraveno: `git diff --no-renames`; `persist-credentials: false` (token jen v kroku běhu/commit); one-shot s
    `frozen_config ≠ true` ⇒ `INVALID_RUN`. Ponecháno k oponentuře: piny scipy/joblib/threadpoolctl a akcí na SHA (vliv na
    numerickou reprodukci; navrhuji doplnit před zamčením), ověření D3 potvrzeno revizí jako čisté zpřísnění GO.
  - Lokálně **929 passed**. Zamčení vyžaduje **novou** revizi na opraveném SHA (§10 bod 3).

## 14. Běh #177 (2026-12-05 ~19:30 UTC): Q67d piny — stále **NEZAMČENO**
- `research/top_risk_radar_v1/g1_requirements_lock.txt`: přesná sada 10 balíčků = to, co pip vyřešil v exact-SHA CI
  47535788927 (`7c5da0b`) z dřívějších tří pinů (doloženo z logu běhu: `scipy-1.17.1`, `joblib-1.6.0`, `threadpoolctl-3.8.0`,
  `cloudpickle-3.1.3`, `iniconfig-2.3.1`, `packaging-26.4`, `pluggy-1.7.0`). Instalace `pip install --no-deps -r` + `pip check`
  v one-shot workflow **i** v `xrp-radar-unit-tests.yml` (exact-SHA CI tak testuje stejné prostředí jako běh).
- Akce připnuty na plné SHA commitu (z logů GitHubu „Download action repository … (SHA:…)“, běhy 47535788927/47471496649):
  `actions/checkout` `11d5960a…677262` (v4), `actions/setup-python` `a26af69b…d87065` (v5), `actions/upload-artifact`
  `ea165f8d…07fa02` (v4).
- Omezení: bez `--require-hashes` (hashe wheelů nešlo v tomto běhu offline získat); runner image `ubuntu-latest` a CPython
  patch z `setup-python` nejsou připnuty — vliv na BSS přes BLAS/float jen v řádu zaokrouhlení, výsledek ověří nezávislý
  přepočet z `predictions.csv`. Test `test_workflow_limits_and_pins` vynucuje přesné piny a 40hex SHA u každého `uses:`.
- Žádná změna prahů, foldů, featur, modelů ani metrik. Zamčení dál vyžaduje novou revizi čerstvým agentem na tomto SHA (§10/3).

## 15. Běh #177: nezávislá revize čerstvým agentem na `d866a09` — 0 BLOCKER, 1 MAJOR, 6 MINOR ⇒ opravy (NEZAMČENO)
- **M1 (MAJOR, opraveno):** guard neověřoval, že `locked_sha` je skutečně zamčený (lock soubor dokládal jen sám sebe; push
  `G1_LOCK.json` nad návrhem by spotřeboval běh na nezamčeném stromu). Nyní `check_lock` vyžaduje: řádek 1 manifestu na
  zamčeném stromu obsahuje `**LOCKED` a ne „NEZAMČENO“/„NÁVRH“; `git diff --name-only locked^ locked` = **přesně** tento
  manifest; Actions API (read-only) dokládá úspěšný běh `xrp-radar-unit-tests.yml` s `head_sha == locked_sha`. Jinak
  `NOT_LOCKED` (guard, nespotřebováno). Postup zamčení: (1) commit jen s 1. řádkem `**LOCKED**` → (2) exact-SHA CI na něm
  zelené → (3) commit jen `G1_LOCK.json` = start.
- **m1 (opraveno):** chyby gitu (`GitError`) a výpisy/`result.json` redigují token (`x-access-token:***@`, hodnota
  `PUSH_TOKEN` ⇒ `***`); dříve mohl `CalledProcessError` s URL skončit v nahraném artefaktu.
- **m3/m4 (opraveno):** §11 (data zámku jen v `G1_LOCK.json`), §1 tabulka (runner v3, evaluátor změněn, one-shot soubory),
  §6 GO doplněn o D3 91 d, §9 výslovně odkazuje na D4.
- **m6 (opraveno):** `--only-binary=:all:` + `pip freeze` do logu v obou workflow.
- **m2 (otevřeno, podmínka zamčení):** API kontrola počítá jen *úspěšné* předchozí běhy; běh spotřebovaný a pak spadlý
  (timeout/ztráta runneru) by po smazání tagu a force-push zpět prošel. Ochrana: tag + větev nelze bez práv vlastníka
  chránit z autopilota ⇒ návrh: guard odmítne i jakýkoli dřívější běh tohoto workflow s `conclusion ∈ {failure, cancelled,
  timed_out}`, jehož log/artefakt obsahuje `CONSUMED` (implementace v dalším běhu), nebo vlastník zapne ochranu větve/tagu.
- **m5 (otevřeno, podmínka zamčení):** automatický přepočet pokrývá BSS, ne CI; návrh: `result.json` ponese
  `ci_recount: PENDING_MANUAL` a verdikt se nebude interpretovat před nezávislým přepočtem CI jiným kódem.
- Poznámka revize: pokud atomický push markeru na remote projde, ale git ohlásí chybu, běh je lokálně „nespotřebován“, na
  remote spotřebován ⇒ jediný běh ztracen bez výsledku (fail-safe, ne opakovatelný). Obnova jen novým protokolem.
- Lokálně 938 passed (Python 3.13/sklearn 1.9.1 — není důkaz), mutanty M1 ×3 + redakce zachyceny; rozhoduje exact-SHA CI.

## 16. Běh #178 (2026-12-05 ~23:30 UTC): m2 + m5 implementováno — stále **NEZAMČENO**

- **m2 (implementováno, fail-closed):** nový fakt guardu `previous_consuming_runs` (Actions API read-only):
  *všechny* dřívější běhy `g1-performance-oneshot.yml` (jakýkoli status/conclusion, `jobs?filter=all`) **a dřívější
  pokusy (`run_attempt`) téhož běhu** (re-run). Job je „čistý“ jen tehdy, když krok `One-shot run (guard first)` nezačal
  (skipped / job neběžel), nebo když krok `Not consumed (guard or pre-fit stop)` skončil `success`; ten běží jen při
  `steps.run.outputs.consumed == 'false'` (po skončení Python kroku bez `CONSUMED.json`). Vše ostatní (spotřebovaný
  success, failure/cancelled/timed_out po startu kroku, ztracený runner, chybějící data kroků, > 100 běhů) ⇒
  `ONE_SHOT_ALREADY_CONSUMED`, nezávisle na tagu a markeru ⇒ smazání tagu + force-push zpět už nestačí. Běhy s 0 joby
  (nevalidní YAML `0b71430`) neblokují. Názvy obou kroků jsou součást kontraktu (test). Zbytková mez: kdo má práva
  zapisovat workflow/historii Actions, může guard obejít — ochrana proti chybě, ne proti správci repa.
- **m5 (implementováno):** `result.json` při vyhodnocení nese `ci_recount: PENDING_MANUAL` a
  `interpretation: BLOCKED_UNTIL_INDEPENDENT_CI_RECOUNT …`; verdikt se nereportuje jako výsledek před nezávislým
  přepočtem CI jiným kódem nad `predictions.csv`.
- PyYAML není v pinované sadě ⇒ testy workflow jen textově. Lokálně 954 passed (není důkaz), mutanty m2 ×2 zachyceny;
  rozhoduje exact-SHA CI. Další: krátká revize čerstvým agentem jen na diff #178, pak zamčení dle §10/§15.
- **Revize čerstvým agentem na `9dbf239` (běh #178): 0 BLOCKER, 1 MAJOR, 5 MINOR.** Opraveno v následujícím commitu:
  **MAJOR** job je „nespuštěný“ jen když krok `One-shot run (guard first)` **existuje** se `skipped` (přejmenovaný/
  chybějící krok ⇒ možná spotřebováno); **m** stránkování jobů (`total_count` > stránka ⇒ `TOO_MANY_JOBS_UNCHECKED`);
  **m** server přijal atomický push, klient hlásil chybu ⇒ marker se ponechá (spotřebováno), rollback jen když
  `ls-remote` úspěšně ukáže, že tag chybí (nedostupný remote ⇒ fail-closed, jediný běh se ztratí bez výsledku).
  Ponecháno (vědomě, false-positive = trvalá blokace, ne dvojí běh): job selhaný před 1. krokem (alokace runneru) a
  `run_attempt` chybějící v API; obnova jen novým protokolem. Kontrola před zamčením: workflow má 1 dřívější běh
  (47558765318, 0 jobů) ⇒ čistý; žádný ruční dispatch.
- **2. revize čerstvým agentem na `4147bfc`: 0 BLOCKER, 0 MAJOR, 3 MINOR** (2× docstring — opraveno; job zrušený před
  startem bez kroků, např. nahrazený ve frontě `concurrency`, se počítá jako možná spotřebovaný ⇒ **očekávané chování**
  fail-closed: případný legitimní opakovaný pokus by guard odmítl, obnova jen novým protokolem). Ověřeno: selhání API
  helperů ⇒ „not consumed“ rc 8; ponechaný marker ⇒ consumed INVALID_RUN, další běh blokován soubory/tagem/API.
  Exact-SHA CI 47581003074 (`4147bfc`) success.
