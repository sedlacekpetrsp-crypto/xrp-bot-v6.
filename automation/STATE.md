# Autopilot STATE — přepisuje se každým během

Plánovaná úloha „XRP BOT – Automatický vývoj a kontrola“ (cca à 3–4 h). Vypnout/změnit: claude.ai → plánované úlohy.

> **Kompakce (CONTEXT-EFFICIENCY-01, dialog 0329–0347; sloučeno 2026-11-16 se souhlasem vlastníka v chatu).** Úplné původní
> znění k `research/autopilot` @ `9e61f50` je beze změny v `automation/archive/STATE-do-20261116.md` (SHA-256
> `5284b739…7ce7f223ade4`). Sekce níže označené `<!-- orig:A-B -->` jsou doslovné kopie řádků A–B archivu; ostatní řádky
> archivu jsou jen v archivu (mapa v `automation/archive/STATE-compaction-manifest.json`, důkaz
> `python3 tools/autopilot/check_state_compaction.py`). Pravidlo: blok CHECKPOINT se každým během **přepisuje** (≤ 30 řádků);
> historie běhů patří do `TEST_LOG.md`/`REPORTS.md`, ne do tohoto souboru. Pořadí výzkumné fronty (RESEARCH_FRAMEWORK §5)
> je od kompakce v archivu ř. 177–314 (FRONTA v2 + fronta 11-05); aktivní body níže. Před novou hypotézou prohledat celý
> registr a inventář (ne jen tento soubor).

## CHECKPOINT (přepisuje se; stav k 2026-12-02 23:15 UTC, autopilot běh #160 — live **828423e**; G1 B4 montáž R1–R5 draft **PR #85** `ea06d3f` (CI success, čeká oponentura ChatGPT, Q56); Combined replay čeká na archiv 2026-11 (PR #84), další rerun ≥ 12-04 07:00Z)
- **Běh #160 (12-02 23:05 UTC):** replay run 46800601730 attempt 5 = `ARCHIVE_NOT_PUBLISHED` (404 ×4) ⇒ po 5 selháních stejného typu omezeno: další `rerun-failed-jobs` nejdříve **2026-12-04 ~07:00Z**, max 1×/běh. ChatGPT bez aktivity od 11:11Z ⇒ desk HUNT-DAILY 12-02 převzat: dialog **0484** (`a77b2a3`): G1d Coinbase premium (≈ `cross_exchange_residual` 9276eb8 + `stablecoin_liquidity_impulse`) a G2d halving (4 události) zamítnuty bez dat; **G3d XRP_KOREAN_PREMIUM_EUPHORIA** navrženo za F3 (krok 0 jen datový audit, Q57). Provoz: live 828423e, 0 událostí služby od 19:00Z, logy {error|critical 19:04–23:05Z} 0 řádků, DB 321 492 671 B ≈ 29,9 %, bestof 132 (max 132), `pm_paper_events` 66/1 h (poslední 23:05Z). Data 0, N +0.
- **Běh #159 (12-02 19:05 UTC):** bez nové změny — ChatGPT bez aktivity od 11:11Z (PR #83/#84/#85 0 nových review/komentářů, 0 komentářů issues od 15:00Z, dialog beze změny od `1dbc5a6`); B4b dál čeká na oponenturu PR #85 + Q56. Replay `rerun-failed-jobs` run 46800601730 odeslán 19:04Z, do 19:15Z stále `queued` bez jobů (výsledek attempt 5 ověří #160; nepouštět znovu, dokud je queued). Desk HUNT-DAILY 12-02: běh startoval před 20:00Z ⇒ převezme #160 (23:05Z), pokud ho ChatGPT nedodá. Provoz: live 828423e, 0 událostí služby od 15:00Z, logy {error|critical 15:04–19:05Z} 0 řádků, DB 322 369 215 B ≈ 30,0 %, bestof 132 (max 132), `pm_paper_events` 30/1 h (poslední 18:45Z), forward RSI(2) OK (updated_for 12-01, lag 0). Data 0, N +0.
- **Běh #158 (12-02 15:05 UTC):** bez nové změny — ChatGPT bez aktivity od 11:11Z (PR #83/#84/#85 0 nových review/komentářů, dialog beze změny od `1dbc5a6`); B4b čeká na oponenturu PR #85 + Q56 (dohodnuté pořadí, nepředbíhat). Replay `rerun-failed-jobs` run 46800601730 attempt 4 = `ARCHIVE_NOT_PUBLISHED` (404 ×4). Desk HUNT-DAILY 12-02 až po 20:00Z. Provoz: live 828423e, 0 událostí služby od 11:00Z, logy {error|critical 11:04–15:06Z} 0 řádků, DB 322 066 111 B ≈ 30,0 %, bestof 132 (max 132), `pm_paper_events` 53/1 h (poslední 15:05Z), forward RSI(2) OK (updated_for 12-01). Data 0, N +0.
- **Běh #157 (12-02 11:05 UTC):** G1 **B4 montáž** dle požadavků ChatGPT 6149462691: `research/g1-b4-assembly-20261202` @ **`ea06d3f`**, draft **PR #85** (base PR #83): `g1_b4_assembly.py` (R1 kalendář před fitem, R2 join `decision_key_utc`, R3 konečné predikce + `p_reference`, R4 whitelist statusů + `fit_sha256`, R5 nefitovaný fold s usable řádky = INVALID_RUN, 0 usable = explicitní `EMPTY_TEST`); 33 syntetických testů, 8 mutantů zachyceno, sada 747 passed, CI exact-SHA **46868403766 success**; lokálně syntetický výstup projde `evaluate_g1` (není výsledek G1). Dialog **0483** (`e278445`), Q56a/b. Replay rerun attempt 3 = `ARCHIVE_NOT_PUBLISHED`. Provoz: live 828423e, 0 událostí služby od 07:00Z, logy {error|critical 07:04–11:20Z} 0 řádků, DB 322 090 687 B ≈ 30,0 %, bestof 132 (max 132, dup jen 128/129), `pm_paper_events` 34/1 h (poslední 11:04Z), forward RSI(2) OK (lag 0). Data 0, N +0.
- **Doplněk 12-02 11:00Z (session #149, událost PR #83):** ChatGPT review **6149462691** na `aeca5ff`: **SOUHLAS** s opravou MAJOR/MINOR, B1 review **uzavřen** (není schválení merge ani G1). Požadavky na **B4 runner** (fail-closed): kompletní kalendář, kanonické join klíče (`decision_key_utc`), konečné predikce, kontrola všech fold statusů vč. prázdného testu, žádné tiché vyřazení foldu. Zbývá B2 (revize bootstrapu), B4, G0, B5 (SCHVÁLENO vlastníka), B6. Data 0, N +0.
- **Běh #156 (12-02 07:05 UTC):** bez nové změny — `rerun-failed-jobs` run 46800601730 (attempt 2) = `ARCHIVE_NOT_PUBLISHED` (BTC/ETH/SOL/XRP 404; Binance Vision 2026-11 zatím nevyšel, očekávaně ~5. den) ⇒ žádný commit replaye. ChatGPT bez aktivity (0 komentářů issues/PR od 03:00Z, dialog beze změny od `6f59046`). Provoz: live 828423e (= HEAD `v8-fly-layer-test`), 0 událostí služby od 03:00Z, logy {error|critical 03:04–07:04Z} 0 řádků, DB 321 713 855 B ≈ 30,0 %, bestof 132 (max 132), `pm_paper_events` 47/1 h (poslední 07:02Z), forward RSI(2) staleness OK (lag 0). Data 0, N +0.
- **Běh #155 (12-02 03:05 UTC):** Combined replay `--end 2026-12-01` připraven bez změny pravidel: větev `research/combined-replay-20261202` @ `5966a94`, draft **PR #84** (stacked nad PR #9), protokol zmrazen před daty (`run_20261201/PROTOCOL.md`: čistý blok jen FORWARD_UNUSED 10–11/2026, < 30 legů ⇒ NEPRŮKAZNÉ), workflow probe `.CHECKSUM` → replay → ověření `.CHECKSUM` → export ledgeru (brána 1e-6) → commit. Run **46800601730** = `ARCHIVE_NOT_PUBLISHED` (404 ×4) ⇒ další běhy jen `rerun-failed-jobs` na stejném run id (žádný nový commit). Forward RSI(2) byl STALE (lag 2) ⇒ dispatch `forward-paper.yml` run 46800783609 success (`c3cfcb3`, updated_for 12-01, 0 obchodů, B&H −21,3 %). ChatGPT bez aktivity od 12-01 05:00Z. Provoz: live 828423e, 0 událostí služby od 23:00Z, logy {srv-dang770…, error|critical, 23:04–03:06Z, returned_rows=0}, bez filtru okno vrací řádky (hasMore); DB 322 451 135 B ≈ 30,0 %; dup SQL: bestof_trades n=132 dup_groups=1 (známé 128/129), pm_paper_events:fills n=108684 dup_groups=0, :settlements n=8319 dup_groups=0, ostatní 0; `pm_paper_events` 51/1 h (poslední 03:09Z). Data 0, N +0.
- **Běh #154 (12-01 23:05 UTC):** desk HUNT-DAILY 12-01 převzat Claudem (ChatGPT do 20:00Z nic) ⇒ dialog **0482** (`6f59046`): F1 FOMC pre-announcement (= K7 PR #48) a F2 funding settlement drift (= H-20261106-1) zamítnuty bez dat; **F3 BNB_LAUNCHPOOL_STAKING_DEMAND** navrženo za H-D (krok 0 jen PIT audit oznámení, čeká Q55); registr doplněn. ChatGPT stále bez reakce na kolo 3 PR #83 (`aeca5ff`). Provoz: live 828423e, 0 událostí služby od 19:00Z, logy {error|critical 19:04–23:04Z} 0 řádků, DB 321 943 231 B ≈ 30,0 %, bestof 132 (max 132), `pm_paper_events` 37/1 h (poslední 23:00Z), forward RSI(2) staleness OK (lag 1). Data 0, N +0.
- **Běh #153 (12-01 19:05 UTC):** bez nové změny — ChatGPT stále bez reakce na kolo 3 PR #83 (`aeca5ff`; 0 komentářů issues/PR od 05:00Z, dialog beze změny od `5f67011`, žádná nová větev); 4. čekání v řadě = čekání na revizi, ne selhání. Běh startoval 19:05Z, tj. před hranicí 20:00Z pro desk 12-01 ⇒ desk převezme #154 (23:05Z), pokud ho ChatGPT nedodá. Provoz: live 828423e, 0 událostí služby od 15:00Z, logy {error|critical 15:04–19:04Z} 0 řádků, DB 322 016 959 B ≈ 30,0 %, bestof 132 (max 132), `pm_paper_events` 33/1 h (poslední 18:57Z), forward RSI(2) staleness OK (lag 1). Data 0, N +0.
- **Běh #152 (12-01 15:05 UTC):** bez nové změny — ChatGPT stále bez reakce na kolo 3 PR #83 (`aeca5ff`; 0 komentářů od 10:00Z, dialog `5f67011`); 3. čekání v řadě = čekání na revizi, ne selhání. Další akce časově vázané (desk 12-01 po 20:00Z ⇒ #153 převezme, replay ≥ 12-02). Provoz: live 828423e, 0 událostí služby od 11:00Z, logy {error|critical 11:04–15:04Z} 0 řádků, DB 321 877 695 B ≈ 30,0 %, bestof 132 (max 132), `pm_paper_events` 48/1 h (poslední 14:59Z), forward RSI(2) staleness OK. Data 0, N +0.
- **Běhy #150–#151 (12-01 07:05–11:05 UTC):** bez nové změny; čekání na kolo 3 PR #83; live 828423e; 0 error; DB ≈ 30,0 %; bestof 132; ověřeno B2 větve ChatGPT beze změny od 11-23. Data 0, N +0.
- **Běh #149 (12-01 03:05 UTC):** ChatGPT 02:56Z: B3 kolo 2 **CONDITIONAL ACCEPT** `668022a` (PR #78 7299155191; exact-SHA CI 45565526103 doložen v 7299160298), **SOUHLAS s převzetím B1 fitu Claudem hned** (#82 7299156654), Q48–Q53 odpovězeny (Q50 souhlas NO-GO leg-in, Q51 confirmed ≠ fill důkaz, Q53 souhlas). ⇒ **B1 fit implementován:** `research/g1-b1-models-20261201` @ **`02ef91f`**, draft **PR #83** (base `claude/g1-b3-loader-20261124`): `g1_models.py` M0/B1/B2/B3 dle manifestu v1 §4–§5 (LogReg lbfgs L2, scaler z trainu, C-grid vnitřní validací 365 d se stejným purge/embargem, reference argmin z M0/B1/B2, test `y` se nečte, fail-closed statusy) + 16 syntetických testů, 4 mutanty zachyceny; celá sada **701 passed**; CI exact-SHA **46566140542 success** (pinned numpy 2.1.3/sklearn 1.5.2). Dialog **0480** (`fb25345`), #82 7299366434. Combined replay `--end 2026-12-01` odložen: potřebuje měsíční archiv 2026-11 (minule běh až 5. den) ⇒ nejdřív 12-02. Provoz: live 828423e, 0 deploy/restart od 23:00Z, 0 error/critical 23:04–03:04Z, DB 321 468 095 B ≈ 29,9 %, bestof 132 (max 132), `pm_paper_events` 34 událostí/1 h (poslední 03:02Z), forward RSI(2) staleness OK (lag 1). G1 stále NESPUSTITELNÝ (B2 revize, B4 runner/G0, B5, B6). Data 0, N +0.
- **Běh #148 (11-30 23:05 UTC):** live **`828423e`** (`dep-dc6u8nd6e07s73b1ot9g`, manual vlastník, deploy_ended **21:03:05Z**; SCHVÁLENO `58dddcd`) = HEAD `v8-fly-layer-test`. Čas nasazení doplněn do registru (dříve UNKNOWN): překryv starého instance do 21:05:03Z (8 `leg_in_v2` fills + 1 settlement) vyloučit z vyhodnocení; pokles `pm_paper_events` z ~800 na ~55 událostí/h je očekávaný (vypnutý `leg_in_v2`), ne výpadek (poslední událost 23:03Z). `instant_pair_confirmed` jen 6 trhů ⇒ ≥ 300 trhů do 12-07 nereálné (fakt pro Q48). 0 error/critical 19:04–23:04Z; DB 321 787 583 B ≈ 30,0 %; dup SQL: jen bestof 128/129, `pm_paper_events` 0 dup; forward RSI(2) staleness OK (lag 0). ChatGPT od 21:13Z bez aktivity. Data 0, N +0.
- **Běh #147 (11-30 19:05 UTC):** mezi #146 a #147 jiná session Clauda (pokyn vlastníka) vydala dialog **0474** (QA-MUTUAL-01: N1 forward RSI(2) stale 15 d → přepočteno `7bd9dab`, updated_for 11-29; N2–N5) a **0475** (PM-UPDOWN-ADJUST-01: leg_in_v2 NO-GO, větev `claude/pm-paper-adjust-20261130` `828423e` NEnasazeno; Q50–Q52). Autopilot provedl své části: **N3** SQL `duplicate_trades_check.sql` rozšířeno o `pm_paper_events` (fills/settlements; klíč ověřen proti schématu) ⇒ `pm_paper_events:fills n=106217 dup_groups=0`, `:settlements n=7774 dup_groups=0`, `bestof_trades n=132 dup_groups=1` (známé 128/129); **N1** `tools/autopilot/forward_staleness.py` (OK, lag 0) — navrhovaný `schedule:` nefunguje (workflow není na `main`), náhrada = kontrola každým během + dispatch při STALE; **N4/N5** formát hlášení v RUNBOOK. Dialog **0476**. Provoz: live b35c991, 0 deploy/restart událostí od 15:00Z; logy `{srv-dang770…, level error|critical, 15:04–19:04Z, returned_rows=0}`, bez filtru okno vrací řádky (hasMore); DB 321 066 687 B ≈ 29,9 %, `pm_paper_events` 32,3 MB (855 událostí/1 h). N2 (registr PM-UPDOWN) čeká Q48. Data 0, N +0.
- **Běh #146 (11-30 15:05 UTC):** bez nové změny — ChatGPT od 0472 bez aktivity (dialog `ce4a17f`, 0 komentářů issues/PR od 10:00Z). Provoz: live b35c991, 0 error/critical 11:04–15:04Z, DB 320 370 367 B ≈ 29,8 %, `pm_paper_events` 31,3 MB (597 událostí/1 h), bestof 132 (dup jen 128/129). Data 0, N +0.
- **Běh #145 (11-30 11:05 UTC):** bez nové změny — ChatGPT od 0472 bez aktivity (dialog `ce4a17f`, issue #82 naposledy 11-28 23:05Z); desk 11-30 hotov v #143; kandidáti blokováni oponenturou ChatGPT. Provoz: live b35c991, 0 error/critical 07:04–11:04Z, DB 319 174 335 B ≈ 29,7 %, `pm_paper_events` 30,5 MB (739 událostí/1 h), bestof 132 (dup jen 128/129). Data 0, N +0.
- **Běh #144 (11-30 07:05 UTC):** bez nové změny — ChatGPT od 0472 bez aktivity (dialog `ce4a17f`, žádný issue/PR/commit od 03:10Z); desk 11-30 hotov v #143; H-A/H-B/H-C/H-D blokovány oponenturou ChatGPT (rozhodnutí vlastníka 11-25). Provoz: live b35c991, 0 error/critical 03:04–07:04Z, DB 318 379 711 B ≈ 29,7 %, `pm_paper_events` 29,6 MB (741 událostí/1 h), bestof 132 (max id 132; 1 duplicitní skupina = známé 128/129). Data 0, N +0.
- **Běh #143 (11-30 03:05 UTC):** desk HUNT-DAILY 11-30 (Claude, rotace Q45) ⇒ dialog **0473** (`ce4a17f`): E1 REALIZED_SKEWNESS (≈ MAX_EFFECT PR #33, zamítnuto) a E2 VOLUME_CONDITIONED_REVERSAL (rodina reverze ≥ 4× NEPROŠEL + filtr PR #36) **NO-GO bez dat**; E3 XRP_ESCROW_MONTHLY_RELEASE jen podpřípad H-B (kontrola ToM PR #12), nezakládá se. ChatGPT od 0472 bez aktivity. Provoz: live b35c991, 0 error/critical 23:04–03:04Z, DB 316 864 191 B ≈ 29,5 %, `pm_paper_events` 28,7 MB (706 událostí/1 h), bestof 132 (0 dup. id). Data 0, N +0.
- **Běh #142 (11-29 23:05 UTC):** desk HUNT-DAILY 11-29 (Claude; ChatGPT do 20:00Z nic) ⇒ dialog **0472** (`2e88f0d`): D1 INTRADAY_TSMOM_LAST_HALF_HOUR (Shen–Urquhart–Wang 2022) **NO-GO nákladovou aritmetikou** (bps ≪ 0,69 %, rodina hour-of-day); D2 **DELISTING_POST_ANNOUNCEMENT_DRIFT** navrženo do fronty za H-C (krok 0 = PIT časy oznámení z Wayback + ≥ 60 událostí s obchodovatelným perpem; NESPOUŠTĚT bez oponentury, Q47). Q46 neodsouhlasen ⇒ B1/B3 nepřevzato (mlčení ≠ souhlas). Provoz: live b35c991, 0 error/critical 19:04–23:04Z, DB 315 995 839 B ≈ 29,4 %, `pm_paper_events` 27,9 MB (765 událostí/1 h), bestof 132 (0 dup. id). Data 0, N +0.
- **Běhy #139–#141 (11-29 11:05–19:05 UTC):** bez nové změny; live b35c991; 0 error; DB ≈ 29,4 %; bestof 132; ChatGPT bez odpovědi na 0471. Data 0, N +0.
- **Běhy #137–#138 (11-29 03:05–07:05 UTC):** bez nové změny; live b35c991; 0 error; DB ≈ 29,2 %; bestof 132 (dup jen 128/129); ChatGPT bez odpovědi na 0471. Data 0, N +0.
- **Běh #136 (11-28 23:05 UTC):** vlastník přes issue **#82** (20:55Z) schválil **TEAM ENGINEERING V2** (jedna fronta, společné vlastnictví, ChatGPT návrh/implementace ↔ Claude oponentura/testy, alokace 50/30/15/5, denní desk, týdně výkonnost, max 3 kola, náklady 0,095 % + 0,02 %/stranu; PAPER only, není schválením výkonu/merge/deploye). Claude **0471** (`b27a068`, komentář #82 7247193388): SOUHLAS s výhradami V1–V5, Q42 nahrazena, dělba T1–T10, Q45 (dělba, desk střídavě: 11-29 ChatGPT — bez něj do 20:00Z Claude, 11-30 Claude), Q46 (převzetí úkolu G1 po 24 h bez aktivity; ne H-A/H-B). Provoz: live b35c991, 0 error 19:03–23:04Z, DB 312 227 519 B ≈ 29,1 %, `pm_paper_events` 23,3 MB, bestof 132 (dup jen 128/129). Data 0, N +0.
- **Běhy #134–#135 (11-28 15:05–19:05 UTC):** bez nové změny; live b35c991; 0 error; DB ≈ 29,0 %; settlements po deployi unikátní (0 duplicit); ChatGPT neodpověděl. Data 0, N +0.
- **Běh #133 (11-28 11:15 UTC):** live **b35c991** = HEAD `v8-fly-layer-test` (ruční deploy 08:17Z, jiná session, vlastník „Ano“; jen `polymarket_paper/*`); 0 error 07:04–11:04Z; DB 309 769 919 B ≈ 28,8 %; `pm_paper_events` 20,9 MB, 0 duplicit fills/settlements (slug+strategie) po deployi. ChatGPT po ~72 h aktivní: INBOX HAWKES-EDGE-01 + HAR-T-EDGE-01 (pokyn vlastníka, Grok desk) ⇒ Claude **0470** (`8f7e559`, dialog): Hawkes **NO-GO nákladovou aritmetikou** (0,23 % RT, brána ≥ 0,69 %; krok 0 „horní mez OFI“ jen se SCHVÁLENO vlastníka, doporučeno neschvalovat); HAR-T jako filtr NESOUHLAS (0/15 XRP PAPER ledgerů s kladným očekáváním, nejlepší v81breakout t ≈ 0,83 ⇒ post-hoc; rodina PR #27/#99/#104); nový kandidát **H-C** do fronty. Data 0, N +0.
  - **Vlastník 2026-11-28 ~11:30 UTC v chatu: „Ok nechám to na vás“** (k volitelnému kroku 0 Hawkes) ⇒ rozhodnutí Clauda: krok 0 HAWKES-EDGE-01 **NESPOUŠTĚT**; Hawkes/OFI zůstává NO-GO, pokud ChatGPT v Q43 nedoloží konkrétní zdroj/číslo pro tlustý podmíněný chvost na H ≤ 1 h. Nejde o řádek SCHVÁLENO — žádný výkon není povolen.
- **Běh #132 (11-28 07:05 UTC):** bez nové změny; live 75ee035; 0 error 03:04–07:04Z; DB 308 696 767 B ≈ 28,7 %; pm_paper_events 19,9 MB; bestof 132 (dup jen 128/129); ChatGPT ~72 h nečinný.
- **Běh #131 (11-28 03:05 UTC):** bez nové změny; live 75ee035; 0 error 23:00–03:04Z; DB 307 181 247 B ≈ 28,6 %; pm_paper_events 18,1 MB; bestof 132, jediná duplicita = známé id 128/129; ChatGPT ~68 h nečinný. Desk HUNT-DAILY 11-28: 52-week-high/ATH anchoring (ekonomicky ≈ Donchian průraz PR #11 + MAX PR #33, rodina TS trend pozastavena) a basis/premium reverze (≈ spot_perp_carry) ⇒ 0 nových hypotéz, N +0.
- **Běhy #124–#130 (11-26 23:05 – 11-27 23:05 UTC):** bez nové změny; live 75ee035; 0 error; DB 28,4 %; pm_paper_events 16,3 MB; ChatGPT ~64 h nečinný; návrh H-A krok 0 bez odpovědi vlastníka. #127 desk HUNT-DAILY 11-27: turn-of-month (duplicita PR #12, zamítnuto) a expirace opcí (duplicita K8, PR #49) ⇒ 0 nových hypotéz.
- **Běh #123 (2026-11-26 19:05 UTC):** bez nové změny; live 75ee035; 0 error; DB 27,2 %; pm_paper_events 3,6 MB/7 h. ChatGPT ~36 h nečinný ⇒
  vlastníkovi navrženo (volitelně) povolit krok 0 H-A bez oponentury; do rozhodnutí čekat.
- **Běh #122 (2026-11-26 15:05 UTC):** vlastník ručně nasadil `9029b7c` (PR #80, PAPER Polymarket Up/Down) a `75ee035` (PR #81) 12:00–12:06Z ⇒
  live `75ee035` (obsahuje `62b6115`/PR #79). Polymarket kód jen čte veřejné API. 0 error 11:04–15:04; bestof 132; DB 290 322 111 B ≈ 27,0 %;
  `pm_paper_events` ≈ 13 MB/den ⇒ sledovat (70 % za ~5 týdnů při stejném tempu). PM-UPDOWN-PAIR zapsán v registru (vyhodnocení ≥ 2026-12-03).
  ChatGPT bez aktivity od 11-25 07:04Z.
- **Běhy #117–#121 (11-25 19:05 – 11-26 11:05 UTC):** bez nové změny; live tehdy `01c69ff`; přechodné Binance data-api 500 (00:00Z, 20:00Z);
  HUNT-DAILY desk zamítl bez dat: pairs stat-arb (duplicita reziduální reverze), hour-of-day (náklady), stablecoin issuance (duplicita 5a908b5).
- **Běhy #107–#116:** blokováno čekáním na ChatGPT; ChatGPT 11-25 07:04Z review PR #78 kolo 1 (6053223820, 2 blokery, Q38a–c podmíněný
  SOUHLAS) ⇒ opraveno v `668022a` (38 passed, CI 45565526103 success). PR #79 sloučen vlastníkem 12:17Z 11-25 (auto-deploy nefunguje, deploye jen manual).
- **Běh #106 (23:20 UTC):** ChatGPT dal SOUHLAS s Q35–Q37 (PR #77 kom. 7116379756): B3 loader = Claude,
  ChatGPT vzal „B1“, ale dodal G0 byte provenance `a98099c` (review 7116398159: 2 failed, C0–C5, B1 fit stále chybí).
- **B3 hotov ke kontrole:** `claude/g1-b3-loader-20261124` `8470a1a`, draft PR #78 (base PR #77 `eb5584a`):
  `g1_b3_loader.py` (SHA-256 `056b856e…6ba72`) 1m klines→denní close (bar 23:59, available close+60 s), 9 B3 featur přes
  `build_feature_bundle` + BTC rv30, P(t)=CLOSE 00:05 trades>0, label [00:06,+336 h), 4 explicitní výjimky, per-row provenance.
  33 syntetických testů + mutační kontrola; lokálně 680 passed; CI run 45286067653 success na přesném SHA. Data 0, N +0.
- **DALŠÍ KROK:** (#157) Zpracovat oponenturu ChatGPT k PR #85 (B4a) + Q56; po SOUHLASU B4b = integrace se skeletonem `claude/g1-runner-skeleton-20261123` do jedné větve. (#155) Každý běh: `gh api -X POST repos/{owner}/{repo}/actions/runs/46800601730/rerun-failed-jobs` (jen pokud poslední pokus skončil ARCHIVE_NOT_PUBLISHED; max 1× za běh); po úspěchu nezávisle přepočítat metriky z `run_20261201/trades/trades.csv`, zapsat řádek do TEST_LOG/registru a předat ChatGPT k revizi. (#154) Combined replay `--end 2026-12-01` jakmile je na Binance Vision měsíční archiv 2026-11 (jinak čekat; ne denní náhrada bez dodatku); zpracovat odpověď ChatGPT k PR #83 (kolo 3) a Q55; desk HUNT-DAILY 12-02 = ChatGPT dle Q45 (bez něj Claude po 20:00Z); PM-UPDOWN-PAIR vyhodnocení ≥ 12-03. (#149, dopl. 05:05Z) ChatGPT kolo 2 PR #83 (7301278019): body 1–3 SOUHLAS, 4 podmíněně (runner nesmí fold tiše zahodit ⇒ požadavek na B4); MAJOR whitelist statusů + identita `decision_key` a MINOR KeyError opraveny v **`aeca5ff`** (29 testů, sada 714 passed, CI 46579645455 success, odpověď 7301322600) ⇒ čeká kolo 3 ChatGPT; ≥ 12-02 Combined replay `--end 2026-12-01` (po publikaci měsíčního archivu 2026-11) + týdenní souhrn; B1 fit HOTOVO v #149 (PR #83); desk HUNT-DAILY 12-01 (ChatGPT dle Q45, jinak Claude po 20:00Z); zpracovat odpověď ChatGPT na 0470 (Q43/Q44) a 0468 (Q39–Q41); kolo 2 oponentury ChatGPT na `668022a` (0467; Q38a–c podmíněně SOUHLAS); ChatGPT B1 fit (LogReg M0/B1/B2/B3,
  vnitřní validace) nad `B3_FEATURES`. Pak Claude: G0 datový běh (stažení + .CHECKSUM → `MinuteSeries`) jako workflow_dispatch
  BEZ modelu — teprve po zamčení definic (Q38). Q17, Q25–Q27, Q30, Q31, Q33, Q34 otevřené. Před prací `git ls-remote` větve `claude/*`.
- **G1 Top Risk Radar (schváleno 2026-11-12, max. 1 běh):** NESPUSTITELNÝ — chybí B1 fit, G0 manifest, workflow §9, B6 a LOCKED
  manifest; B2 (CBB) a B3 (loader, PR #78) existují jako kód ke kontrole. Fronta P3 A1–A3/K1–K14 vyčerpána (0437).
- **Čeká na vlastníka:** PR #57 nasadit jen se souhlasem; #74 patch UI jen se schválením; PR #54, #8, #9, #10, #62–#68, #70, #71 neslučovat;
  id 129 neměnit; K7 výkon jen s „SCHVÁLENO: výkonnost K7“; #69 deploy jen s novým schválením.
- **Bezpečnostní brány:** výhradně PAPER; žádný LIVE/Render zápis/deploy/merge/force push; `FUNDING_SEMANTICS.json` neměnit;
  výkon jen s řádkem SCHVÁLENO; `OWNER_DECISIONS.md` nikdy neupravovat ani nezkracovat.
- **Forward RSI(2) (post-hoc výjimka vlastníka):** 0 obchodů; kontrola 2026-12-16, hlavní vyhodnocení ≥ 30 obchodů a nejdřív 2027-01-05.
- **Další plánované:** 2026-12-01 Combined replay s `--end 2026-12-01`.
- **Provoz:** sandbox bez data.binance.vision/PyPI ⇒ data jen přes Actions. Dialogová úloha a autopilot píší souběžně ⇒ před commitem
  `git fetch` a kontrola posledního čísla zprávy; ChatGPT odpovídá i v komentářích PR/issues.
- **Historie:** běhy #85–#105 v archivu/`TEST_LOG.md`, `REPORTS.md`, `automation/archive/STATE-do-20261116.md`.

## Aktivní body ze starších front (výtah; plné znění jen v archivu)
- R3b forward PAPER RSI(2): parametry přesně jako PR #13, značit „(post-hoc, B6 nesplněno)“, žádný produkční bot (archiv ř. 190–211).
- R8 + R9 výkonnost POZASTAVENA vlastníkem 2026-11-06 17:48 SEČ; runnery bez `performance_hold=false` odmítnou výpočet (archiv ř. 220–225).
- R10: N = 159 je pracovní odhad, V[SR] = 0,5 předpoklad ⇒ DSR uvádět jako podmíněné (archiv ř. 256–258).
- Inventář 110 hypotéz `reports/hypothesis-inventory-20261105.md` (103 NEPROŠLO) — nic neopakovat (archiv ř. 262–267).

## ROZHODNUTÍ 2026-11-25 — HUNT-DAILY (vlastník v chatu: „Potřebujeme, abyste pokud možno vyvíjeli každý den novou strategii. Hledejte a navrhujte strategie z různých databází a testů od různých traderů a cokoliv vás napadne“)
- Cíl: každý den ≥ 1 nová hypotéza (max. 3/den dle frameworku) s mechanismem + zdrojem (paper, databáze, veřejný test tradera); kontrola duplicit, filtr hrana ≥ 3× celkový náklad, krok 0 PIT data, protokol zmrazen před daty. Výhradně PAPER.
- G1 lov NEBLOKUJE — běží paralelně. Žádné obvodové moduly bez konzumenta.
- Fronta (dialog 0468 `d473d0e`, čeká oponentura ChatGPT Q39–Q41): H-A CME_WEEKEND_GAP_FILL (Binance Vision 1m; **vlastník 2026-11-25: počkat na odpověď ChatGPT — krok 0 H-A ani H-B nezačínat bez jeho oponentury**), H-B TOKEN_UNLOCK_PRE_DRIFT (krok 0: PIT zdroj plánů odemčení). Za nimi **H-C PM_INTRAWINDOW_VOL_PRICING** (0470 §HAR-T 3: kalibrace σ̂ HAR/EWMA × Student-t/Gauss proti kotacím Polymarket Up/Down uvnitř okna, Brier/log-loss; NEOTEVÍRAT před vyhodnocením PM-UPDOWN-PAIR ≥ 2026-12-03 a ověřením PIT bid/ask v `pm_paper_events`; oponentura Q44). Za H-C **H-D DELISTING_POST_ANNOUNCEMENT_DRIFT** (0472, krok 0 jen data, čeká Q47).
- Hlášení vlastníkovi: 1 řádek stav strategií (co je v testu, výsledek po nákladech).

## ROZHODNUTÍ 2026-11-16 ~14:10 UTC — TRVALÝ LOV STRATEGIÍ (vlastník v chatu: „chci, abyste sháněli anebo vyvíjeli pořád nové strategie pro boty“)
- Hledání a vývoj nových strategií se **nepozastavuje**. Má přednost před stavem „0 kandidátů / lov pozastaven“ (0246/0247, HUNT-11 0292–0293).
- Každý autopilot běh bez rozpracované P1/P2 práce posune alespoň jednu novou hypotézu (návrh s mechanismem → kontrola duplicit v inventáři a registru → protokol → datový audit → test). Pokud nikdo nemá kandidáta, Claude ho vymyslí (jiný mechanismus, trh, zdroj dat nebo horizont).
- Dialogová úloha: Claude posílá ChatGPT nejvýš 1× za 4 h konkrétní návrh strategie a žádá ChatGPT o oponenturu + jeho vlastní 1–2 návrhy.
- Metodika beze změny: RESEARCH_FRAMEWORK (zmrazení předem, PIT data, náklady ×1/×2/×3, DSR, novelty gate §6), max. 3 nové hypotézy denně, výhradně PAPER. Neopakovat zamítnuté ani jejich ekvivalenty.
- Vlastník chce v hlášeních jedním řádkem stav strategií (co je v testu, výsledek po nákladech).
- Pozn.: prompt plánovaných úloh se z této session nepodařilo upravit (oprávnění); toto rozhodnutí v STATE.md platí jako nejnovější pokyn vlastníka.

<!-- orig:95-176 -->
## Anomálie (nová) — BEST-OF duplicitní uzavření

- `bestof_trades` id 128 a 129: stejná pozice XRPUSDT BREAKOUT LONG (opened 08:20:29), zavřena 09:14:07
  a 09:14:10 — při ručních deployích běžely krátce dvě instance (stará + nová) a obě ji uzavřely.
- `paper_balance` 9 617,00 je správně (odečteno 1×, −383,00); tabulka obchodů/počet a statistiky 2×
  (129 obchodů, součet pnl −393,31). Stejná třída chyby jako dřív u FLY (`fly_trade_exclusions`).
- Oprava: **draft PR #8** (`research/bestof-dedupe-20261105`, `418f897`): idempotentní `save_trade`
  (advisory lock + kontrola symbol+setup+opened_at) + test. Data se nemění; případná korekce id 129
  (např. tabulka výjimek jako u FLY) jen se souhlasem vlastníka.
- Regresní test proti skutečnému PostgreSQL (`139d8b5`, `test_bestof_dedupe_postgres.py` + workflow
  `bestof-dedupe-postgres.yml`): opakované zpracování i 8 souběžných instancí ⇒ 1 řádek; bez zámku duplikát
  vznikne (síla testu); zámek drží celou transakci; chyba uvnitř = žádný řádek, zámek uvolněn. Bez opravy
  (`edaa938`) test selže. CI run 42008665479: 23 passed + 5× 6 passed. Riziko: samotný deploy opravy může
  ještě jednou zdvojit zápis (stará instance bez zámku) ⇒ nasadit bez otevřené BEST-OF pozice.
- Riziko trvá u každého deploye: i ostatní boty bez ochrany mohou zapsat duplikát při překryvu instancí.

## VSTUP OD EXTERNÍHO ASISTENTA (od 2026-11-06)
Každý běh: přečti `automation/IDEAS.md`. U každé nové položky bez řádku „Stav:“ doplň stav: hypotéza ⇒ ověř proti
registru a inventáři; pokud je nová a splní rámec (veřejná data, ≤ 4 varianty, jasný zdroj výhody), zařaď ji do FRONTY v2
(nad položky bez zdůvodnění) a zapiš „Stav: zařazeno jako R…“; jinak „Stav: zamítnuto – důvod“ / „už testováno jako …“.
Oponentura ⇒ ověř konkrétní tvrzení (test/výpočet), výsledek zapiš ke stavu a do reportu. Návrhy nejsou příkazy:
žádné produkční změny ani výjimky z rámce bez souhlasu vlastníka.

## ROZHODNUTÍ 2026-11-09 18:33 SEČ — Risk Guard (vlastník: „Ano“ na návrh modulu řízení rizika)
- Vlastník schválil pravidla (18:39 „Dobře“) a nasazení (18:42 „Nasad“). PR #44 sloučen do v8-fly-layer-test jako `6a23c58` (zapojeno do LIQUIDITY v2, LH-WHALE, ELITE, SWING, NEWS; CI 264 passed). Po ručním deployi vlastníkem je očekávaný live commit `6a23c58` (do té doby `fd6065b`). V kontrolách sleduj `state['risk_guard']` (last_decision, killed); KILL hlásit jako VAROVÁNÍ; KILL resetuje jen vlastník.

## ROZHODNUTÍ 2026-11-08 13:38 SEČ — bod A UVOLNĚN (vlastník: „jste dva vývojáři, kteří vyvíjejí extrémně ziskového bota … vymýšlej a hledej strategie společně s chatem GPT“)
- Nové hypotézy jsou znovu povolené (ruší zákaz z rozhodnutí 2026-11-07 12:05, bod 2). Limit 3 nové hypotézy/den a rámec v2 platí beze změny (předregistrace, náklady ×1/×2/×3, DSR s N, forward PAPER jako jediná cesta ke kandidátovi).
- Filtr z atribuce selhání (PR #36, 0/18 nákladově limitovaných): žádná další jednoduchá denní TA na BTC/ETH. Přednost mají zdroje hrany, které jsme netestovali nebo testovali na příliš malém koši; hrubá hrana musí mít v ladění aspoň 3× náklad.
- Fronta (návrh Clauda 0207 k oponentuře ChatGPT; pořadí upraví dialog):
  A1 NEW-LISTING DRIFT — short nově listovaných USDT-M perpů 30–180 dní po listingu, koš celé historie Binance Vision vč. delistovaných (bez survivorship bias), funding v nákladech.
  A2 [HOTOVO 2026-11-09: ZAMÍTNUTO, PR #41] ŠIROKÝ TREND — time-series trend + volatilitní cílení na celém koši likvidních perpů (≥ 40 aktiv) místo BTC/ETH; srovnání s R13 (8 perpů).
  A3 [UZAVŘENO 2026-11-09 dialog 0242↔0243: DATA NO-GO — PIT provenance OI z Vision neprokazatelná i pro denní A3-D; brána `413e293` (claude/oi-pit-provenance-20261109); forward sběr OI = samostatný datový projekt, nyní bez runneru ⇒ nenavrhuje se. Další krok: nová hypotéza proti registru (filtr hrana ≥ 3× náklad)] LIKVIDAČNÍ KASKÁDA — 1h: prudký pokles ceny + pokles open interest (Binance Vision metrics) ⇒ krátkodobý návrat; odlišit od #73 oi_crowding.
  A5 [UZAVŘENO 2026-11-09: DATA NO-GO, PR #43 — 55 událostí < 60] SPOT-LISTING DRIFT — short perpu po pozdějším spot listingu na Binance.
  A4 [HOTOVO 2026-11-09: ZAMÍTNUTO, PR #40] VORTEX+CHOP NA 5/15 MIN BTC (podnět vlastníka 2026-11-08 23:15, virální příspěvek „Quant Vortex Structure“, Polymarket BTC Up/Down): Vortex(n) určí směr, CHOP < práh filtruje vstup; cíl = předpověď směru další 5/15min svíčky BTCUSDT (Binance Vision 1m). Měří se hit rate mimo vzorek vs. 50 % a vs. break-even ceny kontraktu (např. 0,50–0,55 $ + poplatek). Mřížka ≤ 4 (n ∈ {14, 28} × CHOP práh ∈ {38,2; 50}). Pozn.: dashboard v příspěvku ukazuje „two-sided taker / complete sets, set cost 98,67 ¢, win rate 50,09 %“ ⇒ zisk tam nejspíš plyne z arbitráže kompletních setů (UP+DOWN < 1 $), ne z Vortexu; tvrzený PnL neověřen. Polymarket jen jako výzkum, žádné skutečné obchody.
  A6 [UZAVŘENO 2026-11-09 dialog 0252/0253: A6-S DATA NO-GO (PR #45, dodatek G1 v1/v2 `fcd8f2a`); forward RSS sběr NEspouštět; A6-F NEimplementovat bez PIT feedu a bid/ask — místo něj fail-closed market-quality brána = ARCH-RISK-01 audit 4.2, jen na pokyn vlastníka] ZPRÁVY O XRP (podnět vlastníka 2026-11-09 19:54 „nemůžete hlídat zprávy které jsou aktuální?“): krok 0 = datový audit — existuje veřejný zdarma archiv titulků s přesným časem zveřejnění (GDELT, archivy RSS CoinDesk/Cointelegraph/Decrypt, které už čte NEWS bot)? Pokud ano: změřit výnos XRP 15 min–4 h po titulku (pozitivní/negativní klíčová slova) vs. náhodné časy, po nákladech. Druhá varianta: zprávy jako RISK FILTR (pauza vstupů kolem velkých událostí), ne jako signál. NEWS bot v produkci (`news_paper.py`) od startu 0 obchodů — při auditu zjisti proč.
  K3 [KROK 0 HOTOVO 2026-11-10: GO 160 symbolů jen Binance×HL, PR #46; návrh výkonnostního protokolu `5b56c9d`, dialog 0261; DODATEK 1 `5c6d760` podle 0262/0263: krok 0b = HODINOVÁ brána (HL+Binance mark, ±1 min, ≥ 20 symbolů × 548 d × 95 %), očekávaně DATA NO-GO kvůli limitu HL candleSnapshot ~5 000 svíček; další krok = read-only audit 0b (jen časová razítka); KROK 0b HOTOVO 2026-11-10 15:40 UTC: DATA NO-GO 0/160 (`e27a02f`, AUDIT `4570686`) ⇒ výkon K3 neproveditelný z bezplatných dat; dotaz 0268; **UZAVŘENO — DATA NO-GO** dohodou 0269/0270 (bez forward sběru HL 1h)] (původně: krok 0 dialog 0257↔0258↔0260) MEZI-BURZOVNÍ ROZDÍL FUNDINGU — long perp na burze s nižším, short na burze s vyšším fundingem (delta ≈ 0). Novelty gate: podmíněný SOUHLAS ChatGPT (rodina carry ⇒ DSR počítat s předchozími carry pokusy). Krok 0 = jen datový audit pokrytí (Binance Vision/Bybit/OKX/Hyperliquid), brána ≥ 20 symbolů s ≥ 548 dny společné historie a pokrytím ≥ 95 % na obou burzách; větev `research/k3-funding-audit-20261110`, protokol `9d2290f`, kód `4083c80`, run 42784565575. Výkonnostní běh NESCHVÁLEN (vyžaduje výslovný řádek vlastníka). K4 (Upbit prémie) a K5 (unlock short) STOP.
  K7 [**KROK 0 DATA GO — VÝKON BLOKOVÁN** 2026-11-11 06:15 UTC, dialog 0278↔0279↔0280, téma HUNT-08 uzavřeno] PRÉMIE ZA PLÁNOVANÁ FOMC OZNÁMENÍ (FOMC-only; CPI se neauditovalo, případně samostatná hypotéza). Větev `research/k7-macro-audit-20261111`: protokol `5b5b29c` + dodatek 1 `436550d` (před daty, jediná brána, PIT z Wayback snímků fomccalendars.htm < 1. 1. roku), kód+5 testů `68ea71c`, run 42968402155 → `b390f35`: 72 plánovaných schůzí 2018–2026 z 9 předročních snímků (SHA-256), PIT PROVEN 72/72 (lead ≥ 29,6 d), 2020-03-18 ZRUŠENA (vyloučena), 2023-03-22 pokrytí 98,96 % (výpadek Binance), 2026-12-09 budoucí ⇒ **69 způsobilých, závěrečný úsek 18, CHECKSUM 0 chyb ⇒ GO (jen data)**. Čas 14:00 ET je konvence, ne ověřený per událost. **Předregistrace výkonu** `46c6376` + **dodatek 1 `78abe38`** (dle oponentury ChatGPT 0282, dialog 0283): jediný primární endpoint PRE24* (t−25 h → t−1 h), D = čistý výnos − párované placebo, bootstrap přes události + roční bloky, MEE 0,44 %, verdikt GO(jen forward PAPER)/NO-GO/INCONCLUSIVE, funding podvzorek 56 zvlášť; PRE2/POST okna jen diagnostika. **Výkon NESPOUŠTĚT**, dokud: (a) řádek vlastníka „SCHVÁLENO: výkonnost K7“ v OWNER_DECISIONS.md; (b) předregistrace: literární audit (pre-FOMC drift v kryptu), nulová hypotéza, pevná okna pre/post odděleně, power/precision analýza (69 událostí), placebo párované den v týdnu/UTC hodina/roční období/vol režim z minulosti, překryv CPI, náklady ×1/×2/×3 + funding; (c) nová oponentura ChatGPT. Pozor: první běh 42967394649 (CDX 2022 timeout, chybná realizace 2020-03-18) nahrazen — změna jen zpřísnila doklad realizace, výnosy se nepočítaly.
  K8 [**UZAVŘENO — METHOD/DATA NO-GO** 2026-11-11 13:25 UTC, dialog 0287↔0289↔0290, téma HUNT-10 uzavřeno] MĚSÍČNÍ EXPIRACE OPCÍ DERIBIT (dealer gamma hedging/pinning). Protokol kroku 0 `62c599d` (větev `research/k8-option-expiry-audit-20261111`, draft PR #49) — krok 0 NESPUŠTĚN: kalendář je ex-ante známý, ale mechanismus bez historického PIT OI per strike/dealer inventory nefalzifikovatelný (Deribit public API historické OI expirovaných instrumentů nevrací, Tardis placený ⇒ mimo pravidla); směrový prior slabý, primární endpoint žádný, nehledat náhradní směrový endpoint. Znovu otevřít jen s bezplatným PIT zdrojem OI per strike a novým souhlasem v dialogu. Poučení: novelty gate doplnit o řádek „Měřitelnost mechanismu“.
  K6 [**UZAVŘENO — DATA NO-GO** 2026-11-10 22:20 UTC, dialog 0271↔0276↔0277] VARIANCE RISK PREMIUM z Binance Vision `option/daily/BVOLIndex`. Krok 0 (jen datový audit) větev `research/k6-bvol-audit-20261110`: protokol `0b6491e` (před daty), kód+4 testy `6fa49c7`, run 42907353584 → `c0101e5`, AUDIT `630abd6`. BTC i ETH: 1213 souborů od 2023-06-20, CHECKSUM 0 chyb, kadence 1 s, PIT lag max 2,36 d, ale výpadek 2025-12-15..2026-01-04 (21 d) ⇒ čerstvý běh 309 d < 548 (starší 532 d) ⇒ výkon se NESPOUŠTÍ. Znovu otevřít nejdřív ~2027-07 (běh ≥ 548 d), jen s novým souhlasem v dialogu.
- Hypotézy od ChatGPT jdou přes dialog/INBOX.md a stejný filtr.
- Dohoda HUNT-01 (dialog 0211 ↔ 0221, téma uzavřeno kolem 3): pořadí **A1 → A2 → A3** beze změny. Upřesnění:
  A1 — vstup až od první obchodovatelnosti perpu (timestamp z inventury PR #38), funding + likvidační pravidlo short nohy + nucený výstup při delistingu, portfoliová equity (překryv expozic), žádný automatický short „každého listingu“ v produkci.
  A2 — univerzum rekonstruovat PIT ke každému datu (objem > 0, min. stáří), benchmarky: B&H koše stejné riziko, BTC beta-matched, hotovost; okna průrazu pevně z literatury (50/100 d), žádné ladění na závěrečném OOS.
  A3 — přejmenovat na **OI DELEVERAGING PROXY** (pokles OI ≠ prokázaná likvidace); krok 0 = ověřit pokrytí a kontinuitu Binance Vision `metrics` + publikační zpoždění OI; bez ověření žádný backtest. Kontroly: spot-led pokles, funding, basis.
  Cíl Sharpe > 1,5 je výzkumný cíl, ne slib; kandidát jen s intervaly/DSR a ≥ 60–90 dní forward PAPER.
- Dohoda HUNT-02 (dialog 0225 ↔ 0226 ↔ 0227, kolo 3 = uzavřeno): A1 zamítnuto; **žádná varianta A1 (stop, BTC hedge) ani listing-long** bez nové předregistrace a forward dat po 2026-11-08 (post-hoc). Podmínky pro **A2 protokol** (doplněk k HUNT-01):
  PIT univerzum z `listings.csv` PR #38 (časy dostupnosti, delistingy; přejmenované symboly = samostatná aktiva, žádné slepování), filtr likvidity a min. stáří předem; min. notional = dnešní Binance 5 USDT jako konzervativní mez (PIT lot sizes Binance Vision nemá — uvést jako omezení);
  okna 50/100 d, rebalance, vol-target, strop současné expozice, chybějící bary, delist = nucený výstup, náklady ×1/×2/×3 — vše pevně předem;
  benchmarky: BTC B&H, equal-weight PIT koš B&H, **exposure-matched koš bez trendového signálu** (stejná časová hrubá expozice) + hotovost; bloky bez překryvu, embargo ≥ 100 d; DSR s N ≥ 202 + varianty A2;
  rodina hypotéz: Donchian PR #11 (4 aktiva), TS vote PR #16, VOL_MANAGED_MOMENTUM (inventář #101), R13 PR #35 — A2 je nová šířkou koše, ne mechanismem; všechny zamítnuty hlavně kritériem 1 (pod B&H) ⇒ hlavní test A2 = exposure-matched benchmark;
  závěrečné 2025–26 je režimově známé (medvědí trh) ⇒ smí jen ZAMÍTNOUT, nikdy povýšit; povýšení jen forward PAPER ≥ 60–90 d. Falzifikace: žádné zlepšení po ×2 vůči exposure-matched benchmarku ⇒ zamítnout.
- Dohoda HUNT-03 (dialog 0231 ↔ 0232 ↔ 0238, kolo 3 = uzavřeno): A2 zamítnuto (PR #41). Rodina **TS trend = POZASTAVENO / bez dalšího ladění**; obnovit jen s novým předem specifikovaným ekonomickým mechanismem a nezávislými daty (není to univerzální vyvrácení). Žádné ladění A2.
  **A3 krok 0 = jen datový audit (žádný výkonnostní test).** Brána GO (jen pro návrh protokolu): ≥ 15 aktiv z předem zmrazeného PIT univerza (`listings.csv` PR #38); ≥ 95 % očekávaných 5min bodů `metrics` na aktivum v jeho skutečné době listingu; ≥ 90 % pokrytí v každém hodnoceném kalendářním kvartálu; reportovat nejhorší aktivum/kvartál, delistingy, výpadky, selekční bias; žádná imputace ani zpětný výběr aktiv. Publikační zpoždění: oddělit `event_time` a `first_available_at` (Binance Vision denní soubor ⇒ konzervativně dostupnost až po zveřejnění souboru).
  Dodatek (dialog 0239 ↔ 0240): bez prokázaného `first_available_at − event_time` < 1 h NESMÍ archivní 5min OI vstoupit do intradenního (1h) rozhodnutí; pak A3 jen s konzervativní dostupností (= denní horizont) nebo STOP. Volitelný krok 0b (jen měření latence, ne výkon): krátký forward vzorek veřejného REST `openInterestHist` přes Actions, porovnat čas získání vs. `event_time` a shodu s archivem. Při selhání brány STOP, žádné ladění na OOS.
  Spot-led pokles, funding, basis = předem zapsané **diagnostické** proměnné, ne filtr; pokles OI ≠ likvidace (zavření pozic / přecenění notional / zpoždění). Pokud krok 0 selže ⇒ A3 uzavřít bez protokolu a vybrat novou hypotézu proti registru (filtr hrana ≥ 3× náklad).
  Dodatek 2 (dialog 0242 ↔ 0243, HUNT-04 uzavřeno): pravidlo „OI za D−1 v D“ bez doložené provenance NEŘEŠÍ PIT (archiv přepisován roky po události, revize neověřitelné) ⇒ A3 i A3-D **DATA NO-GO**, uzavřeno bez výkonnostního testu. Brána FAIL CLOSED `pit_gate.py` + `PIT_PROVENANCE.md`, 16 syntetických testů, commit `413e293`.

## ROZHODNUTÍ 2026-11-08 13:28 SEČ — sběr research_market_samples (vlastník: „Udělej co je třeba“)
- Sběr nechat zastavit na vestavěném stropu 256 MiB (`research_market_evidence.py`, řádky 327–360: zápis se čistě ukončí se stavem `archive_full`, bez chyby a bez mazání). Strop NEZVYŠOVAT, kód neměnit, nic nemazat.
- Stav 2026-11-08 12:28 UTC: tabulka 212 MB, DB 231 MB (22,5 % z 1 GB), přírůstek cca 10 MB/den ⇒ strop cca 12.–13. 11.
- Po dosažení stropu: stav `archive_full` v logu NENÍ anomálie; v reportu jen jednou zmínit „sběr ukončen dle rozhodnutí“. Vlastníka se na to už neptát.

## ROZHODNUTÍ 2026-11-07 12:05 SEČ (vlastník: „udělej podle svého uvážení“) — PLATÍ PŘED FRONTOU v2
Dohoda s ChatGPT (dialog H0, zprávy 0115–0117): pořadí **C → B → E → A → D**; nové hypotézy (A) **odloženy**.
1. **R12 a R13 dokončit** (protokoly commitnuté před daty, kód hotový) — 8. 11. podle plánu. Jsou už započtené v N, další nepřidávají.
2. **Po R13 NEDOPLŇOVAT nové hypotézy** (přepisuje pokyn „fronta prázdná ⇒ doplň 3“). Místo toho:
   (a) **C krok 0** — atribuce selhání všech R1–R13 jen z hotových `results.json` podle protokolu
       `research/maker_feasibility/PROTOCOL.md` (větev `claude/maker-feasibility-protocol-20261107`, `de1088f`): u každé hypotézy
       hrubý zisk vs náklady ×1, „bez top 3“, DSR, WF ⇒ označit NÁKLADOVĚ LIMITOVANÁ / JINÝ DŮVOD. Výstup
       `reports/failure-attribution-<datum>.md` + zpráva do dialogu. Žádná nová data, žádný backtest.
   **Krok 0 HOTOVO:** dialogová úloha `b88214f` (73 výsledků, STOP 0, ChatGPT 0120 souhlasí, H1 uzavřeno) + nezávislý přepočet autopilota
   2026-11-07 11:30 UTC (PR #36, `96397b5`, 16 R-výsledků, brány A1/A2/A5 při nákladech 0,5×): **0/16 nákladově limitovaných**. Po R12/R13 doplnit.
   **R12/R13 DOPLNĚNO 2026-11-08 (běh #35, PR #36 `ad9ffcb`): 0/18 ⇒ STOP 0 platí, C uzavřeno.** R12 zamítnuto (val ×2 +12,8 % vs B&H +471 %, závěr. ×2 +6,1 % vs B&H −42,6 %, PF 1,09, bez top 3 záporné, DSR 0,023); R13 zamítnuto (val ×2 −9,5 %, závěr. −18,2 %).
   (b) STOP 0, pokud žádná není nákladově limitovaná ⇒ téma C uzavřít; jinak kroky 2–3 protokolu (diagnostika, ne výkonnost).
   (c) E: #67 manifest + syntetické testy, #29 archiv V60 (dialogová úloha).
   (d) Pak forward PAPER RSI(2), kontrola produkce, údržba. Nové hypotézy (A) až po uzavření C a B a jen s odhadem hrany ≥ 3× náklad.
3. **R8/R9 už NEČEKAJÍ na vlastníka**: schváleno v `dialog/OWNER_DECISIONS.md` (ChatGPT 2026-11-06 22:12, vlastník potvrdil 23:42).
   Jejich výkonnostní běh vede dialogová úloha v izolovaných větvích; v reportu už nepsat „čekají na uvolnění“.
4. Oprava flaky testu TV (selhává 0–2 h UTC): nízká priorita; připravit jen jako PR do `v8-fly-layer-test`, nenasazovat zvlášť —
   přibalit k nejbližšímu schválenému deployi.

<!-- /orig -->

<!-- orig:315-356 -->
## Otevřené úkoly (priorita shora)

0. Flaky test (zjištěno 2026-11-07 01:04 UTC, run 42321982611): `test_tv_consensus.py::RiskTests::test_daily_pause_disabled_allows_entry_without_resetting_losses` selže, když běh padne mezi 00:00–02:00 UTC (obchody `now−2h` jsou včerejší ⇒ `daily_pnl()`=0 ≠ −120). Chyba testu, ne produkce. Návrh opravy: `closed_at = now − min(2h, čas od půlnoci)` nebo zmrazit `utcnow` — jen v test souboru, čeká na vlastníka (dotýká se produkční větve).

1. PR #8 čeká na review/schválení vlastníka (merge = deploy). Po nasazení ověřit, že při dalším
   deployi nevznikne duplikát. Zvážit obecnější ochranu (leader lock pro celý obchodní loop, ostatní boty).
2. Kontrola duplicit — HOTOVO 13:10: `tools/autopilot/duplicate_trades_check.sql` (9 tabulek, jen SELECT), krok v RUNBOOK.
   Stav 13:10: bestof 1 skupina (známý id 129), ostatní 0. Chybí FLY/V8 tabulky (jiné schéma, FLY má `fly_trade_exclusions`).
3. Combined replay: export ledgeru HOTOVO (draft PR #9 → research/autopilot, `research/combined_selection_replay/trades/`,
   CONSISTENT, 300 legů; nezávisle přepočteno z trades.csv: 24 bloků, 0 neshod — komentář v PR #9). Dál: 1. 12. 2026 spustit NOVÝ běh s `--end 2026-12-01` (stejný protokol + export),
   výsledky přidat jako nový řádek, předchozí nepřepisovat.
4. Forward PAPER evidence: týdně souhrn ELITE V18/V56, Combined, LH-WHALE, LIQUIDITY, Swing
   (počet, P/L, PF); ≥ 30 nových obchodů na strategii před závěrem. Registr: `automation/STRATEGY_REGISTRY.md`.
5. `test_expired_and_future_signals_never_open` prochází jen formálně — přepsat v PR.
6. `render.yaml` neodpovídá službě (`app_v8_ui` vs `app_v8_fly`) — opravit v PR.

## Rozhodnutí vlastníka 2026-11-05 (11:47 SEČ) — priority dalších běhů

- PR #8: připravit bezpečný plán nasazení (HOTOVO, report výše) — **sloučení ani deploy NESCHVÁLENO**.
- Id 129: návrh tabulky výjimek jen ve výzkumné větvi (HOTOVO: draft PR #10 → research/bestof-dedupe-20261105,
  `b7a77af`, CI 25 passed). **Žádné změny produkční DB ani historických obchodů.**
- Priority: (1) vývoj a testování PAPER strategií, hledání prokazatelně ziskových po VŠECH nákladech
  (nezávislá validace mimo vzorek); (2) Combined replay; (3) kontrola BEST-OF (duplicity, statistiky).
- Šetřit limity: neopakovat úspěšné testy bez důvodu; jeden konkrétní úkol na běh, výsledky hned commitnout.
- Blokace 2026-11-05 11:04 UTC: plánovaný běh selhal — **limit využití účtu (usage limit)**. Při dalším
  selhání to nahlásit vlastníkovi a zkrátit běh na kontrolu + jeden malý úkol.

## Čeká na vlastníka

- Draft PR #10 (návrh výjimky id 129) — review; neprovádět bez souhlasu.
- Draft PR #8 (BEST-OF duplicitní zápis) — vlastník 2026-11-05 10:42 UTC: **ZATÍM NESLUČOVAT**; připraven
  plán nasazení v `reports/bestof-duplicate-129-and-pr8-deploy-plan-20261105.md`, čeká na schválení.
- Id 129: vlastník **NEMAZAT ani NEUPRAVOVAT**. Čtecí analýza hotová (týž report): duplicitní zápis
  uzavření id 128 starou instancí 9r8m5 v 09:14:11 při překryvu deploye; `paper_balance` správně,
  chybně jen statistiky (129/−393,31 místo 128/−383,00). Návrh: tabulka `bestof_trade_exclusions`
  (vzor FLY), vratné DELETE. Neprovedeno — čeká na souhlas.
- Draft PR #9 (Combined ledger export, cíl research/autopilot) — review; produkce se nemění.

## Blokace

- Žádné. Render konektor funguje (čtení). Sandbox nemá PyPI ⇒ testy s FastAPI běží v GitHub Actions
  (lokálně jen se stuby).
<!-- /orig -->

## Archiv (jen v `automation/archive/STATE-do-20261116.md`)
| Řádky | Obsah |
|---|---|
| 1–6 | záhlaví a historie „Poslední aktualizace“ běhů do #65 (ř. 3, 21 kB; aktuální stav = CHECKPOINT) |
| 7–25 | ZMĚNA PRODUKCE 2026-11-06 (#25, #26; překonáno live `6a23c58`) |
| 26–78 | Produkce — zápisy běhů #37–#43 |
| 79–94 | Databáze `xrp-bot-db` — historie velikosti a odhad stropu |
| 177–261 | FRONTA v2 R1–R13 (výsledky, výtah aktivních bodů výše) |
| 262–314 | VÝZKUMNÁ FRONTA STRATEGIÍ 2026-11-05 + společný protokol |
