# RSI(2) pullback BEZ filtru SMA200, BTC/ETH denně — předem registrovaný protokol (2026-12-06)

Výhradně PAPER výzkum. Zapsáno a commitnuto **před** jakýmkoli výpočtem této varianty mimo validaci.
Podnět: vlastník 2026-12-06 („A bylo by to lepší?“ → „Ano pokud si myslíš že nám to pomůže“) po zjištění, že forward
RSI(2) s filtrem SMA200 v medvědím trhu neobchoduje (BTC/ETH/XRP/LTC 56–65 % pod SMA200).

## Hypotéza a odlišnost
Krátkodobá přeprodanost (RSI(2) < 10) se do několika dnů vrací **bez ohledu na dlouhý trend**. Ekonomické zdůvodnění:
krátkodobá reverze po prudkých 1–3denních poklesech (vynucené prodeje, likvidace) — ale v medvědím trhu hrozí „chytání
padajícího nože“. Je to **varianta** PR #13 (jediná změna: vypnutý filtr close > SMA200), nikoli nová rodina.

## Známá omezení (zapsána předem)
- **Není to slepý test.** Validace 2023–24 ×1 této varianty je známa z PR #13 (informační řádek `no_sma200`: +3 440, Sharpe
  0,75, DD 22,6 %, 71 obch.); závěrečný úsek 2025-01..2026-10 této varianty dosud spočítán nebyl, ale jeho charakter
  (B&H −25 %, DD 60 %) a výsledek varianty s filtrem známe. Výsledek proto váží méně než původní test.
- Multiple testing: N +1 (rodina RSI(2): PR #13, PR #24, tato). DSR v `results.json` jen podmíněně (R10).
- Forward úsek od 2026-11-07 je krátký (≈ 1 měsíc) ⇒ jen popisný, není kritériem.

## Data
- Binance Vision spot 1d, BTCUSDT a ETHUSDT, měsíční archivy 2020-01..2026-10 (stejné jako PR #13), SHA-256 do `data_source.json`.
- Forward (popisný): denní archivy 2026-11-01 .. poslední zveřejněný uzavřený den, BTC/ETH/XRP/LTC, SHA-256.

## Pravidla (beze změny proti PR #13 kromě filtru)
- Vstup: RSI(2, Wilder) < 10 na close t ⇒ nákup za open t+1 × (1 + skluz). **Bez podmínky close > SMA200.**
- Výstup: close > SMA5 ⇒ prodej za open t+1 × (1 − skluz). Bez stopu. Konec období = nucené uzavření za close.
- Koš 2 × 50 % (BTC, ETH), reinvestice. Poplatek 0,095 % + skluz 0,02 %/stranu; citlivost ×1, ×2, ×3.
- Kód: `simulate(..., trend=False)` z `research/rsi2_pullback/run.py` (PR #13) beze změny.

## Dělení (stejné jako PR #13)
Ladění 2020-09-01..2022-12-31 (jen kontrola) · Validace 2023-01-01..2024-12-31 · Závěrečný test 2025-01-01..2026-10-31 (spustí se jednou).

## Kritéria (předem; 1–5 stejná jako PR #13, 6 odpovídá na otázku „je lepší“)
Kandidát jen pokud platí **všechno**:
1. Validace ×1: Sharpe > Sharpe B&H **a** max DD < max DD B&H.
2. Validace: ≥ 30 obchodů.
3. Validace ×2: PF > 1,2 a čistý zisk > 0.
4. Validace ×1: čistý zisk > 0 i bez 3 nejlepších obchodů.
5. Závěrečný test ×2: čistý zisk > 0 **a** Sharpe > Sharpe B&H **a** max DD < max DD B&H.
6. Závěrečný test ×2: čistý zisk **a** Sharpe vyšší než varianta s filtrem SMA200 (PR #13) ve stejném běhu.

Jinak **ZAMÍTNUTO** a forward bot zůstává beze změny. Ani „kandidát“ neznamená ziskovou strategii; nasazení do
PAPER na Renderu jen s novým výslovným schválením vlastníka. Žádné další varianty (práh RSI, jiný filtr) se z výsledku
neodvozují.

## Nezávislý přepočet
Souhrn ×1/×2/×3 každého období se znovu spočte z `trades.csv` (součet `net_pnl` = konečná equity − start, počet obchodů);
neshoda > 1e-6 ⇒ běh neplatný.

## Výstupy
`trades.csv`, `results.json`, `RESULTS.md`, `data_source.json`; řádek v `automation/STRATEGY_REGISTRY.md` a `TEST_LOG.md`.
