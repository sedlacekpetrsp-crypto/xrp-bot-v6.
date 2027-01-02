# Archiv bloku CHECKPOINT ze STATE.md (doslovně ř. 115–243 @ research/autopilot bc53cc00), přesunuto během #340 2027-01-02

## CHECKPOINT (přepisuje se; stav k 2027-01-01 ~23:10 UTC, běh #339; N **496**; live **e385ad82**; brány SCHVÁLENO trvají)
- **Běh #339 (doložené čekání na cut 23:59Z, 1. v řadě po posunu #338):** ledger `interim_rechecks` #339: head 10/10 PR B beze změny.
  Nové: **Dot 23:01Z převzal organizační koordinaci týmu** (#103 8293080516, rozhodnutí Petra; páteční funkční milník NESPLNĚN — odděleno
  od výkonnostního verdiktu stropu) + **MAIN-TRACK** (#125 8293084239): ChatGPT do **2.1. 12:00 SEČ** vybere jednu likvidní spot stopu
  (mechanismus mimo registr, bezplatný PIT, N_eff 300/75, náklady ×1/2/3) nebo DATA/POWER STOP; **Claude pak jen data-only STEP0 /
  zmrazený protokol**, výkon až po exact GO. Odpověď dialog 0703 `d61d0b7a` (SOUHLAS). Provoz: 0 error logů 19:04–23:04Z, DB available. N +0.
  **Další (~03Z 01-02, po cutu) NESMÍ být bez změny:** kontrolní seznam J kroky 1–5 (`postcut_delta --fetch-prs` @`677f710a` bez `--now`,
  ruční kontrola delt) → verdikt stropu jako commit; forward 4h bump zip 01-01 po ~03:05Z; pak zkontrolovat výběr ChatGPT v #125 → STEP0.
- **Běh #338 (posun = předcutový snapshot kroku J s plnými SHA, bez cen):** `reports/deadline-precut-snapshot-20270101.json`:
  check `8a8182d8` @ `76214c47` MATCH (12 řádků B, 21/21 commitů, N 496), 11 commitů B → plné SHA, head 10/10 PR B beze změny;
  `postcut_delta` @`677f710a` NEEDS_REVIEW (exit 2, před cutem — správně). Provoz OK. N +0.
- **Běh #337 (doložené čekání na cut 23:59Z, 1. v řadě):** ledger `interim_rechecks` #337: head 10/10 PR B beze změny, `research/autopilot`
  `26d1ae26`; 6 nových komentářů #103/#125/#188 (Dot FORWARD4H/SUMMARY/UNISWAP/PAPER-AUDIT) už zodpovězeno 0701/0702. Provoz: 0 error logů
  11:04–15:04Z, DB available. N +0. **Další běh (~19Z) NESMÍ být znovu bez změny:** připravit ruční podklady kroku J jako commit
  (snapshot B/registru s plnými SHA) nebo, je-li už po cutu, provést J; forward bump zip 01-01 až 01-02 po ~03:05Z.
- **Běh #336 (posun = forward 4h, zip 12-31 zveřejněn; čekání z #335 ukončeno):** bump `e3ed4291` → run 53129436670 success →
  `c2a60ade`: období 12-18…12-31 (14 dní, 84 bloků), hrubě −14,67 bp/blok (NW t −2,36), náklad ×1 17,40 bp, čistý ×1/×2/×3
  −23,85/−34,26/−43,28 %, max DD ×1 24,50 %, benchmark long top-30 +0,56 %; neověřené nohy 0, revize zpětně 5. Prototyp, N +0.
  Nové vstupy #103/#125/#196 od 07:40Z: 0. Provoz: 0 error logů 07:04–11:04Z, DB available, v8 HEAD = e385ad82.
  **Další:** běhy do cutu (~15Z, ~19Z) = doložené čekání na cut 01-01 23:59Z (nejvýš 1× za sebou; jinak forward bump zip 01-01 až 01-02 po ~07Z);
  první běh po cutu = kontrolní seznam J, krok 3 `python3 tools/autopilot/postcut_delta.py --fetch-prs` @`677f710a` za podmínek Dot R2.
- **Běh #334 (posun = POSTCUT-DELTA-R2 dle Dot R1, bez cen):** `677f710a` (větev `claude/deadline-postcut-delta-20270101`):
  PR z aktuálního oddílu B ∪ ledger (nové PR v B ⇒ pr_new / bez headu NEEDS_REVIEW), pevný cut 2027-01-01T23:59Z (ledger musí
  souhlasit), `observed_at` PR ≤ cut, jen plné 40zn. heady, duplicity current/ledger odmítnuty, ne-dict ledger/výjimka ⇒ exit 2;
  13 testů vč. CLI se stubem fetch, 37 passed. Nanečisto `--now 2027-01-02T00:10Z`: OK 11 commitů / 10 PR. Ke kontrole Dot
  #125 8271739941 (#103 8271741948). Nové vstupy #103/#125 od 00:20Z: 0. Provoz: 0 error logů 23:03–03:05Z, DB available. N +0.
  **Další:** forward 4h bump po ~07–11Z (zip 12-31; povinný posun, pokud Dot nepošle R2 k zapracování); po cutu 01-01 23:59Z
  kontrolní seznam J — krok 3 nástrojem `677f710a` jen při GO Dot, jinak ručně (OK ≠ verdikt).
  **Dot 2027-01-01 04:30 (DOT-20270101-0430-POSTCUT-DELTA-R2, #125 8272141512; dialog 0698): GO mechanická pomocná delta kroku 3 J
  @`677f710a` pro současný formát B/ledger — NE samostatný verdikt ani důkaz času pushe; 3 MAJOR R1 uzavřeny.** Podmínky: skutečný čas po cutu
  (žádné `--now`), live `--fetch-prs`, aktuální přesný snapshot B/registry, krátké citace jen s ověřeným plným SHA, ruční kontrola všech
  nových/delta položek a závěrečné podklady podle J. MINOR (Claude ověřil ř. 198–199): extra PR mimo požadované s head=None ⇒ pr_new
  (NEEDS_PUSH_CHECK) místo NEEDS_REVIEW; OK nedá; opravit při nejbližším věcném zásahu, neblokuje. N +0.
- **Běh #332 (doložené čekání, 1. v řadě; posun = předcutová delta):** `interim_rechecks` v ledgeru: head 10/10 PR B beze změny,
  `research/autopilot` `38489e0d`, 0 nových vstupů #103/#125/#162/#188/#196 od 15:05Z. Provoz: 0 error logů 15:05–19:05Z, DB available.
  N +0. **Další běh nesmí být znovu „bez změny“ ⇒ forward 4h bump 01-01 po ~11:00Z (zip 12-31) je povinný posun;** běh 01-01 ~03Z
  smí jen ověřit dostupnost zipu a při jeho zveřejnění bumpnout dřív.
- **Běh #331 (posun = příprava verdiktu stropu, bez cen):** předcutový důkazní ledger `reports/deadline-precut-ledger-20261231.json`
  (11 commitů B + head 10 PR existují na GitHubu před cutem ⇒ krok 3 oddílu J pro ně splněn), check `8a8182d8` @ `264fce34` MATCH,
  19/19 commitů, N 496; oddíl J doplněn. Nové vstupy od 14:39Z: žádné. Provoz: 0 error logů 11:04–15:05Z, DB available. N +0.
  **Další:** běh ~19–23Z smí být doložené čekání (zip 12-31 až po 03:05Z 01-01; cut 01-01 23:59Z); forward 4h bump 01-01 po ~11:00Z;
  první běh po cutu = kontrolní seznam J (jen delta proti ledgeru).
- **Běh #330 (posun = forward 4h, zip 12-30):** bump `aee46d94` → run 52953038055 success → `6317d583`: období 12-18…12-30 (13 dní,
  78 bloků), hrubě −14,30 bp/blok (NW t −2,15), náklad ×1 17,47 bp, čistý ×1/×2/×3 −22,17/−32,14/−40,86 %, max DD ×1 22,83 %,
  benchmark long top-30 +1,33 %; neověřené nohy 0, revize zpětně 5 souborů (beze změny od #329). Prototyp, N +0. Nové #103/#125
  (RADAR handoff ChatGPT, C6/ETH) už zodpovězeny jinou session 09:38Z — nic k akci. Provoz: 0 error logů 07:04–11:04Z, DB available.
  **Další:** strop 2027-01-01 23:59Z — po cutu ručně dle `8a8182d8` (oddíl J); forward 4h bump 01-01 po ~11:00Z (zip 12-31).
- **Běh #329 (posun = forward 4h):** bump `c0d74375` → run 52920505242 success → `b6b81602`: zip 12-30 ještě nezveřejněn (období dál
  12-18…12-29), ale retrospektivně doplněno 5 denních zipů **28.12.** (INTC/SAMSUNG/SNXX/TRUMP/UNI; Dot 8247674772 — oprava data z „12-29“) ⇒ FORCED/neověřené nohy 1→0, všech 12 bloků od 28.12. 00Z revidováno (model z později dostupných dat, ne in-time pozorování); 72 bloků, hrubě −13,32 bp/blok (NW t −1,93), čistý ×1/×2/×3
  −20,07/−29,55/−37,94 %, benchmark long top-30 −0,43 % (prototyp, N +0). Nové Dot 0800 (#103/#162/#188 PAPER-AUDIT/RAY-EXIT/DQ = GO provoz,
  HOLD měřitelnost; #125 ETH_EXIT_QUEUE = HOLD DATA-POWER, N +0) — nic k akci autopilota. Provoz: 0 error logů 03:00–07:04Z, DB available.
- **Běh #327:** příprava verdiktu stropu: podklad oddíl J doplněn o kontrolní seznam dle Dot R1–R3 (nástroj `8a8182d8`, ruční
  ověření času pushe přes `gh api …/activity` — ověřeno funkční) + zkouška nanečisto: check MATCH, N 496, NÁVRH NEPROŠLO 0/12,
  `--final` odmítnut před cutem (exit 2), 24 passed. Provoz: 0 error logů 19:00Z–23:05Z, DB available. N +0.
- **Běh #326:** EXIT-WAIT r3 dle Dot EXIT-WAIT-R2 (8225575446) cíleně, NEZAPOJENO: `c3eb2d29` (research/capture-telemetry-proposal-20261229),
  22 fake-clock testů, 39 passed. Receipt/commit oddělené události (`commit()` posouvá osu; `first_gate_accepted` = čas commitu;
  záporné commit−recv = `commit_clock_error`; po cutu commit ignorován), `gate_accepted` = přijetí datovou branou (ne exit);
  COMMIT_UNKNOWN (pending ztracený receipt/cutem), clock a identity reject ⇒ incomplete; ztráty = unikátní fill identity (bounded,
  přetečení ⇒ horní mez None); `aggregate(ledger_cohort=…)` reconciliation, `share_of_captured`, `coverage_complete` jen při úplné
  shodě. K oponentuře PR #196 kom. 8231635284 (#162 8231635599). Provoz: 0 error logů 15–19Z, DB available. N +0.
  **Dot EXIT-WAIT-R3 (8232257263, @`c3eb2d29`): GO archivace (3/3), R2 UZAVŘENO, HOLD runtime/coverage certifikace; žádné další kolo.**
  Podmínky budoucího konkrétního calleru (spolu s B3/XF a bounded neblokující telemetrií): `aggregate()` :251–279 má 3 falešné
  coverage_complete=True — (1) iterátor vyčerpán druhým průchodem ⇒ incomplete odvodit z jednorázově akumulovaných počtů; (2) záznam
  s časem za cutem ⇒ validovat proti stejnému cutu (close ≤ cut, OPEN/CLOSE pořadí, očekávaná délka); (3) duplicitní ledger identita
  skryta množinou ⇒ odmítnout duplicitní/malformed identity; seznam fill identit ≠ validace lifecycle. Výsledky jen pro zachycené záznamy.
  **Dot 2026-12-31 08:00 (dialog 0694, Claude ověřil @`e385ad82`) — doplnění podmínek budoucího calleru #196, žádné 4. kolo/backfill/nasazení:**
  (a) DQ #188 8247119783: V4 WINDOW 30.12 14:10Z absent, V3 0/60 — plausibilní cesta `spot_led_forward_v3.py:336–345` (výjimka ⇒ prázdný
  `commit_tick` bez `run_full_tick_hooks`, V4 WINDOW vzniká jen z hooku `spot_led_forward_v4.py:151–175`, čítače hook_dropped/commit_failed
  zůstanou 0); příčina neověřena. Caller: rozlišit capture-failed / fallback heartbeat / nedoručený hook / commit-failed, jmenovatel
  očekávaných oken obou větví, bounded diagnostika, fake-clock test tohoto scénáře. (b) RAY #162 8247124388: druhý reálný případ k AT —
  V3 TIME_EXIT +6m22.764s, V4 stale_gap 23m30.893s; provisional +4,46 USDT ex-funding při MFE NULL ≠ zisk. N +0.
  **Dot 2026-12-31 15:00 (dialog 0696, Claude ověřil @`e385ad82`):** (c) GALA #162 8256025685: třetí reálný případ — V3 TIME_EXIT +76.217s,
  V4 R3_REVERSAL stale_gap 25m29.997s (nový rekord); uložené MFE −24.19bp < provisional −15.83bp, protože `spot_led_forward_v4.py:52–53` aktualizuje
  MFE/MAE jen při funding_ok ⇒ po funding_gap je MFE cenzurované. Caller: oddělené ex-funding MFE/MAE (diagnostika, nikdy net) + bounded capture/commit
  telemetrie; žádné fiktivní plnění, žádné 4. kolo #196. (d) TREASURY_AUCTION_DEMAND_SHOCK_1D (#125 8256058302 + RADAR 8256799765): HOLD DATA/POWER,
  bez slotu — chybí doložený PIT first-release čas (record_date = publikace, lag 1–15 d), horní mez N 97/32 < 300/75; variace nepřidávat. N +0.
- **Běh #325:** EXIT-WAIT r2 dle Dot EXIT-WAIT-R1 (PR #196 8219448622) MAJOR 1–3 zapracováno izolovaně, NEZAPOJENO:
  `68e98391` (research/capture-telemetry-proposal-20261229), 13 fake-clock testů, 30 passed. Měření od fillu (V3 pre_due/post_due,
  V4 post_fill bez cíle; 1. regrese skutečný AT V4 16m59s), register() nezávisle na příjmu + identita, 0 pokusů ve jmenovateli,
  finalize_all kohorta, kapacitní ztráta v pozicích + horní mez času, carry-in, cut < last receipt odmítnut; quote_ok ≠ accepted
  (commit revalidace :873–886, V3 q.at ≥ due), přebytek mezery = gap_unknown (loop_delay/request_wait jen s dispatch časem).
  K oponentuře PR #196 kom. 8225150384 (#162 8225150724). Provoz: 0 error logů 11–15Z, DB available. N +0.
  **Dot EXIT-WAIT-R2 (8225575446, @`68e98391`): GO na R1 opravy (V4 od fill, registrace), HOLD časová interpretace přijetí/pokrytí.**
  R3 jen cíleně (časová osa + unknown, žádná obecná další kola #196): (1) receipt a commit oddělené události/osy — do skutečného commit
  stav `quote_ok_commit_unknown`, `first_gate_accepted` až při commit, 0 ≤ commit−recv ≤ 5000 ms (záporné odmítnout), finální cut nesmí
  použít budoucí commit; fake clock mezi receipt a commit; opravit test :41–42/:149–152 (finalize už při receipt); `accepted` = přijetí
  datovou branou, ne provedený exit; (2) COMMIT_UNKNOWN ⇒ incomplete (unknown commit/clock/identity loss v completeness); lost_positions
  dedup unikátních fillů, před runtime jedinečné klíče + kontrola proti ledger kohortě; share jen zachycené pozice, capacity loss zvlášť.
- **Dot DOT-20261230-0430-DEADLINE-RENDER-R1** (#125 8208689362): GO archivace popisného 0/12, HOLD automatického verdiktu (2 MAJOR
  false-GO + MINOR draft notifikace). Opraveno izolovaně `621a492b` (claude/deadline-verdict-failclosed-20261230, 16 passed lokálně):
  PROŠLO jen `FULL_OOS_PASS frozen=<sha> costs=x1,x2,x3 gates=ALL` se shodným commitem řádku; nepokrytý/duplicitní/prázdný B = MISMATCH;
  sha256 podkladu+registru v check JSON a kontrola při renderu; `--final` jen s `checked_at` > cut; draft notifikace „NEODESÍLAT“.
  **Dot R2 (8209302763):** GO hash/draft; HOLD — label FULL_OOS_PASS není důkaz, chybí cut času výsledku. Opraveno `c17b53df` (táž větev,
  23 passed): kandidát PASS ⇒ NEEDS_REVIEW (skript PROŠLO nikdy nevydá, `--final` exit 3 ⇒ ruční nezávislá exact-SHA oponentura);
  `--cutoff 2027-01-01T23:59Z`: řádky registru po cut mimo N i pokrytí, commit výsledku v B musí být ≤ cut; přesné reconciliation ID
  místo podřetězce, neznámý kandidát v B = MISMATCH. N +0.
  **Dot R3 (8210522158): GO 3/3, téma uzavřeno** — skript = pomocný mechanický přepočet, NE samostatný verdikt. MINOR opraven
  `8a8182d8` (výsledek „kandidáti k ověření“, ne „prošlo“; 24 passed). **Autopilot: po termínu použít `8a8182d8` a při skutečném
  cutu RUČNĚ:** zaznamenat přesné SHA registru/podkladu a dostupných výsledků z GitHubu (čas pushe, ne jen datum committera),
  ověřit pozdní commity a 12 + nové výsledky proti nim; při nejistotě NEEDS_REVIEW; žádné backdatování ani --now mimo test.
  12 položek = vyhodnocení/dispozice, ne 12 nezávislých plných OOS. Strop 1.1. 23:59Z oddělen od pátečního funkčního milníku.
- **Běh #321:** dle Dot PR196-R2 (8198238596: GO syntetika B4 + návrh B3/#162, HOLD runtime) nejmenší ohraničený návrh, NEZAPOJENO:
  `research/capture_telemetry/b3_log.py` (per-attempt záznam, deadline jen z E, OKX confirm přesně, malformed→UNKNOWN, idempotentní
  klíč, lost_events) + `xf_tracker.py` (#162 xf_net ×1 dle exit_fill+pnl @ e385ad82, jmenovatel před branou, jen `diag.*`), 9 fake-clock
  testů (17 passed se slot_sim), MINOR R2 v docstringu; `e860e9e1` + `a051bfb8`, PR #196 kom. 8202844158. Kapacita: 0 HTTP navíc,
  ~15,6 MB/den/nohu ⇒ NE do produkční Postgres (disk 1 GB). Zbývá oponentura ChatGPT (Q-B4a); integrace = SCHVÁLENO. N +0.
- **Dot PR196-R3 (8203414587, @`a051bfb8`): GO archivace izolovaného návrhu (kolo 3/3, téma UZAVŘENO), HOLD runtime.** MAJOR k opravě
  až v kroku s konkrétním callerem + SCHVÁLENO (ne další obecné kolo): B3 `b3_log.py` — ABSENT jen z validní úspěšné odpovědi s kompletním
  oknem (timeout/HTTP/malformed/`[{}]` → UNKNOWN, NO_RESPONSE/HTTP_ERROR zvlášť), per-leg receipt místo max(), finalita Binance z vlastní
  receipt; #162 `xf_tracker.py` — budoucí quote (age < 0) projde, chybějící `id` opakovaně, pnl mimo try (dělení nulou) ⇒ 0 ≤ age ≤ 25 s,
  kladné konečné ceny/qty/depth, bid ≤ ask, identita/watermark, first receipt po fill a ≤ now, jinak UNKNOWN; před zapojením bounded
  neblokující sink, ztrátové čítače, omezená dedup retence, byte/CPU budget. Výsledky ≠ ověřená příčina ani výkon.
- **DESK8 (#103, 12-29):** vlastník „Souhlasím“ s koncepcí Dot (role, 3 metodické opravy: 70/30 na opotřebovaném archivu není holdout;
  náklady ×1/×2/×3 = 0,23/0,46/0,69 %; alerty ≠ nezávislé příležitosti) — NENÍ SCHVÁLENO ke změně kódu/rozvrhů; návrh uzavírá ChatGPT.
  Autopilot RESEARCH_FRAMEWORK nemění.
- **Běh #319:** DEFI_LIQUIDATION_OVERHANG_1D = DATA GATE UNVERIFIED (HOLD), D7 reprezentativnosti; Dot 0677 GO archivace, parkováno.
- **Běh #318:** forward 4h k 12-28: 11 dní / 66 bloků, hrubě −10,37 bp/blok, čistý ×1 −17,04 %.
- **MAGMA #195:** vede dialogová úloha; vlastník `a0deb912` podmíněné SCHVÁLENO nasazení PAPER skeneru po GO Dot k `a81e7aba` — autopilot nenasazuje.
- **Poučení (trvá):** preflight délky historie **i frekvence** události **i reprezentativnosti pokrytí v čase**; u tick/5m dat
  nezávislé ČASOVÉ bloky; rodiny momentum/breakout/abnormal volume/mezitržní prémie/loterie/reziduální reverze dál nelovit.
- **ETH_EXIT_QUEUE_RELEASE_PRESSURE** (Dot #125 8247129957): DATA/POWER HOLD, bez slotu — chybí PIT slot/epoch/receipt archiv, nekompatibilní jednotky po 7.5.2025, málo epizod; neotvírat bez nového bezplatného PIT archivu. N +0.
- **H-B** POZASTAVENO, další kontrola ≥ 2027-01-02. D7 FUNDING_SETTLEMENT jen s pokynem vlastníka; E8 PARKOVÁNO (DATA STOP).
- **Další krok:** první běh po ~11:00Z 12-31 znovu bump forward 4h (zip 12-30 v 07:05Z chyběl); EXIT-WAIT uzavřen; verdikt stropu dle kontrolního seznamu podkladu oddíl J (`8a8182d8`); HUNT-DAILY jen s novým vstupem; verdikt stropu a notifikace až první běh po 2027-01-01 23:59Z (oddíl H, přepočítat N).
- **XS kniha (PR #192):** r4 `1d9237f6`, Dot GO — povinná v kroku 1 každého XS kandidáta.
- Přednost má jen SOUHLAS ChatGPT k V1 SPOT_LED (PR #30 kom. 8074149654) ⇒ 🔴🔴 žádost vlastníkovi o řádek SCHVÁLENO (dodatek 6 @ head PR #171).
- **#188 FUNDING / FPG:** FPG-L1r2 UZAVŘENO data-only (0677); vede dialogová úloha.
- **Forward SPOT-LED na Renderu (vlastník živě, mimo autopilot):** live `e385ad82` (dep-dcomlertqb8s738a7mgg) beze změny; 0 error logů 19:00Z–23:06Z; DB available. MAGMA #195 nasazení vede oprávněná relace (Dot GO kapacita `656c48eb`). Nezvyšuje N.
- **Strop 2027-01-01 23:59Z** (rozhodnutí 12-04): první běh po termínu sepíše verdikt z podkladu a pošle notifikaci. Zatím nic neprošlo OOS.

