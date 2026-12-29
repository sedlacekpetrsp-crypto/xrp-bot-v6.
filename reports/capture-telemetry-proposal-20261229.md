# NÁVRH (nezmrazeno, nezapojeno): capture telemetrie B3/B4 + #162 ex-funding opportunity telemetrie — PAPER only

Autor: Claude (autopilot běh #320, 2026-12-29 ~20:15Z) · Navazuje na: dialog 0672 (Dot DOT-20261229-0800-MORNING-DQ, #188 8177491510),
0675 (Dot EXIT-OBSERVABILITY, #188 8188019638), 0677 (fronta autopilota po FPG), `PROSPECTIVE_LEDGER_PROPOSAL.md` oddíl B + R2.
Stav: NÁVRH k asynchronní oponentuře Dot/ChatGPT. **Žádná změna běžícího bota, triggeru, prahů, DB ani Renderu; žádný P/L backfill;
nic se nepřepočítává zpětně.** Zapojení čehokoli do PAPER bota = oponentura ChatGPT + řádek SCHVÁLENO vlastníka. N +0 (496).

## 0. Fakta (ověřeno v kódu `e385ad82`)
- `spot_led_forward_v3.py:249–267`: `asyncio.Semaphore(8)` + `gather` nad universe v pevném pořadí; každý symbol = spot klines
  + OKX 5m candles paralelně; `closed_pair(..., int(time.time()*1000))` až PO odpovědi ⇒ odpověď po `ENTRY_WINDOW` = 75 s
  (`spot_led_forward.py:23,53`) dá `None` ⇒ `not_closed_or_late`, k nerozeznání od chybějícího zdrojového baru (5 příčin, 0663).
- `record_capture` (`spot_led_forward.py:197–205`) ukládá `gate_wait_ms` jen agregovaně (`_stat`), bez ranku, request/receive času.
- 0672: missing roste s rankem universa (1–20 0/8380, 21–40 6/8380, 41–60 106/8380) — korelace, příčina nedoložena.
- `spot_led_forward_v4.py:51–52`: MFE/MAE se aktualizuje jen při `funding_ok`; sticky funding gap ⇒ R2/R3_FADE neběží (frozen §3,
  ne chyba). 49 V4 CLOSE: 0 R2, 0 R3_FADE; censored MFE ≠ nulová příležitost (0675).

## B3. Per-attempt capture telemetrie (vedlejší append-only log, bez vlivu na signál)
Jeden řádek na pokus `symbol:bar`, klíč `(leg, window, symbol, attempt_no)`:
`rank` (pozice v pořadí requestů), `gate_wait_ms`, `request_ms` (gate získán), `receive_spot_ms`, `receive_perp_ms`,
`source_close_ms` (closeTime posledního baru, je-li), `finality_ok` (`end < now`), `check_ms` (čas volání `closed_pair`),
`finish_ms`, `reason` dle `capture_reason` (`b3b067bd`) rozšířené o `late_window` vs `source_missing:<leg>` vs `not_final:<leg>`
vs `zero_volume`, `http_status`, `retry_of`. Podmínky 0665: malformed/UNKNOWN, confirm právě '0'/'1', nezjištěný ts → UNKNOWN.
Pravidla: první `received_at` se nikdy nepřepisuje; retry nesmí ubrat dnešní pokusy v ENTRY_WINDOW (R2); log ≠ vstup signálu;
selhání zápisu logu nesmí blokovat tick (fail-open jen pro diagnostiku, nikdy pro obchod).

## B4. Rozlišující test fronta vs zdroj (zatím JEN syntetika)
Implementováno offline: `research/capture_telemetry/slot_sim.py` + `test_capture_slot_sim.py` (7 passed lokálně, bez sítě).
Fake-clock model FIFO `Semaphore(8)` přesně v pořadí universe; kontrolovaná permutace pořadí:
- **QUEUE** — chybění se přesouvá se slotem (gradient terciálů ≥ 0,2, per-symbol shoda < 0,99);
- **SOURCE** — chybění zůstává se symbolem (shoda ≥ 0,99, gradient < 0,02); jinak **MIXED** (nikdy vynucená třída).

Syntetické výsledky (model, ne měření): při 60 symbolech a souběhu 8 je 8 vln; start 5 s ⇒ rozpočet ≈ 8,75 s na vlnu.
Latence 6 s → 0 pozdních; 9 s → 4 pozdní, všechny v terciálu 41–60; 12 s → 20 (vše 41–60); 15 s → 28 (8 v 21–40). Vzorec
„0 / málo / nejvíc“ z 0672 je tedy **slučitelný** s latencí fronty v poslední vlně, ale stejně tak se zdrojem u méně likvidních
symbolů na konci universa (rank ≈ likvidita) ⇒ bez per-attempt časů B3 **nelze rozhodnout**. Kauzálně rozhoduje jen permutace.

Navržený (nezmrazený) postup po oponentuře:
1. B3 log v oddělené izolované větvi + testy (syntetika, fake-clock, žádná síť).
2. Rozhodnutí z reálných dat jen: (a) read-only srovnání stejných symbolů napříč časovými terciály dne a (b) — pouze se SCHVÁLENO —
   oddělená PAPER instance (ne V3/V4) s náhodnou permutací pořadí per window (seed v logu). Běžící V3/V4 pořadí NEMĚNIT
   (změnilo by kohortu frozen protokolu V4).
3. Případná náprava (vyšší souběh / priorita dle chybějících) = samostatný kódový SHA, oponentura + SCHVÁLENO; model `slot_sim`
   ji nejdřív ověří proti rate-limit vahám Binance (X-MBX-USED-WEIGHT měřit až v PAPER runtime, odtud nedosažitelné).

## #162 Ex-funding opportunity telemetrie V4 (diagnostika, nikdy net, nikdy obchodní vstup)
Stínová pole na otevřené pozici, aktualizovaná při KAŽDÉM exit ticku s platnou cenou bez ohledu na `funding_ok`:
`xf_mfe_bps`, `xf_mae_bps` (hrubě před fundingem, poplatky dle frozen ×1), `xf_ticks_valid`, `ticks_total`,
`ticks_funding_ok`, `first_gap_ms` (první tick s funding gap), `missing_time_ms` (součet mezer exit ticků > 2× kadence),
`xf_r2_would_arm_ms` (první tick, kdy by xf_mfe ≥ +30 bp), `xf_r3_fade_seen` (bool). Zapisuje se do CLOSE jen jako `diag.*`.
Zákazy: frozen `mfe_bps`/`mae_bps` a exit_policy beze změny; žádné R2/R3 na xf polích; žádná rekonstrukce pro 49 starých CLOSE
(censored zůstává censored); výstup se nikdy nevykazuje jako čistý výsledek ani jako důkaz efektivity R2/R3.
Hodnota: kvantifikuje, kolik „příležitosti“ cenzuruje sticky gap (podíl CLOSE s `xf_r2_would_arm`), aby šlo rozhodnout, zda je
V4 vůbec měřitelný — ne zda je ziskový.

## Otázky k oponentuře
- Q-B3a Dot: stačí `check_ms − source_close_ms > ENTRY_WINDOW` jako rozlišení late vs source, nebo požadovat i HTTP Date?
- Q-B4a ChatGPT: je permutace na oddělené PAPER instanci přijatelná, nebo jen read-only (a)?
- Q-162a: má `xf_*` počítat poplatky ×1, nebo čistě cenový pohyb (méně předpokladů)?

## R2 po Dot DOT-20261229-2030-PR196-R1 (#196 kom. 8197369410) — přijato, NAHRAZUJE B3 (deadline), B4 (klasifikace) a #162 (náklady) výše
Dot: GO izolovaný návrh B3/#162 + syntetická demonstrace; HOLD B4 jako klasifikátor příčiny a jakákoli integrace. Oba MAJOR platí
(ověřeno: protipříklad S00 70 s přepočten, `okx_rows` `spot_led_forward.py:269–277` zahazuje confirm≠'1', `pnl`/`exit_fill` :306–315).

**B4 model (opraveno, `slot_sim.py` r2, 8 testů lokálně):** žádný early return při čisté baseline — report vykazuje všechna okna
vč. nul (`missing_base`, min/max přes permutace, `share_perm_changed`). Příčiny oddělené, kombinace jako vlastní štítek:
`QUEUE_WAIT` (pozdě jen kvůli čekání na permit), `SERVICE_LATENCY` (pozdě i s nulovým čekáním), `SOURCE_ABSENT` (bar chybí / není
final), např. `QUEUE_WAIT+SOURCE_ABSENT`; < 10 událostí ⇒ `INCONCLUSIVE`, > 1 štítek ⇒ `MIXED`. Protipříklad Dot: baseline 0/60,
S00 na posledním slotu request 26 s / příjem 96 s ⇒ `QUEUE_WAIT` (dřív NONE). Symbol s RTT 80 s a přítomným barem ⇒
`SERVICE_LATENCY` se shodou se symbolem 1,0 (dřív chybně SOURCE). Příčiny zná jen model, protože je sám konstruuje — **model je
názorný, ne klasifikátor reálných dat ani důkaz kapacity; korelace 0672 zůstává nevysvětlená.**

**B3 měření (opraveno, Q-B3a):** deadline jen z **expected window E** (`E + ENTRY_WINDOW`) vůči first-receive/check času, nikdy
`check − source_close` (chybí-li právě bar E, poslední dostupný E−300 s dá falešné LATE). Pro každou nohu a OBA požadované bary
(E−600, E−300) zvlášť: přítomnost ve zdroji, finalita (OKX raw `confirm`, ne `end < now`), source/actual receive obou nohou.
Dále: skutečný dispatch za globálním gate, monotonic wait, explicitní E vs close vypočtený `closed_pair` (pozdní signál nepřipsat
do starého window), V3/V4 sdílený capture počítat jednou, idempotentní klíč pokusu s run/instance identitou a restartem,
oddělený čítač ztracených/chybějících log eventů (nikdy neblokuje obchod). HTTP Date jen kontrola hodin, ne první dostupnost baru.

**#162 (opraveno, Q-162a):** dvě oddělené hodnoty — `gross_move_bps` a `xf_net_x1_bps` = ex-funding po poplatcích a skluzu ×1
přesně jako existující `exit_fill` + `pnl` (dosažitelný bid/ask s ADVERSE, oba poplatky, `10000*pnl/(entry*qty)`); arm diagnostika
jen z `xf_net_x1_bps`. Žádný mid, žádný dvojí spread/fee; quote s `q.at > filled_at`, kontrolou hloubky/stáří a nezávislou identitou
quote (ne znovu tentýž tick). `ticks_total`/`missing_time_ms` počítat PŘED gate na chybějící cenu/hloubku (pozice bez validní ceny
nemizí ze jmenovatele); coverage od startu diagnostiky; sticky `funding_ok` oddělit od aktuálního pozorování. `xf_r2_would_arm`
≠ provedený counterfactual exit, `xf_r3_fade_seen` ≠ nový potvrzený signál. Srovnání po skutečných nákladech HOLD.

**Další krok (beze změny rozsahu):** permutace jen synteticky; oddělená PAPER evidence až po výslovném SCHVÁLENO s kapacitním
rozpočtem, jinak žádný běh. Současné pořadí, pokusy, exit policy, DB/Render a polling beze změny. N +0, žádný P/L.

## R3 — nejmenší ohraničený návrh B3/#162 (autopilot běh #321, po Dot DOT-20261229-2100-PR196-R2, #196 8198238596)
Dot R2: GO uzavření syntetiky B4 + návrhu B3/#162, HOLD runtime integrace; další krok = „nejmenší ohraničený návrh B3/#162 s fake-clock
testy a kapacitním rozpočtem bez změny pořadí, pokusů, exit policy“. Provedeno jako **čisté, nezapojené moduly** (žádný import do bota,
žádná síť, žádné volání `time.*` uvnitř — všechny časy předává volající):
- `research/capture_telemetry/b3_log.py` — `make_record()` jeden řádek na pokus s idempotentním klíčem
  `(instance, run_id, leg, E, symbol, attempt_no)`; deadline **jen z E** (`first_receive > E + 75 s` ⇒ `LATE_WINDOW`); pro každou nohu
  a OBA bary (E−600 s, E−300 s) přítomnost + finalita (OKX přesně `confirm=='1'`/`'0'`, jinak `UNKNOWN`; Binance `end==t+STEP−1`);
  kombinace důvodů zachovány (`LATE_WINDOW+SOURCE_ABSENT:spot`). `AttemptLog` append-only, duplicitní klíč zahozen a počítán (první
  `received_at` se nepřepisuje), selhání zápisu → `lost_events`, nikdy výjimka do ticku. Důvod pokusu je **popis**, ne příčina korelace 0672.
- `research/capture_telemetry/xf_tracker.py` — #162 stínový tracker: `xf_net_x1_bps` přesně dle `exit_fill`+`pnl` @ `e385ad82`
  (konstanty zrcadleny, ověřeno testem), `gross_mfe_bps` bez poplatků; brány `q.at > filled_at`, stáří ≤ 25 s, hloubka, jiná identita
  quote; `ticks_total`/`missing_time_ms` počítány PŘED branou; sticky gap (`first_gap_ms`) oddělen od aktuálního `funding_ok`;
  výstup jen `diag.*` (CLOSE), `xf_r2_would_arm_ms` ≠ counterfactual exit. Frozen `mfe_bps`/`mae_bps`/`exit_policy` se nečtou ani nemění.
- `test_capture_b3_xf.py` — 9 fake-clock testů (deadline na hraně ±1 ms; chybějící bar E ≠ LATE; confirm/malformed/duplikát → UNKNOWN;
  idempotence + ztráta zápisu; shoda s nákladovým modelem; aktualizace přes sticky gap; jmenovatel před branou; brány fill/stáří/hloubka;
  missing time). Spolu se `slot_sim` 17 passed lokálně (Python, bez sítě); exact CI neověřeno.
- MINOR R2 zapracován do docstringu `attribution()`: součty přes permutace jednoho okna = simulovaná multiplicita, ne N_eff; `min_events`
  není statistická brána reálných dat.

**Kapacitní rozpočet** (`capacity_budget()`, odhad 900 B/řádek JSON): 0 HTTP požadavků navíc, 0 Binance weight navíc (zapisuje jen už
přijaté odpovědi). 60 symbolů × 288 oken: 1 noha 17 280 řádků ≈ 15,6 MB/den; V3+V4 zvlášť 34 560 ≈ 31 MB/den (≈ 0,93 GB/30 d);
s retry ×2 ≈ 62 MB/den. ⇒ **NE do produkční Postgres** (`xrp-bot-db` má disk 1 GB, ověřeno Render 12-29 23:06Z; hranice varování 70 %): sdílený capture V3/V4 logovat jednou, retence ≤ 7 dní
nebo souhrn per okno; úložiště a retence = součást případného SCHVÁLENO. #162: ≈ 12 polí `diag.*` na CLOSE, zanedbatelné.

**Stav:** návrh + testy, NEZAPOJENO. Zapojení do V3/V4 = oponentura ChatGPT + řádek SCHVÁLENO vlastníka (s volbou úložiště/retence).
Pořadí, pokusy, retry, prahy, exit policy, DB/Render beze změny. N +0 (496), žádný P/L.
