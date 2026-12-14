# Triáž výzkumné fronty — 2026-12-14 (autopilot běh #231)

Výhradně PAPER. Bez tržních dat, bez výkonu, N +0. Navazuje na návrh negativního závěru fronty P3 z 2026-11-21
(dialog 0437, Q15 — ChatGPT dosud bez odpovědi; mlčení ≠ souhlas, dle rozhodnutí vlastníka 2026-12-13 bod 1 to
PAPER rozhodnutí neblokuje) a na hlavní stopu z rozhodnutí vlastníka 2026-12-13 („POHYB VPŘED“), jejíž položky
(1)–(6) jsou uzavřeny.

## 1. Řádek power (předem daný, ne laděný)

Zdroj: `automation/RESEARCH_FRAMEWORK.md` řádek „Chronologické OOS + power/ekonomická proveditelnost“ (od 0435) a
`reports/power-feasibility-map-20261121.md` (ve větvi `claude/power-deff-review2-20261121`). Kandidát smí otevřít krok 0 jen když současně platí:

- **P1** N_eff ≥ 300 nezávislých epizod po shlukování (překryv horizontů, korelace symbolů);
- **P2** horizont 4 h–1 d (kratší selhávají ekonomicky na nákladu 0,23 % RT, delší nedají P1);
- **P3** bezplatný a point-in-time (PIT) ověřitelný zdroj (bez placených API, rozhodnutí vlastníka 2026-12-14 k H-B);
- **P4** informační zdroj mimo zamítnuté rodiny registru (trend/momentum/reverze/TA, funding/carry/OI/L-S ratio,
  sezónnost/kalendář, on-chain, makro, opce, listingy/delistingy, supply release, prémie mezi burzami);
- **P5** žádné blokující rozhodnutí vlastníka (hold, pozastavení).

## 2. Kandidáti (vše, co je ve frontě, IDEAS, deskových návrzích nebo registru jako neuzavřené)

| # | Kandidát | Zdroj | P1 | P2 | P3 | P4 | P5 | Výsledek |
|---|---|---|---|---|---|---|---|---|
| 1 | H-A CME_WEEKEND_GAP_FILL | hlavní stopa (1) | ✘ forward 0 | – | ✔ | ✔ | ✔ | NO-GO, mechanismus zanikl (CME 24/7 od 2026-05-29), běh #226 |
| 2 | #112 XRP_VOLATILITY_HARVEST_V1 | hlavní stopa (2) | ✔ | ✔ | ✔ | ✔ | ✔ | **proběhlo**, NO-GO 0/16 (`18973f0`, N +16) |
| 3 | H-B TOKEN_UNLOCK_PRE_DRIFT | hlavní stopa (3) | ? | ✔ | ✘ HTTP 402 | ✔ | ✘ pozastaveno | POZASTAVENO vlastníkem do bezplatných PIT dat (PR #116); týdenní kontrola ≥ 12-21 |
| 4 | H-D DELISTING_POST_ANNOUNCEMENT_DRIFT | fronta (4) | ✘ 50/24 | ✔ | ✘ Wayback 0/146 | ✘ = K11 | ✔ | NO-GO duplikát K11 (PR #117) |
| 5 | F3 BNB_LAUNCHPOOL_STAKING_DEMAND | desk 12-01 | ✘ ≤ 55 | ✔ | ✘ Wayback | ✔ | ✔ | DATA NO-GO (PR #118) |
| 6 | G3d XRP_KOREAN_PREMIUM_EUPHORIA | desk 12-02 | ✘ ≤ 238 | ✘ 3–14 d | ✔ | ~ | ✔ | NO-GO power (PR #120) |
| 7 | R8 FUNDING_DISPERSION_8_PERPS | IDEAS H-20261106-2 | ~ týdenní rebalance ≈ 300–360 překrývajících se týdnů, N_eff nižší | ✘ 7 d | ✔ | ✘ funding | ✘ FUNDING_SEMANTICS hold | nespustitelné (hold vlastníka 2026-11-06 trvá) |
| 8 | R9 SPOT_LED_PERP_5M | IDEAS H-20261106-3 | ✔ | ✘ 15/30 min | ✔ | ~ (`flow_pressure`, `btc_lead_lag`) | ✘ hold | nespustitelné; i bez holdu < 4 h ⇒ ekonomicky NE dle mapy |
| 9 | K14 RIPPLE_ESCROW_NET_RELEASE | dialog 0425 | ✘ měsíčně ≤ ~108 od 2017-12 | ✘ | ✔ | ✘ supply release | ✔ | NO-GO power |
| 10 | J1 PM_FAVORITE_LONGSHOT_LATE_WINDOW | desk 12-07 | ? | ✘ < 1 min | ✘ PIT bid/ask chybí | ✔ | ✔ | podpřípad H-C (L2 DATA BLOCKED) |
| 11 | J2 LIQUIDATION_CASCADE_REVERSAL | desk 12-07 | – | ✔ | ✘ OI PIT | ✘ = A3 / `oi_crowding` | ✔ | duplicita A3 (DATA NO-GO) |
| 12 | H1d/H2d/H3d, G1d/G2d, F1/F2 | desky 12-01…12-03 | – | – | – | ✘ rodina | – | zamítnuto bez dat (dialog 0482/0484/0489) |
| 13 | `hourly_retest` (NEDOKONČENO, `9eec861`) | inventář #67 | ✔ | ✘ 1 h retest, expirace 4 h | ✔ | ✘ breakout-retest = parametrická varianta zamítnuté TA rodiny (`candle`, `retest_cost_review`) | ✔ | nepokračovat (změna jediného parametru 15m → 1h = ladění varianty) |
| 14 | `xrp_bank_credit_expansion` (NEDOKONČENO, `1824cff`) | inventář #106 | ✘ týdenní FRED režim, N_eff ≪ 300 | ✘ týdny | ✔ | ✘ makro (`xrp_yield_curve_steepening`, `xrp_reverse_repo…`, `real_yield_easing`, `financial_conditions_easing` NEPROŠLY) | ✔ | nepokračovat |
| 15 | `polymarket_xrp`, `polymarket_xrp_signal` (NEDOKONČENO) | inventář #76–77 | ✘ krátká historie trhů | ? | ✘ PIT bid/ask (H-C) | ~ | ✔ | nepokračovat bez PIT kotací |
| 16 | A1, A2, A3, K1–K13 | fronta P3 | | | | | | uzavřeno 11-21 (dialog 0437; registr) |

„–“ = nehodnoceno, protože kandidát padl na dřívějším kritériu; „?“ = neověřeno, nemění výsledek.

## 3. Verdikt

**Žádný kandidát neprojde řádkem power P1–P5 ⇒ fronta je vyčerpána (doložený negativní závěr, N +0).**
Jediná položka od 11-21, která prošla až k výkonu (#112), skončila NO-GO. Rotace mechanismů v zamítnutých rodinách
by byla hledání příznivého výsledku (RESEARCH_FRAMEWORK, multiple testing) — nová hypotéza se otevře jen při **nové
doložené informaci**: nový bezplatný PIT zdroj, nový trh/instrument, nebo podnět vlastníka s konkrétním mechanismem.

Tento závěr **netvrdí**, že hrana neexistuje; tvrdí, že s dostupnými bezplatnými PIT daty a v okně 4 h–1 d ji nelze
statisticky prokázat dříve, než ji náklady 0,23 % RT a multiple testing (N ≥ 466) pohltí.

## 4. Co dál (bez nových variant)

1. **P2 validace existujícího:** forward PAPER RSI(2) — kontrolní vyhodnocení 2026-12-16 (jen konzistence s
   backtestem a stop-loss pravidlo; hlavní až ≥ 30 obchodů / ≥ 2027-01-05).
2. **Integrita:** PM D2 okno E ≥ 2026-12-15 01:00Z = INVALID_RUN dle dialogu 0547 (read-only `e_deploys.json`).
3. **Týdenní kontrola dat:** H-B (bezplatné PIT odemčení) ≥ 2026-12-21; H-D/F3 jen při nezávislém PIT zdroji oznámení.
4. **Znovuotevření fronty:** nový podnět vlastníka nebo ChatGPT/Dot/Groka zapsat do `automation/IDEAS.md`; před
   krokem 0 projde stejnou tabulkou P1–P5.

Oponentura (asynchronní): ChatGPT Q15 (11-21) + tato tabulka — zvláště zda P4 nevyřazuje kandidáta příliš široce
a zda zná bezplatný PIT zdroj pro #3, #4, #5 nebo #10.
