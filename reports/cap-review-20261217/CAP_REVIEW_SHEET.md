**FROZEN** 2026-12-17 (autopilot běh #245) — vyhodnocovací list časového stropu 2027-01-01 23:59 UTC

# Vyhodnocovací list stropu 2027-01-01 (rozhodnutí vlastníka 2026-12-04 ~22:20 UTC)

Účel: předem (před termínem) zmrazit, **jak** první autopilot běh po termínu rozhodne, zda projekt
prošel, aby verdikt nešel ohýbat zpětně. Nic se tu nespouští, nic se nemění v produkci.

## 1. Kritérium (doslova z rozhodnutí 12-04, beze změny)
Strop je **SPLNĚN (CAP_PASS)** právě tehdy, když aspoň jedna strategie v období 2026-12-04 … 2027-01-01 23:59 UTC
prošla **předem zmrazeným chronologickým OOS testem** podle `automation/RESEARCH_FRAMEWORK.md` s **čistou hranou
≥ 3× celkový náklad, včetně stresu nákladů** (×2, ×3). Jinak **CAP_FAIL**.

Upřesnění (ne zmírnění):
- Počítá se jen řádek třídy `TEST` (výkonnostní test strategie). Třídy `GATE` (krok 0 / datová / power brána),
  `CHECK` (přepočet, kontrola shody) a `INFRA` nikdy samy nesplní strop.
- `TEST` se počítá jen s verdiktem `PASS_3X` a s odkazem na commit protokolu (před daty) i commit výsledku.
- INCONCLUSIVE, INVALID_RUN, NO-GO, FAIL i backtest bez OOS = neprošlo. Forward PAPER bez zmrazeného
  OOS verdiktu = neprošlo. Ziskovost se z backtestu ani z několika PAPER obchodů neusuzuje.
- Řádky lze do termínu jen **přidávat** (nové verdikty); existující řádky se nemění kromě opravy překlepu
  s poznámkou. Kontrola: `python3 tools/autopilot/check_cap_review.py reports/cap-review-20261217/CAP_REVIEW_SHEET.md`
  (ověří, že každý commit existuje, verdikty jsou z povolené množiny, a vypíše CAP_PASS/CAP_FAIL).

## 2. Evidence verdiktů od 2026-12-04 (stav k 2026-12-17 03:10 UTC)

<!-- CAP-TABLE-START -->
| ID | Datum | Položka | Třída | Verdikt | Commity |
|---|---|---|---|---|---|
| C01 | 2026-12-04 | G1 G0 datový manifest LOCKED | INFRA | DONE | a47313c |
| C02 | 2026-12-05 | G1 ONE-SHOT Top Risk Radar V1 (pokles XRP ≥ 20 %/14 d), BSS +0,044, CI95 obsahuje 0 | TEST | INCONCLUSIVE | f87ee9b 34208a7 |
| C03 | 2026-12-06 | G1 m5 nezávislý přepočet CI = MATCH | CHECK | DONE | d6e8d5a |
| C04 | 2026-12-06 | RSI2_PULLBACK_NO_SMA200 (×2 −5,2 %) | TEST | FAIL | d88dd1c |
| C05 | 2026-12-06 | PM-FEE-VERIFY krok 0 (sazba poplatku) | GATE | INCONCLUSIVE | 9c82a3c 6115e09 |
| C06 | 2026-12-09 | COMBINED_BEST_SIGNALS_V1 replay do 2026-12-01 (2 legy, −209,89 ×1) | TEST | INCONCLUSIVE | f1994d8 |
| C07 | 2026-12-09 | H-AUCTION-01 krok 0 datová brána | GATE | INCONCLUSIVE | 75dc290 |
| C08 | 2026-12-10 | Hunter V2 (LIQUIDITY V2) audit forward: PF 0,60, bez edge; STOP čeká SCHVÁLENO | CHECK | FAIL | a841b77 |
| C09 | 2026-12-14 | H-A CME_WEEKEND_GAP_FILL — mechanismus zanikl (CME 24/7) | GATE | NO-GO | 1b32488 |
| C10 | 2026-12-14 | #112 XRP_VOLATILITY_HARVEST_V1, 0/16 variant (G4, G7 DSR ≤ 0,185) | TEST | NO-GO | eae41a3 18973f0 |
| C11 | 2026-12-14 | H-B TOKEN_UNLOCK_PRE_DRIFT krok 0 — zdroj placený (HTTP 402) | GATE | INCONCLUSIVE | 4fb90de caddbec |
| C12 | 2026-12-14 | H-D DELISTING drift krok 0 — duplikát K11 | GATE | NO-GO | 80175d4 |
| C13 | 2026-12-14 | F3 krok 0 count/PIT brána (≤ 55 < 60) | GATE | NO-GO | cc70afb |
| C14 | 2026-12-14 | G3d KOREAN_PREMIUM krok 0 power (238 < 300) | GATE | NO-GO | 8b105fe |
| C15 | 2026-12-14 | Triáž fronty 16 položek ⇒ fronta vyčerpána | INFRA | DONE | 693c1be |
| C16 | 2026-12-15 | PM-UPDOWN-PAIR DODATEK 2 okno E — integrita verze | TEST | INVALID_RUN | 95ac572 5cf8f55 |
| C17 | 2026-12-16 | RSI(2) forward průběžná kontrola FINAL (shoda, n = 0; ne test ziskovosti) | CHECK | DONE | e057628 |
| C18 | 2026-12-16 | XS_INTRADAY_SEASONALITY_4H — G0 hrubě/náklad 0,25 | TEST | NO-GO | b12bf8e c9e0a99 |
| C19 | 2026-12-16 | XS_SIZE_LIQUIDITY_1D — G0 hrubě/náklad 0,15 | TEST | NO-GO | 89ca955 6f8b004 |
| C20 | 2026-12-17 | FRIDAY-BOT předání 18.12. — NESPLNĚNO, 0 kandidátů | INFRA | DONE | 1734777 |
| C21 | 2026-12-17 | ETH_FEE_RELIEF_V1 krok 0 power (N_eff 17 ≪ 300) | GATE | NO-GO | 1a85723 7546346 |
| C22 | 2026-12-18 | XS_ABNORMAL_VOLUME_1D — G0 hrubě 3,4 bp/den | TEST | NO-GO | 58e9e06 dddf394 |
| C23 | 2026-12-18 | WIKI_ATTENTION_SHOCK_1D krok 0 power (N_eff 119, holdout 31) | GATE | NO-GO | 5321cf8 6e50d7d |
| C24 | 2026-12-18 | AAVE_STABLE_BORROW_PRESSURE krok 0 power (N_eff 57, holdout 7) | GATE | NO-GO | af28410 6a4889c |
| C25 | 2026-12-18 | XS_TAKER_FLOW_IMBALANCE_1D — G0 PASS, validace/holdout ×2 záporné | TEST | NO-GO | 6a3070f c022bb2 |
| C26 | 2026-12-19 | MEME_HUNTER_V1 krok 0 datový audit — BLOCKER_HISTORY (OHLCV 24 h 0,38) | GATE | NO-GO | 725b69c a828050 |
| C27 | 2026-12-19 | MEME_HUNTER_V1 krok 0b — BLOCKER_HISTORY_0B (rezervy 0,673) | GATE | NO-GO | e008797 669f692 |
| C28 | 2026-12-19 | MEME_HUNTER_V1 krok 0c — BLOCKER_HISTORY_0C (AMM 0/58), MEME uzavřen | GATE | NO-GO | b0ef685 3bf2026 |
| C29 | 2026-12-19 | H-B týdenní kontrola bezplatných PIT zdrojů — NO_FREE_SOURCE (H-B dál pozastaveno) | GATE | INCONCLUSIVE | 4fca63f 1b66401 |
| C30 | 2026-12-20 | Forward 4h nezávislý přepočet summary.json (C1–C8 ALL_PASS) jako krok workflow — není OOS test | CHECK | DONE | 778cb0b |
| C31 | 2026-12-21 | NEW3 A CADENCE_5M_1D krok 0 power/překryv (N_eff 1173/144, max abs ρ 0,012) — GO_FREEZE_PROTOCOL | GATE | DONE | d95d116 557bc5f |
| C32 | 2026-12-21 | NEW3 A CADENCE_5M_1D backtest — G0 hrubě +14,7 bp/den, t 1,13; čistý ×1 −8,6 bp/den | TEST | NO-GO | 6955aeb 4088212 |
| C33 | 2026-12-22 | NEW3 C BASKET krok 0 (N_eff holdout 37,6 < 75; ρ beta toku +0,54) | GATE | NO-GO | 1fe5c9b e28b932 |
| C34 | 2026-12-22 | XS_TRADE_SIZE_1D krok 0 power (N_eff 217/58 < 300/75) | GATE | NO-GO | 4e84451 910706c |
| C35 | 2026-12-22 | XS_CLOSE_LOCATION_1D krok 0 překryv (ρ̄ ret1d +0,60 ≥ 0,5) | GATE | NO-GO | ebbebac 62bd6a0 |
| C36 | 2026-12-22 | USDT_MINT_FLOW_1D krok 0 power/překryv (N_eff 519/109) — GO_STEP0B | GATE | DONE | 7e378c4 5d1648c |
| C37 | 2026-12-22 | USDT_MINT_FLOW krok 0b — DATA_BLOCKED (ETH getLogs z Actions), pozastaveno na datech | GATE | INCONCLUSIVE | f9a39db c053015 |
| C38 | 2026-12-22 | HUNT desk 12-23 novelty gate P1–P5 — 0/10 projde | INFRA | DONE | 79ce9a8 |
| C39 | 2026-12-23 | USDT_TRON_FLOW_1D krok 0 mapa/power/překryv — MAPPING_SUSPECT (corr 0,87, úroveň −28,4 %) | GATE | INCONCLUSIVE | 63996c8 7431866 |
| C40 | 2026-12-23 | USDT_TRON_FLOW_1D krok 0c dobová mapa emitenta (epizody 339/102) — GO_PERF_PROTOCOL | GATE | DONE | e52ba86 517238b |
| C41 | 2026-12-23 | USDT_TRON_FLOW_1D backtest — G0 E −13,3 bp/den (t −0,89) vs práh +54 bp | TEST | NO-GO | 2cc4398 8815aea |
| C42 | 2026-12-23 | UPBIT_KRW_LISTING_SHOCK krok 0 — BLOCKER_ACCESS (Upbit HTTP 403 z Actions) | GATE | NO-GO | efaebf8 02c1582 |
| C43 | 2026-12-24 | CORPORATE_BTC_TREASURY_DISCLOSURE krok 0 — BLOCKER_ACCESS (SEC EDGAR 403 z Actions) | GATE | NO-GO | 54fbc25 7204cfb |
| C44 | 2026-12-24 | XS_ONCHAIN_ACTIVITY_SHOCK_1D krok 0 power (N_eff 74,9/21,3; pokrytí CM 41/238) | GATE | NO-GO | 25c6b0c 22daedb |
| C45 | 2026-12-24 | HUNT desk 12-24 P1–P5 nad probe seznamem — 0/6 projde | INFRA | DONE | 2c418bd |
<!-- CAP-TABLE-END -->

Průběžný stav k 2026-12-17: **0 řádků `TEST` s `PASS_3X` ⇒ průběžně CAP_FAIL.** Zbývá 15 dní; jediná otevřená
cesta jsou hypotézy z #125 (termín 12-20) a FRIDAY-BOT, každá musí stihnout zmrazení protokolu i OOS běh před termínem.

Doplněk 2026-12-20 00:10 UTC (autopilot běh #262, jen přidány řádky C20–C29, existující beze změny): **0 řádků `TEST`
s `PASS_3X` ⇒ průběžně CAP_FAIL** (9 TEST: 0 PASS). Forward PAPER prototyp XS_INTRADAY_SEASONALITY_4H (PR #131) není OOS
test — do listu se nepočítá. Zbývá 12 dní; otevřená cesta jen nová hypotéza týmu (#125, termín 12-20) se zmrazeným
protokolem i OOS během před 2027-01-01 23:59 UTC.

Doplněk 2026-12-23 00:20 UTC (autopilot běh #279, jen přidány řádky C30–C38, existující beze změny): **0 řádků `TEST`
s `PASS_3X` ⇒ průběžně CAP_FAIL** (10 TEST: 0 PASS; jediný nový TEST C32 NO-GO na G0). Od 12-19 prošly 2 brány kroku 0
(C31 → test C32 NO-GO; C36 → 0b DATA_BLOCKED C37). Zbývá 9 dní: aby strop prošel, musí nová hypotéza do 2027-01-01 23:59 UTC
stihnout krok 0, zmrazení protokolu i OOS běh s hranou ≥ 3× náklad; žádný takový kandidát není rozpracován (desk 12-23 0/10).

Doplněk 2026-12-24 08:30 UTC (autopilot běh #287, jen přidány řádky C39–C45, existující beze změny): **0 řádků `TEST`
s `PASS_3X` ⇒ průběžně CAP_FAIL** (11 TEST: 0 PASS; nový TEST C41 NO-GO na G0). Od 12-23 tři kroky 0 skončily blokací
přístupu/síly (C42–C44) a desk 12-24 nad ověřenými bezplatnými zdroji 0/6 (C45). Zbývá 8 dní; žádný kandidát rozpracován.

## 3. Postup prvního běhu po termínu (2027-01-02, beze změny proti rozhodnutí 12-04)
1. Doplnit chybějící řádky, spustit checker, verdikt CAP_PASS/CAP_FAIL zapsat do STATE/REPORTS s commity.
2. Poslat vlastníkovi notifikaci s verdiktem.
3. **CAP_PASS:** požádat vlastníka o 2 čísla pro LIVE (max. kapitál, ztráta pro vypnutí) — teprve teď, ne dřív.
4. **CAP_FAIL:** navrhnout útlum níže a **nic neprovádět** bez výslovného potvrzení vlastníka.

## 4. Návrh útlumu při CAP_FAIL (jen návrh; bez zásahu do Renderu a bez změny plánovaných úloh)
- Autopilot: z ~6 běhů/den na 1 běh/den, náplň = provozní read-only kontrola (≤ 15 min) + týdenní souhrn PAPER.
  Změnu plánu provede jen vlastník nebo autopilot po jeho výslovném „ano“.
- Žádný nový lov hran; nová hypotéza jen s novou doloženou informací a souhlasem vlastníka.
- PAPER boti na Renderu běží beze změny (každá změna = SCHVÁLENO); Hunter V2 STOP zůstává ve frontě schválení (PR #108/#119).
- Otevřené draft PR zůstanou jako archiv; nic se nemaže (zákaz mazání výzkumných dat).
- Riziko útlumu: přehlédnutí nové informace; zmírnění = týdenní kontrola IDEAS/dialogu v rámci 1 běhu/den.
