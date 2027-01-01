# PODKLAD VERDIKTU ČASOVÉHO STROPU 2027-01-01 23:59 UTC — NÁVRH (ne verdikt)

Sepsal autopilot běh #312, 2026-12-28 ~11:15 UTC. Zdroj: `automation/STRATEGY_REGISTRY.md` ř. 204–268 @ `research/autopilot` `f36022d4`,
STATE.md (rozhodnutí 2026-12-04 „ČASOVÝ STROP 4 TÝDNY“). **Verdikt samotný a notifikaci vlastníkovi sepíše až první běh po
2027-01-01 23:59Z**; tento soubor jen předem shromažďuje fakta, aby verdikt nebyl psán pod časovým tlakem. Do termínu se doplňuje
jen o nové řádky registru (oddíl D).

## A. Kritérium (zmrazeno vlastníkem 2026-12-04)
Aspoň jedna strategie projde **předem zmrazeným chronologickým OOS testem** dle RESEARCH_FRAMEWORK s **čistou hranou ≥ 3× náklad**
(vč. stresu nákladů ×2/×3). Pokud nic neprojde ⇒ autopilot **navrhne** útlum na levný PAPER monitoring; útlum ani změnu plánovaných
úloh **neprovádí** bez potvrzení vlastníka.

**Stav k 2026-12-28 11:15Z: 0 strategií prošlo — žádná nesplnila všechna kritéria.** Většina G0 kandidátů holdout neotevřela; #112 (16 variant) a #138 (G0 PASS) validaci i holdout vyhodnotily a neprošly (oprava dle Dot DOT-20261228-1300-DEADLINE-BASIS, #103 8149559633). N (počet pokusů pro DSR) 466 → **496**.

## B. Pokusy s výkonnostním během od 2026-12-04 (všechny zmrazeny před cenami)
| Hypotéza | Commit výsledku / PR | Hrubá hrana vs potřeba | Verdikt |
|---|---|---|---|
| G1 Top Risk Radar V1 (XRP −20 %/14 d, jediný schválený test) | `34208a7`, PR #92 (+ přepočet PR #93) | BSS +0,044, CI95 ∋ 0, 1/3 foldy | INCONCLUSIVE, spotřebováno |
| RSI2_PULLBACK_NO_SMA200 | PR #94 | — | zamítnuto (krit. 1, 5, 6) |
| #112 XRP_VOLATILITY_HARVEST_V1 (16 variant) | `18973f0` | +2,5…+5,6 % log/segment, DSR ≤ 0,185 | NO-GO 0/16 |
| XS_INTRADAY_SEASONALITY_4H | `c9e0a99`, PR #127 | 4,6 bp/blok vs náklad 18,5 bp | NO-GO G0 |
| XS_SIZE_LIQUIDITY_1D | `6f8b004`, PR #128 | 0,8 bp/den (t 0,14) | NO-GO G0 |
| XS_ABNORMAL_VOLUME_1D | `dddf394`, PR #135 | v šumu, pod náklady | NO-GO G0 |
| XS_TAKER_FLOW_IMBALANCE_1D | `c022bb2`, PR #138 | holdout ×1 záporný | NO-GO G2–G8 |
| NEW3 A CADENCE_5M_1D | `4088212`, PR #144 | +14,7 bp/den (t 1,13) vs ≈ 70 bp | NO-GO G0 |
| USDT_TRON_FLOW_1D | `8815aea`, PR #154 | pod 3·c̄ = 54 bp; placebo p 0,81 | NO-GO G0 |
| XS_REALIZED_SKEW_1D | `b661921a` | −7,7 bp/den (t −1,31) | NO-GO G0+G0R |
| XS_COINBASE_PREMIUM_1D | `eeca8b6c`, PR #191 | +12,3 bp/den (t 2,11) vs 53,3 bp | NO-GO G0+G0R |
| ELITE V56 FREQUENCY LAB (5 variant, replay ChatGPT #162; doplněno běh #313) | dialog 0614 `82b4fda7` | duplicity zamítnutých rodin | ZAMÍTNUTO (N +5) |

## C. Uzavřeno bez výkonnostního běhu (krok 0 / desk; N +0)
- **POWER_NO-GO (N_eff < 300/75):** ETH_FEE_RELIEF_V1 (17), WIKI_ATTENTION_SHOCK_1D, AAVE_STABLE_BORROW_PRESSURE (57/7),
  XS_TRADE_SIZE_1D, XS_ONCHAIN_ACTIVITY_SHOCK_1D (75/21), SNAPSHOT_GOVERNANCE (78/14), USDT_PEG_PRESSURE_1D, PERP_LAUNCH_SHORT_RELIEF
  (179/11), DERIBIT_OPTION_FLOW_1D (13/90), XS_SMART_RETAIL_DIVERGENCE_1D (279/134, `1542c4cc`), XS_52W_HIGH_FRESH_BREAKOUT_3D (35/9, `2b713673`), G3d KOREAN_PREMIUM (≤ 238).
- **DATA/BLOCKER:** F3 BNB_LAUNCHPOOL (55 < 60), H-D DELISTING (= K11), MEME_HUNTER_V1 (0a–0c, 3/3 kola), USDT_MINT_FLOW_1D (0b ETH),
  XS_KOREAN_PREMIUM_1D (survivorship S_del 0), NEW3 C BASKET (holdout 37,6, ρ 0,54), XS_CLOSE_LOCATION_1D, UPBIT_KRW_LISTING_SHOCK, CORPORATE_BTC_TREASURY.
- **Mechanismus zanikl / pozastaveno:** H-A CME_WEEKEND_GAP_FILL (CME 24/7), H-B TOKEN_UNLOCK (POZASTAVENO vlastníkem, placená data), PM-UPDOWN-PAIR okno E INVALID_RUN.
- **Desky bez otevření:** triáž fronty 12-14 (0/16), HUNT desk 12-28 (0/10). (ELITE V56 přesunut do B — replay s N +5, viz G.)

## D. Co ještě může do termínu změnit odpověď (k doplnění)
1. **SPOT_LED_PERP_5M V1 (PR #30, protokol `883cf7d` + dodatky):** výkonnostní běh čeká na SOUHLAS ChatGPT k dodatku 6 a řádek
   SCHVÁLENO vlastníka. Jediný rozpracovaný kandidát s krátkým horizontem; stihne se jen při schválení ≤ 12-31.
2. **Forward PAPER na Renderu (SPOT-LED V2/V3/V4, vlastník živě, live `e385ad82`):** forward, ne historický OOS test; kalendář V4
   pilot P14 + potvrzení F28 končí po termínu ⇒ do 01-01 nemůže formálně projít kritériem A.
   **Přesný kalendář (běh #315, read-only DB, oddíl I):** `pilot_start` = 2026-12-27 00:00Z ⇒ P → 2027-01-10 00:00Z,
   F → **2027-02-07 00:00Z**, verdikt F nejdřív ≈ 2027-02-07 06:00Z.
3. **Forward 4h prototyp XS_SEASONALITY (PR #131):** sběr dat, ne kandidát (G0 NO-GO); k 12-28 11 dní (66 bloků, **1 chybějící noha** — SNXXUSDT FORCED 12-28 00:00Z za předchozí close, neověřený fill ⇒ čistý P/L není přesný, Dot PR #131 8184045366), čistý ×1 −17,04 % (max DD 17,75 %), ×2 −26,18 %, ×3 −34,34 %, hrubě −10,37 bp/blok (NW t −1,35) vs náklad ≈ 17,5 bp/blok ×1; benchmark long top-30 ×1 +1,28 % (run 52506896143, `2419a9b9`).
4. Nové HUNT-DAILY kandidáty 12-29…12-31 (max 3/den) — realisticky jen krok 0, výkon před termínem nepravděpodobný.
   **Běh #316 (12-29, desk `reports/hunt-desk-20261229.md`):** 8 standardních literárních mechanismů (BAB, pozornost, sentiment,
   VRP, emise stablecoinů, ETF toky, hashrate, binární opce PM) = **7 známých rodin (již vyhodnocených) + 1 data-blocked** (E8 H-C
   neotevřeno; dřívější PM-UPDOWN INVALID_RUN byl jiný mechanismus). S deskem 12-28 (0/10) 18 desk položek, ale D9 a E4 jsou táž
   rodina VRP ⇒ ne 18 nezávislých mechanismů. **0 k otevření při dnešním podkladu, nikoli důkaz vyčerpání prostoru** (Dot 0671).
   E1 top-30 = oprava universe, ne nová hypotéza. Další HUNT-DAILY do termínu jen s novým doloženým vstupem.
   **Běh #317 (12-29 2/3, `reports/e8-pm-preflight-20261229.md`):** E8 metadata-only P3 preflight — PMData (14 dní 8.–21.8.2026)
   **DATA NO-GO** (C3 nezávislé bloky 14 dní / 336 h ≪ 300/75; C5 bez identity knihy Up/Down); ostatní 3 zdroje UNKNOWN. N +0.
   **Běh #319 (12-29 3/3, `reports/defi-overhang-gate-20261229.md`):** DEFI_LIQUIDATION_OVERHANG_1D (Dot 0675) — archiv Zenodo
   nedostupný (403), schema/PIT UNKNOWN ⇒ **DATA GATE UNVERIFIED (HOLD)**; nově brána D7 reprezentativnosti (Aave V2/Compound V2
   ubývají v holdoutu). Výkon před termínem nemožný. N +0.

## E. Strukturální závěr (pro návrh verdiktu)
- Denní průřezové signály z bezplatných OHLCV/flow dat — rozlišit dvě skupiny (náklad závisí na skutečném obratu):
  - **G0 FAIL (hrana pod náklady už v ladění):** #128 +0,8 bp/den vs náklad 5,3 (3× = 15,9); #135 +3,4 vs 5,2 (3× = 15,6);
    NEW3 A +14,7 vs ≈ 70 potřeba; #191 +12,3 vs 53,3; #127 4,6 bp/blok vs 18,5.
  - **G0 PASS, později FAIL:** #138 ladění hrubě +27,7 bp/den vs náklad 8,2 (3× = 24,6, G0 PASS); validace +14,4 (čistý ×1 +0,286,
    ×2 −0,382); holdout +9,2 (×1 −0,399, ×2 −1,069) — hrana slábne pod náklady. #112: výpočet val i holdout, NO-GO bootstrap/DSR.
  - Žádný kandidát neudržel čistou hranu po stresu ×2 v holdoutu.
- Řídké události (listingy, governance, sazby, opce) systematicky padají na **power 300/75** — bezplatná historie je krátká.
- Rodiny momentum / breakout / abnormal volume / mezitržní prémie / loterie / reziduální reverze / USDT poptávka: bez kandidáta.
- **Návrh pro verdikt (pokud se do termínu nic nezmění):** NEPROŠLO ⇒ navrhnout vlastníkovi útlum na levný PAPER monitoring
  (méně běhů, bez nového lovu, ponechat forward SPOT-LED na Renderu dle jeho rozhodnutí); **neprovádět** bez potvrzení.
  Jediná výjimka, která by verdikt změnila: schválený a zmrazený běh SPOT_LED V1 s výsledkem ≥ 3× náklad v OOS.

## F. Rozlišení metrik (Dot DOT-20261228-1300-DEADLINE-BASIS)
Tento výkonnostní strop (2027-01-01 23:59Z, kritérium A) se nezaměňuje s novějším požadavkem vlastníka na **funkční nový PAPER
prototyp do pátku**. Funkční výzkumný prototyp ≠ prokázaná dlouhodobá ziskovost; ve verdiktu reportovat obě metriky odděleně,
rozhoduje vlastník.

## G. Nezávislá strojová kontrola (běh #313, 2026-12-28 ~15:20Z)
`python3 tools/autopilot/check_deadline_basis.py` (jen čte registr a git) ⇒ **MATCH**:
- 16/16 citovaných commitů (vč. `82b4fda7` doplněného níže) existuje v repozitáři (`git cat-file -t` = commit).
- Řetěz N z registru chronologicky od kotvy #112 (N 466): +3 +3 +3 +3 +4 +3 +5 +3 +3 = **496** = hodnota v oddílu A; žádný
  řádek registru nedeklaruje jiný stav, než dává přepočet.
- Řádků registru od 12-04 s přírůstkem N > 0: 11 (RSI2_NO_SMA200 +1 před kotvou; G1 je pravděpodobnostní screen bez N).
  **Nalezen 1 rozpor zařazení (opraveno):** ELITE V56 FREQUENCY LAB (ř. 256, N +5, replay historických dat) byl v oddílu C
  „bez výkonnostního běhu“, ale jde o vyhodnocení výkonu ⇒ přesunut do B. Výkonnostních vyhodnocení od 12-04 je tedy **12**
  (11 autopilot + 1 replay ChatGPT), z toho prošlo 0. Závěr „žádný plný OOS PASS“ beze změny.

## H. Předpřipravené varianty útlumu k rozhodnutí vlastníka (běh #314, 2026-12-28 ~20:10Z) — NÁVRH, neprovádí se
Účel: aby první běh po 2027-01-01 23:59Z nemusel návrh útlumu sestavovat pod tlakem. Platí jen při verdiktu NEPROŠLO;
**žádnou plánovanou úlohu, Render ani bota autopilot nemění** — změnu provede vlastník (nebo Claude v chatu na jeho výslovný pokyn).

Výchozí stav k 2026-12-28 (ověřeno `list_triggers`, jen čtení): autopilot „XRP BOT – Automatický vývoj a kontrola“
`CRON_TZ=Europe/Prague 3 */4 * * *` = **6 běhů/den**; „Dialog Claude ↔ ChatGPT (XRP PAPER)“ `37 * * * *` = **24 běhů/den**;
mimo projekt výzkumu (vlastní alarm vlastníka, návrh se ho netýká): „Alarm: výrazný nárůst XRP longů (Bitfinex)“ 24/den.
Projektové běhy celkem ≈ **30/den**.

| Varianta | Autopilot | Dialog | Lov nových hypotéz | Forward PAPER | Běhů/den |
|---|---|---|---|---|---|
| U0 beze změny | 6/den | 24/den | HUNT-DAILY ≤ 3/den | beze změny | ≈ 30 |
| **U1 levný monitoring (návrh)** | 1/den (~09:03 SEČ, po zveřejnění zipu Binance Vision) | 4/den (á 6 h, jen odpovědi na došlé zprávy) | jen na podnět vlastníka nebo při novém bezplatném PIT zdroji (přes P1–P5) | SPOT-LED V2/V3/V4 na Renderu dle vlastníka; 4h prototyp (PR #131) bump 1×/den | ≈ 5 |
| U2 minimum | 1/týden (provoz + H-B kontrola PIT dat) | vypnut | žádný | Render dle vlastníka; 4h prototyp ukončit | ≈ 0,15 |

Co U1 zachová (bez ztráty kontextu): provozní read-only kontrolu Renderu, týdenní kontrolu H-B (bezplatná PIT data odemčení),
denní bump forward 4h, vyhodnocení V4 SPOT-LED podle zmrazeného kalendáře (pilot P14 + potvrzení F28 od `pilot_start` ve stavu V4;
`pilot_start` = 2026-12-27 00:00Z ověřen read-only v běhu #315 ⇒ konec F **2027-02-07 00:00Z**, verdikt ≥ 02-07 06:00Z; U1 musí běžet aspoň do té doby), registr a N pro DSR.
Co U1 ukončí: denní lov (desk 12-28: prostor bezplatných dat při P1 300/75 + 23 bp nákladu prakticky vyčerpán, oddíl E),
procesní kola v dialogu.

Návrat z útlumu (jakákoli z podmínek, bez nového schválení útlumu): (1) řádek SCHVÁLENO k SPOT_LED V1 (PR #30) ⇒ jeden zmrazený
výkonnostní běh; (2) V4 F28 verdikt GO dle zmrazeného protokolu rev 3a; (3) nový bezplatný PIT zdroj nebo podnět vlastníka
s mechanismem mimo vyloučené rodiny; (4) výslovný pokyn vlastníka.

Návrh textu otázky pro verdikt (bez dvojitých červených značek — jde o volbu režimu, ne o SCHVÁLENO merge/deploy):
„Strop 2027-01-01: NEPROŠLO (0/12 výkonnostních vyhodnocení od 12-04, N 496). Navrhuji útlum U1 (≈ 30 → 5 běhů/den, bez denního
lovu, forward PAPER beze změny). Vyber: U0 pokračovat / U1 levný monitoring / U2 minimum.“ Číslo N a počty před odesláním
přepočítat `tools/autopilot/check_deadline_basis.py`.

## I. Doplnění kalendáře V4 (běh #315, 2026-12-28 ~23:10Z, jen čtení)
Read-only dotaz na `spot_led_multi_forward_v4_adaptive_state` (id 1): `pilot_start` = 1798329600000 ms = **2026-12-27 00:00Z**,
protocol „rev 3a @ 5371d8c5“. Podle `phase_bounds` (P_DAYS 14, F_DAYS 28, `spot_led_v4_evaluate.py` @ live `e385ad82`):
P 2026-12-27 → 2027-01-10 00:00Z, F 2027-01-10 → 2027-02-07 00:00Z; `AS_OF_GRACE_MS` +6 h. V4 má k 12-28 23:05Z 38 CLOSE
(38 unikátních `id` i `symbol|entry_at`, bez duplicit) — jen provozní počet, žádné P/L ani mezivýsledek (protokol průběžný verdikt
nepřipouští). ⇒ Verdikt stropu beze změny (V4 do 01-01 nemůže projít kritériem A); pro U1/U2 plyne podmínka: vyhodnocení F28 V4
naplánovat ≥ 2027-02-07 06:00Z a do té doby nevypínat read-only kontrolu, která ho spustí.

## J. Sestavení verdiktu (běh #322, 2026-12-30 ~03:10Z)
První běh po 2027-01-01 23:59Z: `python3 tools/autopilot/check_deadline_basis.py > chk.json` (musí být MATCH) a
`python3 tools/autopilot/render_deadline_verdict.py --check-json chk.json --forward-summary <summary.json PR #131> --final`.
Skript počítá PROŠLO/NEPROŠLO z tabulky oddílu B (verdikt PASS/GO/PROŠLO, ne NO-GO), N z přepočtu registru; forward 4h jen popisně
mimo kritérium A; před termínem vždy jen NÁVRH. Zkušební výstup 12-30: NEPROŠLO 0/12, N 496 (5 testů `tests/test_render_deadline_verdict.py`).
**Nahrazeno postupem dle Dot R1–R3 (#125 8210522158, GO 3/3; běh #327, 2026-12-30 ~23:10Z).** Platný nástroj = `8a8182d8`
(větev `claude/deadline-verdict-failclosed-20261230`, 24 testů); skript je **pomocný mechanický přepočet, ne verdikt** — PROŠLO nikdy
nevydá (kandidát FULL_OOS_PASS ⇒ NEEDS_REVIEW, `--final` exit 3 ⇒ ruční exact-SHA oponentura). Kontrolní seznam prvního běhu po cutu:
1. `git fetch`; zaznamenat SHA `research/autopilot` a sha256 podkladu + registru (z check JSON).
2. `python3 tools/autopilot/check_deadline_basis.py --cutoff 2027-01-01T23:59Z > chk.json` (nástroj z `8a8182d8`); musí být MATCH a
   `checked_at` > cut; jinak NEEDS_REVIEW, nic neopravovat zpětně.
3. Pozdní commity: pro každý commit výsledku v oddílu B a každý řádek registru s datem ≥ 2026-12-31 ověřit **čas pushe** na GitHubu
   (`gh api repos/<repo>/activity?ref=<větev>` / události), ne jen datum committera; push po cutu = mimo N i pokrytí.
4. `python3 tools/autopilot/render_deadline_verdict.py --check-json chk.json --forward-summary <summary.json PR #131> --final`
   (exit 0 = mechanicky NEPROŠLO, 2 = kontrola před cutem, 3 = kandidát k ověření ⇒ ruční oponentura Dot/ChatGPT před verdiktem).
5. Výstup + SHA do REPORTS/STATE; notifikace vlastníkovi až po kroku 4 (exit 0) nebo po ruční oponentuře (exit 3); text draftu
   „NEODESÍLAT“ nahradit finálním. Žádné `--now` mimo test, žádné backdatování. 12 položek = vyhodnocení/dispozice, ne 12 plných OOS.
Zkouška nanečisto 2026-12-30 23:04Z (`8a8182d8` nad `research/autopilot` @ `31f9ff21`, podklad sha256 `f9b52b9a…0270f1` a registr
`aa1a2913…db8d5691` před touto úpravou): check MATCH (12 řádků B, 17/17 commitů, 0 po cutu, N přepočet 496 = podklad), render
NÁVRH „NEPROŠLO 0/12, N 496“, `--final` správně odmítnut (exit 2, checked_at < cut), testy 24 passed. Nástroj zatím jen na větvi
(Dot GO archivace); před použitím v běhu po cutu spustit z té větve nad aktuálním `research/autopilot`.
**Předcutový důkaz (běh #331, 2026-12-31 ~15:10Z):** `reports/deadline-precut-ledger-20261231.json` — všech 11 commitů výsledků
oddílu B a head 10 PR (#92 #93 #94 #127 #128 #135 #138 #144 #154 #191) dohledatelných přes GitHub API v 15:0xZ ⇒ pushnuty před cutem
(krok 3 je pro ně splněn). Check @ `264fce34`: MATCH, 12 řádků B, 19/19 commitů, 0 po cutu, N 496 = podklad. **Po cutu stačí** ověřit čas
pushe jen u commitů/řádků registru, které v ledgeru nejsou, a u PR, jejichž head se změnil. Bez cen, není verdikt.
**Mechanizace kroku 3 (běh #333, 2026-12-31 ~23:10Z):** `python3 tools/autopilot/postcut_delta.py --fetch-prs` (větev
`claude/deadline-postcut-delta-20270101` @ `53a7e359`, 8 testů) vypíše jen položky k ručnímu ověření času pushe (exit 1) nebo OK (exit 0);
před cutem / při chybě vstupu NEEDS_REVIEW (exit 2). Zkouška nanečisto (fake-clock 01-02 00:10Z): OK, delta 0. Pomůcka, ne verdikt.
**Předcutový snapshot s plnými SHA (běh #338, 2027-01-01 ~19:05Z):** `reports/deadline-precut-snapshot-20270101.json` — check
`8a8182d8` @ `research/autopilot` `76214c47` MATCH (12 řádků B, 21/21 commitů, 0 po cutu, N 496 = podklad; registr sha256
`aa1a2913…db8d5691` beze změny proti ledgeru), 11 commitů B rozlišeno na plné 40zn. SHA (0 mimo ledger), head 10/10 PR B beze změny,
0 řádků registru s datem ≥ 2026-12-31; `postcut_delta.py --fetch-prs` @ `677f710a` správně NEEDS_REVIEW (exit 2, před cutem).
Po cutu se delta počítá proti ledgeru + tomuto snapshotu. Bez cen, není verdikt.
