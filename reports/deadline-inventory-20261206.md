# Inventura kandidátů k termínu 2027-01-01 (autopilot běh #180, 2026-12-06 07:30 UTC)

Úkol z DALŠÍ KROK běhu #179: kritická cesta G1 je uzavřena (INCONCLUSIVE, one-shot spotřebován), proto sepsat,
který kandidát může do **2027-01-01 23:59 UTC** (≈ 26 dní) projít předem zmrazeným chronologickým OOS testem
s **hrubou hranou ≥ 3× all-in náklad** (RESEARCH_FRAMEWORK §6, rozhodnutí vlastníka 2026-12-04 „4 týdny“).
Dokument je inventura, ne test: **N +0**, žádná nová hypotéza, žádný výkonnostní běh.

## Shrnutí

- **Žádný kandidát nemá dnes doloženou cestu k průchodu do termínu.**
- Jediný kandidát, u kterého o průchodnosti rozhoduje jeden levný, ověřitelný fakt, je **PM-UPDOWN-PAIR `instant_pair`**:
  při sazbě poplatku 0,07 (model bota) je hrubá hrana jen **1,92× poplatek** (horní mez, bez latence) ⇒ kritérium nesplnitelné
  ani po opravě protokolu. Pokud by skutečná sazba trhů ETH/SOL/XRP byla ≤ ≈ 0,044 (resp. BTC ≤ ≈ 0,053), poměr by překročil 3×.
  Veřejná dokumentace Polymarketu je k sazbě rozporná (viz §3) ⇒ **krok 0 = ověřit sazbu per trh z veřejného API**.
- Ostatní kandidáti termín nestihnou z doložených strukturálních důvodů (počet obchodů, povinné forward období, power gate).

## 1. Tabulka kandidátů

| # | Kandidát | Stav | Proč (ne)stihne do 2027-01-01 | Verdikt inventury |
|---|---|---|---|---|
| 1 | G1 XRP Top Risk Radar V1 | one-shot proveden 12-05 (Actions 47581612443, `34208a7`), m5 přepočet CI MATCH (PR #93 `d6e8d5a`) | INCONCLUSIVE; schválen byl jediný test, je spotřebován. Radar navíc není obchodní strategie s nákladovou hranou. | **uzavřeno** — opakovat jen s novou hypotézou a novým schválením |
| 2 | XRP Early Growth Radar V1 | jen protokol + labely/PIT testy (`research/early_growth_radar_v1/`, CI 43795826294 success) | PROTOCOL.md vyžaduje před povýšením nezávislý zamčený holdout **a ≥ 90 dní** neměnného forward PAPER ⇒ nejdřív 2027-03. Cíl = dotyk +30 %, ne realizovatelný výnos. Technická funkčnost ≠ predikční spolehlivost (ta netestována). | **nestihne** (z definice protokolu) |
| 3 | PM-UPDOWN-PAIR `instant_pair` | 7denní eval 12-03 = INVALID_RUN (PR #86 `ff83342`); horní mez +2,67 % z nákladu | viz §2–3: při sazbě 0,07 hrubá hrana 1,92× poplatek < 3×. Při nižší skutečné sazbě by kritérium bylo splnitelné a nové 7denní měření (≥ 300 trhů za ~1 den) stihnutelné. | **podmíněně** — rozhoduje krok 0 (sazba) |
| 4 | RSI(2) pullback (s SMA200), forward `/rsi2` | post-hoc (B6 nesplněno); forward od 11-07: 0 obchodů (filtr trendu v medvědím trhu) | Závěrečný úsek PR #13 už spotřebován; nový OOS = jen forward. Frekvence řádově jednotky obchodů/rok/aktivum ⇒ ≥ 30 obchodů do termínu nemožné. (Hrubá hrana ve validaci ≈ 4,1× jednotka nákladu: ×1/×3 = +21,2/+7,5 %.) | **nestihne** (počet obchodů) |
| 5 | RSI(2) bez SMA200 | PR #94 | zamítnuto (závěrečný ×2 −5,2 %, forward −30,9 %) | **zamítnuto** |
| 6 | Combined replay `--end 2026-12-01` | run 46800601730, attempt 8 (12-06 07:04Z) = ARCHIVE_NOT_PUBLISHED (404 ×4) | Protokol `run_20261201/PROTOCOL.md` předem: čistý blok jen 10–11/2026, < 30 legů ⇒ výsledek bude **NEPRŮKAZNÉ** v každém případě. | **nemůže projít** (jen evidence) |
| 7 | LH-WHALE forward | 4 obchody (≈ +1,4 % na 10k) | n = 4 ≪ 30; tempo ~1 obchod / 2 týdny ⇒ ≥ 30 do termínu nemožné | **nestihne** |
| 8 | F3 BNB Launchpool, G3d korejská prémie XRP, K14 escrow | návrhy bez dat (0482, 0484, 0425) | Brány návrhů ≥ 60 / ≥ 40 / 107 událostí ⇒ **N_eff < 300** ⇒ power gate §6 = NE; K14 navíc MDE ≫ 3× náklad | **NO-GO** (power gate) |
| 9 | Fronta P3 A1–A3, K1–K14 | negativní závěr (dialog 0437) | vyčerpáno; nová hypotéza jen s novou doloženou informací | **vyčerpáno** |

## 2. PM-UPDOWN-PAIR — rozklad hrubé hrany (popis, NE verdikt)

Read-only dotaz (Render Postgres `xrp-bot-db`, 2026-12-06 ~07:25Z) nad `pm_paper_events`, strategie `instant_pair`,
settlementy v okně protokolu [2026-11-26 12:06Z, 2026-12-03 12:06Z). Poplatek každého fillu rekonstruován z uloženého
`cost/shares = p + 0,07·p·(1−p)` (kvadratická rovnice pro p), hrubá hrana = PnL + poplatek.
Kontrola: n = **2 030**, náklad **24 446,46**, PnL **653,54** = přesně hodnoty `A.json` běhu #164.
Rekonstruovaný poplatek 713,59 ≈ krok stresu v `RESULTS.md` (721,5; tam z ceny po poplatku) ⇒ konzistentní.

| aktivum | horizont | n | náklad | PnL | poplatek (0,07) | hrubá / poplatek |
|---|---|---|---|---|---|---|
| btc | 5m | 146 | 1 548,64 | 51,36 | 42,65 | 2,20 |
| btc | 15m | 40 | 470,77 | 19,23 | 12,42 | 2,55 |
| eth | 5m | 520 | 6 523,12 | 166,88 | 190,07 | 1,88 |
| eth | 15m | 181 | 2 263,11 | 56,89 | 67,06 | 1,85 |
| sol | 5m | 466 | 5 739,36 | 140,64 | 167,37 | 1,84 |
| sol | 15m | 135 | 1 543,12 | 36,88 | 46,40 | 1,79 |
| xrp | 5m | 397 | 4 642,24 | 137,76 | 135,69 | 2,02 |
| xrp | 15m | 145 | 1 716,11 | 43,89 | 51,93 | 1,85 |
| **celkem** | | **2 030** | **24 446,46** | **653,54** | **713,59** | **1,92** |

Žádný segment nedosahuje 3× (výběr segmentu by byl navíc post-hoc). Jde o **horní mez**: fill za zobrazenou cenou bez
latence a bez L2 hloubky (DODATEK 1 §3; L2 replay = DATA BLOCKED).

Prahová sazba pro 3× (hrubá hrana se změnou sazby nemění): `r* = 0,07 × (hrubá / poplatek) / 3` ⇒ celkem ≈ 0,045,
ETH ≈ 0,044, SOL ≈ 0,043, XRP ≈ 0,046, BTC ≈ 0,053.

## 3. Sazba poplatku — rozporné zdroje (proto krok 0)

- `docs.polymarket.com/trading/fees` (uložená kopie 2026-10-27/28): vzorec `fee = C × feeRate × p × (1 − p)`, kategorie
  Crypto **feeRate 0,07** — odpovídá modelu bota.
- `docs.polymarket.com/programs/fee-and-rebate-changes-november-2026.md` (datum kopie neuvedeno): Crypto BTC 5m/15m up/down
  **0,05**, ostatní crypto trhy **0,01**. Vyhledávání zmiňuje „Upcoming changes — November 20, 2026“.
- Pokud platí druhý zdroj pro okno 11-26..12-03, celá horní mez by byla přepočtená výrazně nad 3×; pokud platí první, kritérium
  je nesplnitelné. **Ani jedno nelze tvrdit bez ověření per trh** (dokumentace uvádí, že parametry jsou na stránce Market
  Details / v API trhu).

## 4. Doporučený jediný další krok (P1 k termínu)

**PM-FEE-VERIFY krok 0 (datový audit, ne výkon):** v GitHub Actions (veřejné endpointy, bez klíčů, bez objednávek) stáhnout
pro vzorek aktuálních i historických trhů `btc/eth/sol/xrp-updown-{5m,15m}-*` jejich fee parametry z veřejného API
Polymarketu, uložit surové odpovědi + SHA-256, a zjistit (a) platnou sazbu per aktivum/horizont, (b) od kdy platí.
Protokol zmrazit před stažením. Rozhodovací pravidlo předem:
- sazba ≥ práh `r*` z §2 pro všechna aktiva ⇒ PM-UPDOWN-PAIR k termínu **nemůže projít**, uzavřít jako NEPROŠLO (horní mez < 3×);
- sazba < `r*` ⇒ připravit DODATEK 2 (tolerance zaokrouhlení, vyřazení trhů na hraně deploye, C > 0 = NEPRŮKAZNÉ, skutečná
  sazba v modelu bota jen po SCHVÁLENO vlastníka) a nové 7denní forward okno; i pak zůstává výhrada „horní mez bez latence“.

Žádná změna produkčního bota (sazba v kódu bota) bez výslovného schválení vlastníka.

## Zdroje

- Polymarket docs — Fees: https://docs.polymarket.com/trading/fees.md
- Polymarket docs — Fee and rebate changes November 2026: https://docs.polymarket.com/programs/fee-and-rebate-changes-november-2026.md
- The Block 2026-01-06, zavedení taker poplatků na 15min crypto trzích: https://www.theblock.co/news/business/2026-01-06-polymarket-adds-taker-fees-to-15-minute-crypto-markets-to-fund-liquidity-rebates-384461
- Projekt: `research/pm_updown_eval_20261203/run_20261203/{A.json,RESULTS.md}` (PR #86), `research/early_growth_radar_v1/PROTOCOL.md`,
  `automation/STRATEGY_REGISTRY.md` ř. 154, 194, 203, 204, 213–215, `automation/RESEARCH_FRAMEWORK.md` §6.
