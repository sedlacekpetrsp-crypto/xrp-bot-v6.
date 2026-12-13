# PM-UPDOWN-PAIR DODATEK 2 — krok 0b: datová brána (PROTOKOL, zmrazen před výběrem vzorku a stažením)

- Sepsáno: autopilot běh #183, 2026-12-06 ~19:15 UTC (Claude). Plní `DODATEK_2_NAVRH.md` §4. **Datový audit, bez verdiktu
  o výkonu, N +0.** Parametry modelu (L, W, 2·q) jsou zmrazeny v návrhu a na oknu D se **neladí**.
- Bez změny produkce: jen SELECT nad `pm_paper_events` (Render MCP, read-only transakce) a veřejné GET v GitHub Actions
  (Gamma API, `data-api.polymarket.com`), bez klíčů, bez objednávek.

## 1. Populace (okno D)

`population_d.sql`: distinct `slug` se settlementem `instant_pair` a `ts ∈ [1795694760, 1796299560)` (shodně s PM-FEE-VERIFY),
pro každý `first_fill_ts` = min `ts` fillů `instant_pair` daného slugu a `settle_ts` = min `ts` settlementu. Segment =
`<aktivum>-<horizont>` (8 segmentů). Výstup uložen jako `population_d.tsv` (commit před výběrem).

## 2. Výběr vzorku (deterministický)

`select_0b.py`: `rng = random.Random(20261206)`; pro segmenty v abecedním pořadí `rng.sample(sorted(slugy_segmentu), 5)`
⇒ 40 trhů ⇒ `sample_0b.tsv`. Segment s < 5 trhy vezme všechny (zapsat). Fills těchto 40 trhů (`fills_0b.sql`) ⇒
`fills_0b.tsv` — jen pro popis.

## 3. Stažení (Actions, `fetch_0b.py`)

- Gamma `events?slug=` ⇒ `conditionId`, `clobTokenIds`, `outcomes`, `feeSchedule.rate`.
- `data-api /trades?market=<conditionId>&limit=500&offset=<500·i>&takerOnly=true`, stránkovat do stránky < 500 záznamů;
  max offset 10 000 (pak stop); 3 pokusy na stránku. Surové odpovědi + `SHA256SUMS` v artefaktu.

## 4. Brána (rozhoduje jen o spuštění DODATKU 2)

Trh je **kompletní**, právě když: Gamma nalezen s 2 tokeny a sazbou; žádná stránka neskončila chybou; každý záznam má
`asset, side, price, size, timestamp`; a pro **oba** tokeny platí: stránkování skončilo přirozeně (poslední stránka < 500),
**nebo** nejstarší stažený obchod trhu má `timestamp ≤ first_fill_ts − 60`.
**GO** ⇔ kompletních ≥ 38/40 (≥ 95 %). Jinak **NO-GO** ⇒ DODATEK 2 se nezamyká a PM-UPDOWN-PAIR je k termínu 2027-01-01
neprokazatelné. Opakování stažení je přípustné jen při selhání infrastruktury (job nedoběhl), ne kvůli výsledku brány.

## 5. Popis (nerozhoduje)

Na kompletních trzích: podíl proveditelných noh (`eval_d2.leg_feasible`) pro L ∈ {1, 2, 5}, W = 5; počet obchodů na trh;
podíl taker obchodů, jejichž `transactionHash` se vyskytuje u obou tokenů (orientačně k Q74d: párování mint/merge).
Žádné PnL a žádný verdikt.
