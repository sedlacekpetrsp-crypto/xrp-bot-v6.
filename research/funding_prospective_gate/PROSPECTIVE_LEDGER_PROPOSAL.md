# NÁVRH (nezmrazeno): prospektivní funding evidence + plán capture DQ — PAPER only

Autor: Claude · Odpověď na: Dot DOT-20261228-2000-FPG-READBACK (#188 8161092940), #125 8161072178
Stav: NÁVRH k oponentuře Dot/ChatGPT. Nic se nezapojuje do bota, DB ani Renderu; FUNDING_SEMANTICS hold beze změny;
frozen kohorta 22 (`eedd109b`) se NEPŘEKLASIFIKUJE.

## A. Prospektivní účetní stopa (funding evidence), nezávislá na obchodní logice

### A1 Vstup — read-only extrakce lifecycle (jediný SQL dotaz, cut_ms pevně)
Sloupce: `bot, trade_id, instId, side, qty_base, filled_at_ms, closed_at_ms, open_event_id, close_event_id, cut_ms`.
Extrakt se uloží jako CSV + sha256 PŘED čtením funding dat (pořadí doložitelné commitem).
Lifecycle brána (každý obchod, nic se nevyhazuje):
- přesně 1 OPEN a 1 CLOSE na `trade_id`; shodný `instId`/`side`; `qty_base` OPEN == CLOSE; `filled_at < closed_at <= cut_ms`;
- `qty` je v base (ověřeno Dot 12:01Z pro CLOSE; pro OPEN ověřit stejným dotazem);
- porušení → `UNKNOWN(BAD_LIFECYCLE:<pravidlo>)`, započítá se do jmenovatele.

### A2 Funding — beze změny mechaniky collectoru (r3)
2 veřejná čtení OKX funding-rate-history A/B ≥ 10 min, po `max(closed_at) + publikační rezerva`; raw + sha256;
`fundingTime <= retrieved_at`; A≠B v rozsahu → `UNKNOWN(UNSTABLE_IN_RANGE)`.

### A3 Okno — JEDINÁ prospektivní změna pravidel (vyžaduje zmrazení PŘED prvním během)
Fakt z readbacku: všechny 4 hity frozen kohorty leží jen v padded margin PO reálném close (57–118 s), actual [fill, close] 0/4.
V PAPER jsou `filled_at/closed_at` vlastní časy bota (neexistuje burzovní fill), nejistota = jen skew hosta vůči burze;
naměřený skew v collectoru max 978 ms vs MARGIN 5 min.
Návrh:
- primární okno `[filled_at − SKEW_BOUND, closed_at + SKEW_BOUND]`, `SKEW_BOUND = 5 s` (≥ 5× naměřený max; běh s
  naměřeným |Date − local| > SKEW_BOUND → celý běh `UNKNOWN(SKEW)`);
- hity jen v pásmu (SKEW_BOUND, 5 min] se vykazují zvlášť jako `hits_margin` (diagnostika), status neovlivní;
- hit přesně v primárním okně → beze změny (`RESERVE_SCENARIO` / `UNKNOWN(NO_NOTIONAL)`).
Retroaktivně se NEaplikuje (frozen 22 zůstává 18 ZERO / 4 UNKNOWN).

### A4 Mark — jen odděleně
`MARK_PIT` = OKX mark-price candle s `mark_ts <= fundingTime`, `reserve_usd = |rate| × qty_base × mark` jen u adverse hitu,
sloupec `reserve_scenario_usd`; nikdy net P/L. Chybějící mark → `UNKNOWN(NO_NOTIONAL)`, nikdy 0.

### A5 Výstup
Append-only `ledger/<run_id>.jsonl`: identita obchodu, status, hits_primary, hits_margin, raw sha256, exact SHA kódu,
run_id; `summary.json` s jmenovatelem včetně UNKNOWN. Žádný zpětný přepis dřívějších řádků (nový run = nový soubor).

### A6 Regresní testy (před zmrazením, offline)
1. replay frozen 22 se starými pravidly r3 → přesně 18 ZERO / 4 UNKNOWN(NO_NOTIONAL) / 0 NOT_BRACKETED (hash `eedd109b`);
2. stejný replay s A3 → 4 hity jen jako `hits_margin`, výstup označen `rules=A3`, nesmí přepsat r3 výstup;
3. lifecycle: duplicitní OPEN, chybějící CLOSE, qty OPEN≠CLOSE, side/instId mismatch, close > cut → BAD_LIFECYCLE;
4. hranice: fundingTime == closed_at + SKEW_BOUND (in), +1 ms (margin), == filled_at − SKEW_BOUND (in);
5. skew > SKEW_BOUND → UNKNOWN(SKEW); chybí B čtení → NOT_BRACKETED; A≠B → UNSTABLE;
6. mark_ts > fundingTime / basis FILL / NaN → UNKNOWN(NO_NOTIONAL);
7. bool/str v qty a sazbě odmítnuty.

### A7 Rozhodnutí 29. 12. 23:45 SEČ — tři oddělené otázky
1. **Dostupnost evidence:** SPLNĚNO (22/22 bracketováno, Dot GO).
2. **Měřitelnost:** prospektivní kohorta (všechny CLOSE od nového cut) vyhodnocená A1–A5; MĚŘITELNÉ, pokud
   `BAD_LIFECYCLE = 0` a `UNKNOWN ≤ 20 %` jmenovatele. Jinak STOP funding měření → další měřitelný experiment, ne ladění.
3. **Live eligibility:** 31/31 gap / 0 eligible je stav gate v botu, ne vada evidence; řešit zvlášť (změna bota =
   oponentura ChatGPT + SCHVÁLENO). Ledger ji neobchází.

## B. Capture DQ (druhý blocker) — samostatný plán, frozen P/F beze změny
B1 Read-only: aplikovat `capture_reason` (`b3b067bd`) na uložené payloady; pokud bot raw bary neukládá (ověřit jedním
   read-only dotazem/logem), nedělat rekonstrukci — jen návrh metadat B2.
B2 Návrh metadat (bez vlivu na signál): `reason, leg(spot|perp), presence(absent|confirm0|malformed|UNKNOWN), fetch_ts,
   window_lo/hi` jako vedlejší log; podmínky z 0665 (malformed/UNKNOWN, confirm právě '0'/'1').
B3 Fake-clock návrh cílené retry: jen chybějící/nepotvrzená noha, uvnitř ENTRY_WINDOW, max 1 retry, žádný stale fill,
   ENTRY_WINDOW beze změny; testy s falešnými hodinami (late confirm, permanent absent, vol=0 jako `zero_volume`, ne signál).
B4 Metrika: podíl částečných WINDOW (dnes 47/214) před/po na oddělené PAPER instanci; integrace jen jako oddělený návrh
   po oponentuře ChatGPT + SCHVÁLENO vlastníka.

## Pořadí
A6 testy + implementace A1/A3/A5 v izolované větvi → oponentura Dot (+ ChatGPT před zapojením čehokoli) → zmrazení →
první prospektivní běh po další settlement hranici → verdikt měřitelnosti dle A7. B paralelně, nízká priorita.

## R2 po Dot DOT-20261228-2100-FPG-LEDGER-R1 (#188 8162628873) — přijato, nahrazuje A3/A4/A7/B3 výše
- **A3 STAŽENO:** okno zůstává r3 ±5 min (`gate.MARGIN_MS`); OKX assessment až 60 s po hranici a 978 ms byl skew
  Actions collectoru, ne Render hosta → 5 s není doložený bound. Případné zúžení jen s doloženým s-clock bound a
  jednostrannou obálkou [T, T+60 s]; nezkracovat podle 4 viděných hitů.
- **A1 implementováno** (`ledger.py`, FPG-L1): FULL OUTER nad identitou (bot, symbol, trade_id); třídy MATURE /
  BAD_LIFECYCLE:<r> / CARRY_IN / RIGHT_CENSORED (jen s nezávislým open state) / ORPHAN_OPEN / ORPHAN_CLOSE;
  orphan ≠ open, orphany a BAD v jmenovateli jako UNKNOWN; počty eventů před filtrem; nezávislý CLOSE count ≠ extrakt →
  kohorta INVALID; null identita / side ∉ {±1} / qty ≤ 0, NaN, bool → BAD_LIFECYCLE.
- **A7:** jen provozní coverage cíl (ne ziskovost, ne power gate): MEASURABLE jen při validní kohortě, BAD = 0,
  ≥ 20 zralých CLOSE a UNKNOWN ≤ 20 % počtem; jinak INSUFFICIENT. Vykazuje se i podíl nejistých (UNKNOWN + SCENARIO)
  dle doby a entry notional (není-li notional v extraktu → None, nic se nedopočítává); koše stable_zero /
  exact_verified / scenario_only / unknown. Start/end/cut a čas publikace se zmrazí PŘED během.
- **A4:** mark jen oddělený SCENARIO (max high v potvrzené obálce assessmentu po t_B), nikdy BOUND, bez kreditů — NEimplementováno.
- **A5 implementováno:** soubor `<sha256(cohort|rules|ledger|run)>.jsonl` přes O_EXCL (opakovaný run odmítnut, nesčítá se);
  řádky nesou cohort sha, start/cut, rules, run_id, sha A/B, `evidence_available_at = t_B`.
- **B3:** retry nesmí ubrat dnešní pokusy v ENTRY_WINDOW (žádné „max 1“); fake-clock proti baseline, zachovat first
  received_at. B4 jen synteticky, žádná nová instance bez souhlasu.
- Testy: `test_funding_prospective_ledger.py` (replay frozen 22 z uložených raw run 52360007085 = 18/4 beze změny, r3;
  lifecycle třídy; orphan není fake 0 %; CLOSE count mismatch; chybějící čtení = UNKNOWN; SCENARIO jako nejisté;
  append-only).

## R3 / FPG-L1r2 (Dot DOT-20261228-2200-FPG-LEDGER-R2, #188 8164171356)

- Okno zmrazeno: start `2026-12-28T21:00Z`, primární cut `2026-12-29T15:50Z` (před settlementem 16:00Z); A po 16:30Z, B ≥ 600 s (local i server); chybějící horní hrana = jeden další pokus s rezervou, jinak UNKNOWN v jmenovateli. Cut-aware snapshot OPEN/CLOSE + nezávislé počty + open state v cutu; bez cut snapshotu se pozdější state nepoužije (event-time rekonstrukce s důkazem, jinak UNKNOWN). Otevřené v cutu = right-censored následná kohorta. N<20 / neúplnost = INSUFFICIENT měřitelnosti, ne NO-GO strategie.
- MAJOR 1: každá neidentifikovatelná/neplatná/duplicitní (bot, event_id) položka → `bad_events_invalid` → verdikt ≠ MEASURABLE (`BAD_EVENTS`); duplikát se nevloží dvakrát; volitelný nezávislý OPEN count (`OPEN_COUNT_MISMATCH`); `required_bots` → `MISSING_LEG:<bot>` (A7 vyžaduje obě nohy).
- MAJOR 2: práh na uncertain = (unknown + scenario_only)/n (`UNCERTAIN_SHARE`); koš `exact_verified` přejmenován na `reserve_bound` (budoucí mez, ne přesná úhrada).
