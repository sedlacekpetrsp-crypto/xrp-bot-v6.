# XS_COINBASE_PREMIUM_1D — protokol PAPER backtestu (krok 1) (**FROZEN 2026-12-27, před stažením cen perpů, fundingu a jakýchkoli budoucích výnosů**)

Výhradně PAPER. Izolovaná větev `research/xs-coinbase-premium-bt-20261227` z `research/xs-coinbase-premium-step0-20261227` @
`fa01854d`. Autopilot běh #305. Krok 0 = **GO_FREEZE_PROTOCOL** (run 52048638115, výstup `96e42bb1`, RESULTS `08b72a47` +
DODATEK 1 `fa01854d`; N_eff 1 664/699 jako horní mez, S_del 50, mismatch 0,24 %, ρ̄ r1 −0,011 / r5 −0,008; draft PR #190).
Dle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“ (a schválení PAPER backtestů 2026-11-06) je oponentura asynchronní a
neblokuje PAPER backtest v izolované větvi; povinná je před sloučením, nasazením nebo zapojením do běžícího PAPER bota.
**Ceny perpů (1d/1m), funding ani výnosy strategie NEbyly staženy ani prohlíženy.** Krok 0 viděl jen svíčky spotu (Coinbase
1d, Binance 1d) a ρ skóre s **minulými** výnosy, včetně holdoutu ⇒ distribuce skóre v holdoutu je prohlédnutá; budoucí výnosy
nedotčené. Data stáhne až GitHub Actions po commitu `RUN_REQUEST`.

Zapracováno ex ante: Dot DOT-20261227-0430-PR190 (3× MAJOR, dialog 0640) a Dot DOT-20261227-0500-PR190-RESULT (8111374153:
GO na zmrazení kroku 1 + MAJOR: pořadí jen z informací do cutoff, vstup = doložená 1m kotace v 00:05, NO_FILL bez náhrady,
existence perpu známá před signálem, funding/exit/netting fail-closed, stáří Coinbase close).

## 1. Hypotéza a jediná primární specifikace (bez mřížky)
H1: mezi mincemi obchodovanými na Coinbase (USD) i Binance (USDT spot) s USDT-M perpem mají mince s **nejvyšší** relativní
prémií Coinbase `x` ve formačním dni D **vyšší** výnos perpu v následujících 24 h (D+1 00:05 → D+2 00:05) než mince s
nejnižší. Znaménko pevné (ex ante z `PROTOCOL_STEP0.md`).
- **Univerzum kandidátů** = zmrazený `research/xs_coinbase_premium_step0/run/coins.csv` (SHA-256 v `FROZEN.sha256`): báze
  s `cb_candles > 0` a neprázdným `perp_symbol` (vč. dnes delistovaných na Coinbase i Binance ⇒ bez survivorship filtru).
  Perpy báze v pořadí sloupce `perp_symbol` (B, 1000B, 1000000B, 1MB + USDT).
- **Coinbase (signál, stáří ceny):** `api.exchange.coinbase.com/products/<B>-USD/candles?granularity=21600` po oknech 75 dní
  (= 300 svíček), od max(2019-12-25, `cb_first`) do 2026-11-28. Pro D: `cb_close` = close 6h svíčky 18:00–24:00 D;
  **čerstvá** jen když tato svíčka existuje (Coinbase vynechává svíčky bez obchodu ⇒ poslední obchod ≤ 6 h před cutoff),
  quote objem dne = Σ close × objem 6h svíček D > 0. Per-okno audit (requested / HTTP / nonempty / schema_ok): okno, které po
  opakování nevrátí 200 + validní JSON, ⇒ všechny dny okna pro bázi **neznámé** (vyřazeno, ne nula, ne delisting).
- **Binance spot 1d** (`data/spot/monthly/klines/<B>USDT/1d/`, `.CHECKSUM` SHA-256): `bn_close` D a D−1, quote objem D > 0.
- **Platná mince-den:** čerstvá Coinbase, oba close > 0, oba objemy > 0. `p = ln cb_close − ln bn_close`, `x = p − medián p`
  přes platné mince dne (medián = celoplošná složka USD vs USDT, evidovaná popisně), `|x| > 0,25` ⇒ mismatch (vyřazeno).
- **Obchodovatelná (existence perpu známá před signálem):** platná ∧ ¬mismatch ∧ některý perp báze má **denní** UM 1d svíčku D
  s quote objemem > 0 (první v pořadí `perp_symbol`; tento symbol se pak použije pro vstup, výstup i funding ⇒ redenominace
  1000× nemění výnos). Měsíční existence se nepoužívá.
- **Způsobilý den:** ≥ 15 obchodovatelných (= P1 kroku 0). Jinak bez obchodu (`few`). Remíza na hranici 5./6. (|Δ| ≤ 1e−12)
  ⇒ bez obchodu (`tie`). Pořadí jen z informací s časem ≤ D+1 00:00 UTC (cutoff).
- **Primární:** long 5 nejvyšších x, short 5 nejnižších x mezi obchodovatelnými; váhy ±0,1 (hrubá expozice 1, dolarově
  neutrální), kapitál 10 000 USDT, bez páky nad 1.
- **Vstup** = open 1m svíčky s open time **přesně D+1 00:05** zvoleného perpu (doložená kotace v okamžiku vstupu). Chybí ⇒
  **NO_FILL**: noha zůstává v hotovosti (váha 0), bez náhrady šestým, jmenovatel (±0,1 ostatních noh) se nemění; evidováno.
- **Výstup** = open 1m D+2 00:05; chybí ⇒ první open ≥ D+2 00:05 (`forced`); žádný ⇒ poslední close (`unresolved`, jen ocenění).

## 2. Anti-reverzní kontrola — zmrazeno ex ante, všechny varianty do N
- `r1` = ln(bn_close D / bn_close D−1) (Binance spot; bez D−1 ⇒ mince nevstupuje do variant `resid` a `base_r1`).
- **`resid`:** v každém způsobilém dni centrované pořadí x a r1 v množině obchodovatelných s r1; denní sklon OLS
  (pořadí x na pořadí r1) se uloží. β_D = průměr sklonů **předchozích** 60 způsobilých dní (≥ 20, jinak `warmup`, bez
  obchodu) — **fit jen z předchozích dní** (Dot). Reziduál e = cr(x) − β_D · cr(r1); long 5 nejvyšších e / short 5
  nejnižších e, jinak jako primární.
- **`base_r1` (rodina reverze):** long 5 nejnižších r1 / short 5 nejvyšších r1, jinak jako primární.
- Spočtené varianty: primary, resid, base_r1 ⇒ **N +3 (493 → 496)**; DSR s N = 496. Nic dalšího se nepočítá ani nevybírá.

## 3. Data (jen veřejná, bez klíčů; Binance zipy ověřeny `.CHECKSUM`, SHA-256 všeho do `run/sources.json.gz`)
- UM 1d `data/futures/um/monthly/klines/<P>/1d/` všech perpů univerza (denní existence, benchmark).
- UM 1m `data/futures/um/monthly/klines/<P>/1m/` jen pro (perp, měsíc) vybraných noh (měsíce D+1 a D+2) otevřeného segmentu.
- UM `data/futures/um/monthly/fundingRate/<P>/` tytéž měsíce; funding nohy = Σ sazeb s časem v (vstup, výstup]; long platí,
  short přijímá; na vstupní notional nohy; chybí měsíční soubor ⇒ fallback 0,03 % jako náklad (evidováno, fail-closed).
- Segmenty formačního dne D: **ladění** 2020-01-01 … 2022-12-31 · **validace** 2023-01-01 … 2024-12-31 · **holdout**
  2025-01-01 … 2026-11-28 (= holdout kroku 0; skóre prohlédnuto ⇒ **REUSED pro příznaky**, výnosy neviděny). 1m data a funding
  validace a holdoutu se **nestáhnou ani nespočtou**, pokud neprojde G0 i G0R na ladění.

## 4. Náklady — netting cílových vah (účetní pravidlo PR #185, Dot R2)
Každý den v 00:05 rebalance z driftovaných vah předchozího dne (w·(1 + ret)) na cílové (±0,1; NO_FILL 0). Obrat = Σ|w_D −
w_drift,D−1| (předchozí den neobchodován ⇒ plné otevření) + Σ|w_drift,D|, není-li další den obchodován (uzavření). ×1: 11,5 bp
na jednotku obratu (9,5 bp fee + 2 bp skluz) = 23 bp RT; ×2/×3 násobí fee + skluz; funding skutečný. **23 bp RT je předpoklad,
ne měřená cena.** Popisně `net2_full_rt` (plné zavření/otevření po 24 h).

## 5. Benchmarky a statistiky
(a) hotovost 0; (b) **EW long** perpů všech obchodovatelných mincí způsobilého dne, výnos UM 1d svíčky D+1 (00:00 → 24:00,
o 5 min posunutý, informační pro G7/G8); (c) BTC perp 1d informačně. Denní řada = obchodované dny. NW lag 5. DSR
(Bailey–López de Prado, V[SR] 0,5 anualizovaný, 365 d) z ln(1 + čistý ×2), N = 496. Popisně: varianta × segment (čistý ×2,
obrat, funding, PF, DD), NO_FILL, forced/unresolved, fallback, stale/mismatch/unknown mince-dny, medián p po rocích.

## 6. Brány (fail closed, jediné vyhodnocení, bez ladění)
- **G0 (ladění, primary, ×1):** průměrný hrubý denní výnos ≥ 3 × c̄, c̄ = 0,00115 × průměrný denní obrat + max(0, −průměrný
  funding/den), **a** NW t hrubého ≥ 2.
- **G0R (ladění):** resid průměrný hrubý > 0 **a** NW t ≥ 2, **a** průměrný čistý ×1 primary − base_r1 ≥ 5 bp/den.
  G0 nebo G0R neprojde ⇒ **NO-GO**, validace a holdout neotevřeny.
- **G1 data/síla:** CHECKSUM vše; Coinbase okna s chybou ≤ 1 %; NO_FILL ≤ 2 % noh primary; forced + unresolved ≤ 1 %;
  fallback fundingu ≤ 10 %; nezávislý přepočet denní řady z `trades.csv.gz` ≤ 1e−9; obchodované dny ladění ≥ 150, validace
  ≥ 300, holdout ≥ 75. Jinak **INCONCLUSIVE**.
- G2 validace ×2: Σ ln(1 + čistý) > 0 a PF > 1,2. G3 holdout ×2: Σ ln > 0 a hrubý stejného znaménka jako ladění.
- G4 DSR validace ×2 (N 496) ≥ 0,95. G5 čistý ×2 > 0 v ≥ 3 ze 4 let 2021–2024. G6 resid čistý ×2 validace Σ ln > 0.
- G7 max DD ×2 validace i holdoutu ≤ 0,6 × max DD benchmarku (b). G8 OLS čistých ×2 validace na (b): α > 0 a NW t ≥ 1,65;
  v holdoutu α > 0.

## 7. Verdikt a evidence
GO ⇔ G0–G8 ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu (ne „zisková strategie“, bez Renderu, bez merge). Jinak NO-GO
(G1 ⇒ INCONCLUSIVE). Registr **N +3** (493 → 496). Po výsledku žádné varianty (jiné okno, horizont, počet noh, práh mismatch,
čerstvost, vstupní minuta, univerzum, spot místo perpu, jiné účetní pravidlo). Výstupy `run/results.json`, `run/signal.csv.gz`
(skóre bez výnosů), `run/trades.csv.gz`, `run/daily.csv`, `run/recount.json`, `run/sources.json.gz` (vč. per-okno auditu
Coinbase), `RESULTS.md` (píše Claude). Kód `bt.py`, testy `tests/test_xs_coinbase_premium_bt.py`, workflow
`.github/workflows/xs-coinbase-premium-bt.yml` spouštěný commitem `RUN_REQUEST`; hashe v `FROZEN.sha256` (ověří Actions).

## 8. Omezení (vědomě, ex ante)
Historie API Coinbase není PIT v čase zveřejnění (svíčky z neměnných obchodů); delisting Coinbase/Binance nemá nezávislý
dobový zdroj ⇒ univerzum je „vše, co API dnes vrací“ (S_del 50 je horní mez dostupnosti delistovaných); ZIP ≠ živá
dostupnost; bid/ask a hloubka neměřeny; Binance spot close bez kontroly stáří (likvidnější strana); funding na vstupní
notional; ekvita uvnitř dne zanedbána; benchmark (b) o 5 min posunutý; holdout skóre prohlédnuto v kroku 0; apriorní
očekávání nízké (≥ 5 XS denních kandidátů NO-GO na G0; 2 × 23 bp × obrat).
