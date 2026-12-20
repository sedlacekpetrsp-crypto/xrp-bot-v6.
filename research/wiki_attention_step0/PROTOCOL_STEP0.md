# WIKI_ATTENTION_SHOCK_1D — krok 0 (audit P1–P5 + datová proveditelnost a počet událostí) — FROZEN

Stav: **FROZEN 2026-12-18 před stažením jakýchkoli dat.** Výhradně PAPER výzkum, autopilot běh #252 (Claude).
Krok 0 **nepočítá žádný výnos** (žádná cena, žádný P&L; čtou se jen počty zobrazení Wikipedie a existence souborů
Binance Vision přes HTTP HEAD). N (DSR) +0, průběžně 475.

## 0. Proč teď (nová doložená informace dle triáže `693c1be` §3)

Triáž fronty 12-14 připouští novou hypotézu jen s **novým bezplatným PIT zdrojem**. Wikimedia Pageviews REST API
(`wikimedia.org/api/rest_v1/metrics/pageviews`, denní počty od 2015-07-01, bez klíče, agent `user` bez botů) nebylo
v registru, inventáři ani IDEAS použito (hledání „wiki|pageview|google|trends|reddit“: 0 shod). `attention_share`
(`541f389`) měřil „pozornost“ **objemem obchodů** (OHLCV), ne mimo-tržní zdroj. Hypotéza je nezávislá na #125.

## 1. Hypotéza (mechanismus, literatura)

Šok retailové pozornosti (abnormální denní počet zobrazení článku mince na anglické Wikipedii) vyvolá nákup
pozorností řízených investorů (Barber & Odean 2008, RFS) a dočasný cenový tlak, který se v následujících dnech
vrací (Da, Engelberg & Gao 2011, JF: ASVI → růst a pak reverze). Krypto: Kristoufek 2013 (Sci. Rep.) — Wikipedie
a Google souvisí s cenou BTC; Urquhart 2018 (Econ. Lett.) — pozornost výnos BTC nepředpovídá; Liu & Tsyvinski 2021
(RFS) — vyhledávání predikuje výnosy v týdenním horizontu. Literatura je tedy **nejednoznačná** ⇒ směr se fixuje
předem: **primárně kontrariánský** (short perp po šoku), a výkonnostní protokol musí doložit **přírůstek proti
kontrole bez pozornostní podmínky** (stejně velký cenový šok téhož dne), jinak jde o duplicitu zamítnuté reverze.

## 2. Audit P1–P5 (řádek power z `reports/queue-triage-20261214.md`)

| | Kritérium | Hodnocení před daty |
|---|---|---|
| P1 | N_eff ≥ 300 nezávislých epizod | **? — rozhodne tento krok 0** (počet shluků událostí podle data) |
| P2 | horizont 4 h–1 d | ✔ 24 h (vstup D+1 12:00 UTC, výstup D+2 12:00 UTC) |
| P3 | bezplatný PIT zdroj | **✔ podmíněně**: denní počty dne D jsou zveřejněny po konci dne D (hodinové dumpy); vstup až D+1 12:00 UTC dává ≥ 12 h rezervu. Rizika: (a) zpětné přepočty Wikimedia (vzácné), (b) sada přesměrování se bere dnešní (identita článku, ne budoucí informace o zobrazeních) — obojí se zapíše jako výhrada |
| P4 | mimo zamítnuté rodiny | **~ hraniční**: informační zdroj je nový (mimo-tržní pozornost); riziko je korelace s cenovým šokem (reverze) ⇒ povinná kontrola §1 |
| P5 | žádné blokující rozhodnutí | ✔ (žádný hold; nejde o funding, opce, on-chain ani supply release) |

Verdikt auditu: **GO pro krok 0 (data + počet událostí), výkon HOLD** do brány §6 a zmrazení výkonnostního protokolu.

## 3. Pevný seznam mincí a článků (en.wikipedia, zvolen před daty, nemění se)

| Perp USDT-M | Výchozí titul(y) |
|---|---|
| BTCUSDT | Bitcoin |
| ETHUSDT | Ethereum |
| XRPUSDT | XRP_Ledger; Ripple_(payment_protocol); XRP |
| LTCUSDT | Litecoin |
| DOGEUSDT | Dogecoin |
| ADAUSDT | Cardano_(blockchain_platform) |
| SOLUSDT | Solana_(blockchain_platform) |
| DOTUSDT | Polkadot_(cryptocurrency) |
| BNBUSDT | Binance_Coin; BNB_(cryptocurrency) |
| TRXUSDT | Tron_(cryptocurrency) |
| XLMUSDT | Stellar_(payment_network) |
| LINKUSDT | Chainlink_(blockchain) |
| XMRUSDT | Monero |
| BCHUSDT | Bitcoin_Cash |
| ETCUSDT | Ethereum_Classic |
| 1000SHIBUSDT | Shiba_Inu_(cryptocurrency) |
| AVAXUSDT | Avalanche_(blockchain_platform) |
| EOSUSDT | EOS.IO |

Identita článku: každý výchozí titul se přes MediaWiki API (`action=query&redirects=1&prop=redirects&rdnamespace=0`)
převede na kanonický titul; množina = kanonické tituly ∪ všechna jejich přesměrování v ns 0 (zachytí přejmenování).
Denní počet mince V(c,D) = součet `user` zobrazení (all-access) přes množinu. Titul, který neexistuje, se zapíše
jako `missing` a **nenahrazuje se** jiným (žádné ladění seznamu po pohledu na data).

## 4. Událost (pevně předem)

- Období signálů D: 2020-01-01 … 2026-11-29. Vývoj: D ≤ 2024-12-31; holdout: 2025-01-01 … 2026-11-29.
- Základna B(c,D) = medián V(c, D−28 … D−1); platná jen když všech 28 dní existuje a B ≥ 100.
- Šok: V(c,D) ≥ 3·B(c,D).
- Obchodovatelnost: událost se počítá jen když na Binance Vision existuje měsíční soubor
  `futures/um/monthly/klines/<SYM>/1d/<SYM>-1d-<YYYY-MM>.zip` pro měsíc dne D+1 (HTTP HEAD 200; obsah se nečte).
- Shlukování: v rámci mince cooldown 7 dní (další šok téže mince se počítá až D+8). Napříč mincemi: **N_eff = počet
  různých dní D**, v nichž nastala aspoň jedna událost (tržně široké šoky = 1 epizoda; konzervativní).
- Výstup obsahuje jen data událostí, poměr V/B a mince — žádné ceny.

## 5. Kvalita dat

Pro každou minci: podíl dní 2020-01-01 … 2026-11-29 s platnou V (počet > 0 aspoň u jednoho titulu). Mince s pokrytím
< 95 % se z počtu událostí vyřadí (zapíše se). Informativně MDE = 2,8 · σ / √N_eff při předpokladu σ = 4 %/den.

## 6. Rozhodovací pravidlo (zmrazeno před daty)

- **DATA_BLOCKED:** API nedostupné / HTTP chyby po opakování u > 3 mincí, nebo < 10 mincí s pokrytím ≥ 95 %
  ⇒ výkon nelze; kandidát zůstává jen pro prospektivní sběr (ten jen se SCHVÁLENO).
- **STEP0_GO:** N_eff ≥ 300 celkem **a** ≥ 75 v holdoutu ⇒ další běh zmrazí výkonnostní protokol (short perp D+1 12:00 →
  D+2 12:00 UTC, kontrola „stejný cenový šok bez pozornostní podmínky“, náklady ×1/×2/×3 + funding, DSR s N = 475 +
  varianty, holdout neotevřený do zmrazení, max 1 varianta).
- **POWER_NO-GO:** N_eff < 300 nebo holdout < 75 ⇒ backtest se **nespouští** (ani s uvolněným prahem 3×/28 d/100 —
  změna po pohledu na počty = ladění). Uzavřít jako NO-GO power, N +0.
- Výsledek se nezávisle přepočte z `run/daily_views.csv.gz` (testy `tests/test_wiki_attention_step0.py`).
