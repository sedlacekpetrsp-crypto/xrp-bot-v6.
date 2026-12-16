**FROZEN** 2026-12-15T08:30Z (autopilot běh #234) — před výpočtem; data forward k tomuto okamžiku jen do 2026-12-11
(0 obchodů, 0 signálů ve `STATUS.md`), forward data 2026-12-12…12-15 ani backtestové režimové počty (způsobilé dny) dosud
NEspočteny. Změna po zmrazení = jen nový DODATEK s datem, ne přepis.

# Forward RSI(2) — průběžná kontrola po 40 dnech (2026-12-16)

Zdroj zadání: rozhodnutí vlastníka 2026-11-06 („Sleduj RSI 2“ + doplněk 12:39, archiv STATE ř. 209–210):
„průběžné vyhodnocení po 40 dnech (2026-12-16) = **jen kontrola, že forward odpovídá backtestu** (počet obchodů,
průměrný obchod, skluz) a stop-loss pravidlo: pokud forward ×2 < −10 % nebo 5 ztrát po sobě ⇒ hlásit vlastníkovi.“
Tato kontrola **NEhodnotí ziskovost** a nemůže vést k závěru „zisková“. Post-hoc výjimka, B6 nesplněno.

## Data
- Forward: `run.py` beze změny pravidel (close > SMA200 a RSI(2, Wilder) < 10 ⇒ nákup open t+1; close > SMA5 ⇒ prodej
  open t+1; BTC, ETH, XRP, LTC; Binance Vision spot 1d; SHA-256 archivů v `interim_review_data_source.json`).
- Uzávěrka kontroly (FINAL): signální dny **2026-11-07 … 2026-12-15** včetně (39 dní). Spustí se jen, když forward má
  `updated_for ≥ 2026-12-15`; dřívější výpočet se značí **PRELIM** a nic nerozhoduje. Po zapsání FINAL se nepřepočítává.
- Backtestová reference (zmrazené kopie, nic se z nich nevybírá):
  - `reference/backtest_pr13_trades.csv` = `research/rsi2_pullback/trades.csv` @ `e95192d` (blob `b41cddf`, SHA-256
    `2cc578b9…2a468332`), řádky `variant=RSI2`, BTCUSDT + ETHUSDT;
  - `reference/backtest_pr24_trades.csv` = `research/rsi2_cross_asset/trades.csv` @ `e95192d` (blob `2bfd0eb`, SHA-256
    `59ddd403…ed12e23`), XRPUSDT + LTCUSDT;
  - vždy `cost_multiplier = 1` a ×2 zvlášť, všechna tři období (tuning, validation, final_test) 2020-09-01 … 2026-10-31.
  - Známé počty ×1: BTC 57, ETH 52, XRP 49, LTC 45 (celkem 203 obchodů za 2 252 dní).
- Režimové počty backtestu (způsobilé a signální dny) se spočtou ze stejných svíček Binance Vision 2019-06 … 2026-10.

## Definice
- **Způsobilý den** aktiva: uzavřený den d, kdy existuje SMA200 i RSI(2) a close_d > SMA200_d (filtr trendu splněn).
- **Signální den**: způsobilý den a RSI(2)_d < 10 (vstupní podmínka; v backtestu i forwardu se vstup provede jen bez
  otevřené pozice — proto se srovnávají signály, ne obchody, a obchody jen doplňkově).
- p_a = (signální dny backtestu aktiva a) / (způsobilé dny backtestu aktiva a) v 2020-09-01 … 2026-10-31.
- μ = Σ_a p_a · E_a, kde E_a = způsobilé dny forwardu aktiva a v uzávěrce; S = pozorované signální dny forwardu.

## Kontroly (předem dané prahy)
| # | kontrola | výsledek |
|---|---|---|
| K1 | **Četnost signálů podmíněná režimem**: S vs. Poisson(μ), oboustranné přesné p = min(1, 2·min(P(X≤S), P(X≥S))) | SOULAD, je-li p ≥ 0,05; NESOULAD, je-li p < 0,05; při Σ E_a = 0 musí být S = 0 ⇒ „SOULAD (triviálně: 0 způsobilých dní, filtr SMA200 vypnul vstupy)“, jinak CHYBA MECHANIKY |
| K2 | **Mechanika**: každý forward obchod má entry_day = den po signálním dni téhož aktiva a počet vstupů ≤ S | OK / CHYBA MECHANIKY |
| K3 | **Průměrný obchod** (×1, výnos v % nominálu = net_pnl / (entry_px·qty)): z = (m_f − m_b) / (sd_b / √n_f) | při n_f < 5 „nelze (n < 5)“; jinak NESOULAD, je-li z < −2 |
| K4 | **Skluz**: forward i backtest používají tentýž pevný model (0,095 % + 0,02 % na stranu, ×1/×2), bez exekuce | „shodný model, neměřitelné v PAPER bez exekuce“ |
| K5 | **Stop-loss pravidlo**: forward ×2 výnos < −10 % NEBO ≥ 5 ztrát ×2 po sobě | spuštěno ⇒ hlásit vlastníkovi |
| I1 | (jen informace) Nepodmíněná očekávaná četnost obchodů = 203 / 2 252 dní × 39 dní a P(0 obchodů) | nerozhoduje |

## Rozhodnutí
- K1–K3 bez NESOULADU/CHYBY a K5 nespuštěno ⇒ forward pokračuje beze změny do hlavního vyhodnocení
  (≥ 30 obchodů a nejdřív 2027-01-05; ani pak ne „zisková“).
- NESOULAD v K1 nebo K3 ⇒ zápis do registru a zpráva vlastníkovi (nic se neladí, forward běží dál, dokud vlastník nerozhodne).
- CHYBA MECHANIKY v K1/K2 ⇒ oprava runneru ve výzkumné větvi + oponentura, forward výsledky do opravy označit jako neplatné.
- K5 spuštěno ⇒ zpráva vlastníkovi (dle zadání 2026-11-06); nic se nevypíná automaticky.
- Žádné nové varianty, žádné ladění parametrů, N pro DSR se nemění (+0; kontrola nepřidává test strategie).

## Omezení (předem uvedená)
- 39 dní je na test hrany příliš krátké; K1 testuje jen shodu frekvence signálů v daném režimu, ne výnosnost.
- p_a z backtestu je odhad; přesná shoda není očekávána. Vstup blokovaný otevřenou pozicí je zanedbán (proto signály).
- Oponentura ChatGPT/Dot asynchronně (bod 0); nezastavuje kontrolu, jen případné změny runneru.
