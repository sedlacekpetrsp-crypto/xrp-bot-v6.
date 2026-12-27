# XS_SMART_RETAIL_DIVERGENCE_1D — krok 0, DODATEK A (**FROZEN 2026-12-27 ~19:30Z, PŘED během kroku 0 a před stažením jakýchkoli dat**)

Výhradně PAPER, N +0 (496). Autopilot běh #308. Podnět: Dot DOT-20261227-1630-PR193 (PR #193 kom. 8123836302) @ `647eac49` —
GO na dokončení zmrazeného kroku 0, HOLD interpretace; 3 MAJOR povinně **před krokem 1**. Claude je ověřil v `audit.py` (STATE
`fe0b4a80`). Dodatek se zmrazuje **dřív, než existuje jakýkoli výsledek kroku 0** (RUN_REQUEST ještě nebyl commitnut), takže pravidla
nemohou být přizpůsobena výsledku.

**Co se nemění:** `PROTOCOL_STEP0.md`, `audit.py`, testy a workflow kroku 0 (FROZEN `647eac49`, `FROZEN.sha256`) — běží beze změny,
bez variant, verdikt kroku 0 se zapíše tak, jak vyjde. Dodatek jen **přidává podmínky**: formální `GO_FREEZE_PROTOCOL` kroku 0 smí
vést ke zmrazení `PROTOCOL.md` kroku 1 **až když projdou i A1–A3c**. Každá podmínka může verdikt jen zpřísnit, nikdy změkčit.
Selhání = STOP bez variant (jiné okno, práh, poměr ani univerzum se nezkouší), další HUNT-DAILY.

## A1 — D2 z platných členo-dnů (MAJOR 1)
Zmrazená brána D2 počítá S_del ze symbolů, které byly v PIT univerzu ≥ 1 den a jejichž spot končí ≤ 2026-10-31 — bez ohledu na to,
zda vůbec měly platný signál. To může být prázdná survivorship kontrola.
- `s_del_valid` = počet ukončených symbolů s ≥ 1 **platným členo-dnem ve způsobilém dni** (oba splity dohromady); zvlášť vývoj/holdout
  popisně (počet symbolů a platných členo-dnů). **Brána: `s_del_valid` ≥ 5.**
- Díra vs delisting (od 2021-12-09, prvního možného dne s metrics): neplatné členo-dny rozdělit na `invalid_no_perp` (perp nemá 1d
  svíčku D−1 ⇒ konzistentní s ukončením) a `invalid_perp_no_metrics` (perp obchoduje, ale chybí metrics/ret1d ⇒ díra v archivu).
  **Brána: NE (podíl děr u ukončených > 10 % A > 2× podíl děr u živých)** — jinak by ukončené symboly vypadly z panelu systematicky
  dřív než skutečně skončily (survivorship skrytý dírou).
- Selhání ⇒ `BLOCKER_SURVIVORSHIP_A1`.

## A2 — P5 přes |ρ| po splitech (MAJOR 2)
Zmrazená brána bere znaménkový průměr ρ přes vývoj + holdout dohromady, bez minima dní — rušení ±ρ mezi dny projde.
Pro každou ze 6 kontrol (`ret1d`, `ret7d`, `av`, `size`, `tf5`, `doi`) **zvlášť ve vývoji a v holdoutu**:
- počet dní s ρ ≥ 300 (vývoj) / ≥ 75 (holdout);
- |průměr ρ| < 0,5; průměr |ρ| < 0,5; podíl dní s |ρ| ≥ 0,5 ≤ 0,20 (při nulové korelaci a 16–20 členech je očekávaně ≈ 3–4 %).
- Všechny podmínky ve všech 12 buňkách ⇒ pass; jinak `OVERLAP_NO-GO_A2`.
- **Opakované použití holdoutu:** ρ v holdoutu je jen mezi `sig` a kontrolami známými ≤ D−1 (žádné výnosy od D 00:00, žádné PnL),
  takže výkonový holdout kroku 1 zůstává nedotčený; zapisuje se jako omezení (holdout byl popsán po stránce rysů, ne výsledků).

## A3 — PIT a parser (MAJOR 3)
- **A3a (strop interpretace):** Vision metrics nejsou prokázaně PIT (PR #42: hromadně přepisované `LastModified`, revize hodnot
  nevyloučitelné). Proto **žádný výsledek kroku 1 nesmí být označen GO/hrana** — nejvýš `CANDIDATE_PIT_UNVERIFIED`. Povýšení jen s
  nezávislou forward evidencí: ≥ 30 dní prospektivně uložených živých snímků veřejného REST `futures/data/topLongShortPositionRatio`
  + `globalLongShortAccountRatio` (5m) pořízených nejpozději D 00:05 UTC a porovnaných s pozdějším archivem Vision (≥ 99 % bodů shodných
  na 1e−6 relativně a shodné pořadí 5/5 noh). Prospektivní sběr (cron) vyžaduje rozhodnutí vlastníka — požádá se až tehdy, pokud krok 1
  dá `CANDIDATE_PIT_UNVERIFIED`.
- **A3b (jednorázová konzistence, součást přípravy kroku 1):** v Actions REST (posledních 30 dní, bez klíče) vs Vision pro tytéž dny
  a perpy aktuálního top-20. Neshoda definice (< 99 % shodných bodů) ⇒ `DATA_BLOCKED`. Nedostupnost REST z runneru (HTTP 451/403) ⇒
  `A3b UNAVAILABLE`: krok 1 smí proběhnout, strop A3a trvá. Implementuje se v kódu kroku 1 (zmrazí se s ním, před cenami).
- **A3c (fail-closed parser, tento dodatek):** zmrazený `parse_metrics` tiše přeskakuje vadné řádky, nekontroluje sloupec `symbol` ani
  duplicitní sloty (pozdější přepíše dřívější). `addendum_a.py strict` znovu stáhne **tytéž** metrics zipy (SHA-256 musí souhlasit se
  `run/sources.json.gz`, jinak job selže) a parsuje je přísně: soubor neplatný při chybějící hlavičce / chybějícím povinném sloupci
  (`create_time`, `symbol`, `sum_open_interest`, `sum_toptrader_long_short_ratio`, `count_long_short_ratio`), řádku se špatným počtem
  sloupců, nečitelném čase nebo `symbol` ≠ perp souboru; den neplatný při **jakémkoli** duplicitním 5min slotu (i shodném). Neplatná
  hodnota a čas mimo mřížku = jen neplatný bod (jako ve zmrazené cestě). Přísný panel může členy jen ubrat (`strict_panel`), sig se
  přepočte zmrazenou `signal()`. Na přísném panelu se znovu spustí **zmrazené** brány kroku 0 (`audit.analyze`/`gate`) a A1, A2.
  Jiný verdikt než GO ⇒ `<verdikt>_STRICT`.

## Pořadí a výstup
Zmrazený verdikt kroku 0 → brány kroku 0 na přísném panelu → A1 → A2 (první selhání rozhoduje). Vše ✔ ⇒ `GO_FREEZE_PROTOCOL_A`
(= smí se zmrazit PROTOCOL.md kroku 1 před cenami, vč. A3a/A3b a šablony XS knihy PR #192; **není to důkaz hrany ani PIT**).
Výstupy `run/strict_step0.json`, `run/panel_strict.csv.gz`, `run/addendum_a.json`. Spuštění: commit `research/xs_srdiv_step0/RUN_REQUEST_A`
až **po** výsledku kroku 0 (workflow `xs-srdiv-addendum-a.yml`; kontroluje `FROZEN.sha256` i `FROZEN_A.sha256`). Je-li zmrazený verdikt
kroku 0 ≠ GO, dodatek se nespouští (verdikt je konečný). Interpretace signálu: rozdíl **pozice top účtů vs. počtu účtů**, ne
„retail vs. informovaní“ (Dot). Bez merge/deploy/LIVE.

## REVIZE A-r2 (2026-12-27 ~20:00Z, Dot DOT-20261227-2030-PR193-R2 @ `c75978cf`, 3 MAJOR; FROZEN stále PŘED během kroku 0 — RUN_REQUEST kroku 0 dosud necommitnut)
Platí ve znění níže; kde se liší od textu výše, rozhoduje A-r2. A2 beze změny (Dot: správně). Pravidla jen zpřísňují.
- **A3c (parser):** `create_time` musí mít přesný tvar `YYYY-MM-DD HH:MM:SS` (naivní UTC; žádná zóna/offset/`Z`, žádné zlomky
  sekund, žádné `T`), jinak soubor neplatný. Duplicitní název sloupce v hlavičce ⇒ soubor neplatný. **Duplicitní slot se detekuje
  z času před validací hodnot** — i duplikát s NaN/≤ 0/shodnými hodnotami činí den neplatným (dříve NaN duplikát prošel jako
  `bad_value`). Protipříklady jsou offline regrese (`test_strict_parse_r2_time_and_header`, NaN duplikát v obou pořadích).
- **A1 (D2):** univerzum vyžaduje perp D−1, takže `invalid_no_perp` ukončení neměří a konec spot/perp archivu není doložený
  delisting. Proto **D2 = UNVERIFIED** v každém případě (`d2_status`), dokud nebude pro ukončené symboly s platnými dny doložena
  identita a datum ukončení z veřejné historické evidence (oznámení s datem); brána `s_del_valid` ≥ 5 a alarm děr zůstávají jen
  jako nutné (ne postačující) podmínky. Popisně navíc `dead_last_valid_day` a `dead_never_valid` (ukončené v koši bez platného dne).
  ⇒ Žádné tvrzení „bez survivorship biasu“; strop interpretace jako A3a.
- **A3b (předem fixovaná specifikace, provede se až v kódu kroku 1, zmrazeném před cenami):** očekávaná množina = perpy PIT top-20
  posledního úplného dne × 288 slotů × každý z posledních 28 úplných UTC dní dostupných v REST (`topLongShortPositionRatio`,
  `globalLongShortAccountRatio`, period 5m) i ve Vision. Chybějící body se počítají **zvlášť** REST-only / Vision-only / obojí.
  Brána: pokrytí průniku ≥ 95 % očekávaných bodů **a** ≥ 99 % bodů průniku shodných na 1e−6 relativně **a** denní `sig` ze
  snímků přepočtený oběma zdroji dává shodné množiny top-5 i bottom-5 v ≥ 95 % dní. Jinak `DATA_BLOCKED`. REST nedostupné ⇒
  `A3b UNAVAILABLE` ⇒ **žádný GO ani tvrzení o hraně** (nejvýš `CANDIDATE_PIT_UNVERIFIED`). Jednorázový dnešní REST ≠ historické
  PIT: A3b ověřuje jen shodu definic/archivu za posledních 30 dní, A3a (≥ 30 dní prospektivních snímků) zůstává podmínkou povýšení.
- **Workflow guard:** checkout přesného SHA commitu `RUN_REQUEST_A`; před jakýmkoli síťovým krokem `addendum_a.py guard` selže,
  pokud verdikt kroku 0 ≠ `GO_FREEZE_PROTOCOL`, recount ≠ MATCH, SHA-256 `panel.csv.gz` ≠ `step0.json.panel_sha256` nebo `step0.json`
  nemá `run_id` (vazba na úspěšný run kroku 0). Ruční dispatch při POWER_NO-GO tak nic nestáhne.
- Hashe A-r2 v `FROZEN_A2.sha256` (workflow je kontroluje); `FROZEN_A.sha256` zůstává jako záznam stavu `c75978cf`.
