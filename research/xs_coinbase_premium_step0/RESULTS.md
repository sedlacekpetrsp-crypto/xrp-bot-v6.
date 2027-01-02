# XS_COINBASE_PREMIUM_1D — krok 0: VÝSLEDEK = **GO_FREEZE_PROTOCOL** (datový / power / překryvový audit, N +0)

2026-12-27, autopilot běh #304. Výhradně PAPER. Žádné budoucí výnosy ani PnL nebyly čteny ani počítány.

## Dohledatelnost
- Protokol + kód + testy FROZEN před daty: `c7e0f315` (`PROTOCOL_STEP0.md`, `FROZEN.sha256` vč. workflow).
- RUN_REQUEST `f0812b3d` ⇒ GitHub Actions run **52048638115** (success): offline testy 13/13, `sha256sum -c` OK, audit, nezávislý
  přepočet z CSV **MATCH**; výstup commit `96e42bb1` (`run/step0.json`, `coins.csv`, `daily.csv`, `recount.json`, `sources.json.gz`).
- Binance Vision spot 1d: 11 195 archivů, **0 neshod CHECKSUM** (SHA-256 v `run/sources.json.gz` spolu s SHA-256 všech odpovědí Coinbase).

## Brány (zmrazené, pořadí dle protokolu)
| Brána | Výsledek | Práh | |
|---|---|---|---|
| A1 přístup | `/products` 200, 398 bází online USD | ≥ 100 | ✔ |
| D2 survivorship | S_del **50** (např. ANT 2022-12…2024-01, BOND 2021-06…2023-09, DREP, ATA) | ≥ 5 | ✔ |
| D3 shoda tickeru | mismatch 804 / 335 648 = **0,24 %** | ≤ 5 % | ✔ |
| P1 power | N_eff vývoj **1 664** / holdout **699** (medián obchodovatelných 87 / 200, min 15 / 149) | ≥ 300 / 75 | ✔ |
| P5 překryv | ρ̄(x, r1) **−0,011**, ρ̄(x, r5) **−0,008** (|ρ| ≥ 0,5 jen v 0,4 % dní) | |ρ̄| < 0,5 | ✔ |

Kandidátních bází 719, se svíčkami Coinbase 288 (z toho 258 s perpem v některém měsíci).

## Poučení D1 (PR #187) — popisně
- Pokrytí po rocích roste plynule s nabídkou Coinbase: 2018 Σ 1 241 mince-dní (≈ 3,4/den: BTC, ETH, LTC, BCH), 2019 3 202,
  2020 7 199 (N_eff 203 dní), od 2021 všechny dny N_eff; žádný prázdný úsek, každý rok 100 % dní s ≥ 1 platnou mincí.
- Nezávislá kontrola existence trhu: první svíčka BCH-USD **2017-12-20** odpovídá dobově známému spuštění BCH na Coinbase
  (19.–20. 12. 2017); BTC/ETH/LTC od začátku okna 2017-12-01. Začátek dat tedy není retenční hranicí zdroje (na rozdíl od Deribitu).
- Omezení: vývojové N_eff je soustředěno do 2020-05…2024 (2018–2019 pod 15 mincí); historie API Coinbase není dokazatelně PIT
  v časovém razítku zveřejnění, jde ale o svíčky z neměnných obchodů (stejný typ důkazu jako klines Binance Vision).

## Rozhodnutí
**GO_FREEZE_PROTOCOL** — další krok: zmrazit protokol kroku 1 (PAPER backtest, jediná varianta dle plánu v `PROTOCOL_STEP0.md`:
long top-5 / short bottom-5 x, USDT-M perp 00:05→00:05, 24 h, náklady 0,095 % + 0,02 % na stranu ×1/×2/×3, skutečný funding
(fail-closed), G0 hrubá hrana ≥ 3× náklad, holdout 2025-01-01…2026-11-30, DSR s N registru, anti-reverzní kontrola vůči r1)
**před** stažením jakýchkoli budoucích výnosů. N +0 (krok 0). Bez merge/deploy/LIVE.

## DODATEK 1 — k Dot DOT-20261227-0430-PR190 (3× MAJOR, SOUHLAS dialog 0640): popisná fakta z uloženého výstupu, brány ani běh se nemění
Spočteno z `run/sources.json.gz` a `run/daily.csv` (commit `96e42bb1`), žádný nový fetch, žádné výnosy.
- **MAJOR 1 (D2 / přeskočená okna):** 3 599 požadavků na svíčky Coinbase = 3 168× HTTP 200 + 431× 404 (vše 404 v prvním okně
  neexistujícího trhu); **0× 429/5xx/síťová chyba**. U 50 bází S_del (550 oken) **žádné okno non-200** ⇒ novější okna vrátila 200
  s prázdným polem, tj. scénář „chybějící nedávné odpovědi vypadají jako delisting“ v tomto běhu nenastal. Prázdné 200 ≠ doložený
  delisting: do protokolu kroku 1 se přidá per-okno requested/success/nonempty/error/schema a delisting podle `status` z `/products`
  (dnešní stav, ne PIT datum) + nezávislý dobový zdroj, jinak D2 jen horní mez.
- **MAJOR 3 (P5 z mála dní / rušení ±1):** ρ definováno ve **všech 1 664** N_eff dnech vývoje (n_rho_r1 = n_rho_r5 = 1 664);
  |ρ(x, r1)| ≥ 0,5 jen v **0,4 %** dní ⇒ průměr není výsledkem rušení silných korelací. Kontrola stáří posledního obchodu / synchronní
  quote zůstává podmínkou protokolu kroku 1 (zmrazit předem).
- **MAJOR 2 (měsíční perp = strop PIT):** platí; N_eff 1 664/699 je optimistická horní mez. Protokol kroku 1 určí obchodovatelnost
  z **denních** perp klines (první/poslední den kontraktu, redenominace 1000×) a vstup 00:05 jen při existující svíčce D+1.
