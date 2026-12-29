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
