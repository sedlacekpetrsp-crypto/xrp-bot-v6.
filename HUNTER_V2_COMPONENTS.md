# Hunter V2 — inventář komponent a mapa existujících implementací (PAPER)

Pokyn vlastníka 2026-12-10: „Vyjmi z Huntera 2 strategie, které se nám hodí, a odstraň ho“ (#100 komentář 7600450229,
#108 komentář 7600488764). **Tento dokument nic nepřenáší do aktivních botů.** Žádná komponenta nemá doloženou edge.
Výsledky Hunter V2 jsou použitelné jen jako popis selhání, ne jako vzorek pro ladění.

Zdroj: `v8-fly-layer-test` @ `bca38a2` (live). SHA = git blob SHA souboru v tomto commitu. Původní kód zůstává v gitu
(`bca38a2` i tato větev) a historie DB (`liquidity_v2_state`, `liquidity_v2_trades`, `paper_epoch_resets`) se nemění.

| Soubor | blob SHA @ `bca38a2` |
|---|---|
| `liquidity_hunter.py` (signál) | `0b24bc1c6c7a5adf106c432bef3ff585130a0693` |
| `liquidity_local.py` (worker, sizing, exit) | `c755bfd14d6031ef6643252bcc9c4e19d43245d4` |
| `lh_sweep.py` (LH-WHALE, pro srovnání) | `9ef897740394f79010100f2f93cd45a4a8a1207c` |
| `risk_guard.py` | `2d3f314cb5bd7a263182351a0e680290e872678e` |
| `paper_stop_policy.py` | `2a08372f8e0292a729153894d7a55c98262be68c` |

## Komponenty

| # | Komponenta Hunter V2 | Kde (ř. / funkce) | Existující implementace jinde | Verdikt |
|---|---|---|---|---|
| 1 | Sweep předchozího extrému 5m (lookback 24) + návrat close do rozsahu | `liquidity_hunter.signal_from_closed_candles` | **LH-WHALE `lh_sweep.signal_from_closed_candles`** — stejný mechanismus, lookback 20, vstup na sweep svíčce | **Duplicita.** Nepřenášet. Rozdíl (24 vs 20 barů) je parametr, ne nová informace. |
| 2 | Potvrzovací uzavřená svíčka po sweepu (j = i+1, close v směru a za close sweepu) | tamtéž | LH-WHALE ne; #105 SNIPER plánuje 5m MSS potvrzení (jiná definice) | **Kandidát feature/ablace** jen v rámci #105 (novelty gate Dot), na oddělených datech; ne z obchodů Hunteru. |
| 3 | Trendové veto EMA20/50 na 15m a 1h („ne proti trendu“) | `_trend`, podmínka `t15!="BEAR" and t1h!="BEAR"` | LH-WHALE `lh_sweep._trend` (stejné EMA20/50, ale přísnější „musí souhlasit“); #105 1H trend | **Duplicita** (volnější varianta). Marginální hodnota neověřena; případně jen ablace v #105. |
| 4 | Relativní objem ≥ 1,05× průměru 20 | tamtéž | LH-WHALE `lh_sweep` (totéž, 1,05×) | **Duplicita.** |
| 5 | Min. knot sweepu ≥ 0,12 ATR | tamtéž | jinde není | **Kandidát feature** k ablaci (#105/Dot), neověřeno. |
| 6 | Taker buy ratio ≥ 0,52 / ≤ 0,48 | parametr `taker_buy_ratio` | — | **Neaktivní**: worker hodnotu nepředává (`None`) ⇒ nikdy netestováno. Nepovažovat za filtr. |
| 7 | Kontrola uzavřených svíček (kontinuita, OHLC sanity, stáří ≤ krok + 45 s) | `liquidity_local.closed` | **LH-WHALE `lh_whale.closed`** (stejný kód) | **Duplicita** — technická kontrola, už sdílená v LH-WHALE. Případné sjednocení = samostatný refaktor po freeze. |
| 8 | Sizing: risk 0,5 % equity na net stop vč. fees/slippage, cap 35 % notional, cíl řešený na net RR 2 | `liquidity_local.advance` | LH-WHALE `lh_whale.advance` (stejný vzor, RR 2,5), `paper_stop_policy` | **Duplicita.** Pozor: `FEE = .0005`/stranu je zastaralé vůči standardu výzkumu **.00095 + slip .0002/stranu** (podnět ChatGPT 7600450229); jakýkoli výzkum s ×1/×2/×3. |
| 9 | Cooldown 20 min po ztrátě / 5 min po zisku, dedup signálu přes `seen` | `liquidity_local.advance` | LH-WHALE (stejné) | **Duplicita.** |
| 10 | Risk Guard (DRAWDOWN_THROTTLE/KILL jen pro nové vstupy) | `risk_guard.gate` | sdílený modul | Zůstává sdílený, beze změny. |

## Shrnutí
- Hunter V2 je z větší části **varianta LH-WHALE** (`lh_sweep`): sweep + reclaim + EMA20/50 + objem 1,05×. Nové jsou jen
  (2) potvrzovací svíčka a (5) min. knot/ATR; (6) taker ratio nebylo nikdy zapojeno.
- Nic se nepřenáší do aktivních botů. (2) a (5) jsou nejvýš vstupy pro novelty gate / ablační protokol v #105 (Dot),
  na datech oddělených od obchodů Hunter V2, s náklady .00095 + .0002/stranu a citlivostí ×1/×2/×3.
- Technické části (7–10) už existují ve sdílených/LH-WHALE modulech; žádná nová utilita.
