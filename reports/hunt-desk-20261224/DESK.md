# HUNT desk 2026-12-24 (autopilot běh #287) — novelty/power gate P1–P5, 3. hypotéza dne

Účel: rozhodnout, zda existuje kandidát na **3. krok 0 dne** (strop 3/den, použito 2). Jen papírová triáž, žádná data,
žádné výnosy, N +0. Pravidlo P3 od běhu #285: krok 0 jen na hostiteli ověřeném P3 probe (`85a5ade`).

Řádek P1–P5 (beze změny): P1 N_eff ≥ 300 vývoj / ≥ 75 holdout a horizont 4 h–1 d; P2 konkrétní ekonomický mechanismus;
P3 bezplatný PIT zdroj dostupný z Actions; P4 mimo zamítnuté rodiny (XS OHLCV/taker tok/on-chain aktivita CM, USDT tok,
volatilita/VRP/skew, sezónnost, listing/delisting, OI/L-S, premium/funding, ETF, hashrate/mempool, attention/FNG, makro FOMC K7,
lead-lag); P5 bez holdu vlastníka.

| # | Kandidát (zdroj z probe) | Mechanismus | Rozhodující brána | Výsledek |
|---|---|---|---|---|
| D1 | GITHUB_DEV_ACTIVITY_XS (api.github.com) — průřezový šok commitů core repa mince ⇒ 24 h | „fundamentální“ pozornost vývojářů | **P3 FAIL**: datum commitu nastavuje autor a rebase ho přepisuje, historický log pushů API nevede (events ≤ 90 d) ⇒ ne PIT; mapování mince→repo ruční a s přežitím (mrtvé projekty repo mažou). P1: týdenní/měsíční jev, ne 1 d | NO-GO |
| D2 | RATES_SHOCK_NEXT_DAY (FRED DGS10) — \|Δ10Y\| ≥ 2σ ⇒ BTC D+1 | přecenění rizikových aktiv po šoku sazeb | **P1 FAIL ex ante**: ≈ 5 % z ≈ 2 250 obchodních dní 2018–2026 ≈ 110 epizod < 300 (holdout ≈ 25 < 75); P2 slabé — krypto reaguje 24/7 ihned, D+1 z veřejné řady = semi-silná efektivita; blízko K7 | NO-GO |
| D3 | SPY_OVERNIGHT_GAP→BTC (stooq) | přelévání rizika z akcií | **P4 FAIL**: rodina lead-lag (produkční LEADLAG pauza, −50,44); směr mechanismu obrácený — BTC obchoduje přes noc, informace už je v ceně před otevřením NYSE | NO-GO |
| D4 | XRPL escrow release (s2.ripple.com) | nabídka XRP z escrow | **P1 FAIL**: měsíční událost ⇒ ≤ 110 epizod od 2017-12; triáž K14 (dialog 0425) | NO-GO |
| D5 | Deribit tok opcí/bloky (history.deribit.com) | informovaný tok opcí | **P4 FAIL**: rodina volatilita/VRP/skew | NO-GO |
| D6 | Bybit/OKX archivy obchodů | agresivní tok na jiné burze | **P4 FAIL**: rodina taker tok / premium (C25, K3) | NO-GO |

**Výsledek: 0/6 projde ⇒ 3. krok 0 dne se NEOTEVÍRÁ** (strop je maximum, ne povinnost; RESEARCH_FRAMEWORK: nepřidávat
varianty bez opodstatnění). Probe seznam (18 dostupných zdrojů) je pro rodiny mimo zamítnuté prakticky vyčerpán.
Nová hypotéza jen s novou doloženou informací (podnět týmu/vlastníka nebo nový bezplatný PIT zdroj).
