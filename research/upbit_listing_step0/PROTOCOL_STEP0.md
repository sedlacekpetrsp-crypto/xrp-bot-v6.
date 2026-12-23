# UPBIT_KRW_LISTING_SHOCK — krok 0 (datový / power audit) — protokol (**FROZEN 2026-12-23 ~20:40Z, před stažením dat**)

Výhradně PAPER. Hlavní stopa podle CHECKPOINT běhu #283 (fronta bodu 0 vyčerpána ⇒ desk P1–P5 pro **jednu** novou hypotézu).
Podle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“ je oponentura asynchronní a neblokuje PAPER krok 0 v izolované větvi.
**Krok 0 = jen data a síla. Žádné ceny po události, žádné výnosy, žádné PnL.** N +0 (485). Data NEstažena a NEprohlížena
(shell této session nemá přístup na api.upbit.com ani api-manager.upbit.com — proxy 403); stáhne je až Actions po `RUN_REQUEST`.

## 0. Desk 12-23 (novelty gate P1–P5, bez dat)
Hypotéza: **oznámení nového KRW trhu na Upbitu** pro minci, která už má USDT-M perp na Binance, je šok poptávky segmentovaného
korejského retailu (kapitálové kontroly, KRW-only účty — stejná segmentace jako u „kimchi premium“). Okamžitý skok je
neobchodovatelný; otevřená otázka pro pozdější výkonnostní protokol je **reverze / pokračování v horizontu 1 h → 24 h** na
Binance perpu (horizont P2 4 h–1 d). Literatura: listing efekty na burzách (Coinbase/Binance listing pump a následná reverze),
4pillars „The dying Upbit listing pump“ (efekt slábne v čase ⇒ riziko pro holdout, zapsat jako omezení).
Novost: registr/inventář/IDEAS/TEST_LOG — 0 shod „upbit listing / bithumb / KRW listing“. Nejbližší: A1 NEW_LISTING_DRIFT_SHORT
(listing **na Binance**, nová mince), A5 SPOT_LISTING_DRIFT (spot Binance po perpu), G3d KOREAN_PREMIUM (prémie XRP, ne listing),
K11/H-D (delisting Binance, PIT oznámení přes Wayback neprokázán). Zde je událost **cizí burza** a mince už na Binance obchoduje ⇒
jiný mechanismus (externí šok poptávky, ne nová nabídka / nový short). P3: PIT zdroj = vlastní API oznámení Upbitu s časovým
razítkem publikace — **dostupnost z Actions neověřena, ověří ji tento krok**. P5: bez holdu.
Zamítnuto týmž deskem bez dat: short po listingu perpu Binance u mince se spotem (Millerův short-sale efekt) = podmnožina A1
(stejný obchod) ⇒ P4 ✘; DefiLlama TVL momentum ⇒ P3 ✘ (TVL historie se přepočítává, ne PIT); GitHub vývojářská aktivita ⇒ P2 ✘
(týdny–měsíce); makro oznámení FOMC+CPI+NFP ⇒ P1 ✘ (≈ 250 událostí od 2019, K7 FOMC již v registru); Deribit týdenní expirace ⇒
P4 ✘ (sezónnost dne v týdnu); XRPL toky na burzy ⇒ P3 ✘ (štítky adres nejsou PIT, poučení BASE_T #153).
**Bithumb a ostatní korejské burzy jsou ex ante vyloučeny** (bez známého PIT API oznámení); případné rozšíření = nová hypotéza.

## 1. Zdroje (bez klíčů; každá odpověď uložena se SHA-256 do `run/sources.json.gz`)
- U1 oznámení: `https://api-manager.upbit.com/api/v1/announcements?os=web&page=P&per_page=20&category=trade`; když neodpoví
  HTTP 200 s neprázdným seznamem, záloha U2 `https://api-manager.upbit.com/api/v1/notices?page=P&per_page=20`. Stránkuje se
  do prázdné stránky nebo `total_pages` (max 400 stránek). Seznam = první seznam slovníků pod klíči `notices` / `list`.
- Čas publikace t₀ = **nejdřívější** z polí `first_listed_at`, `listed_at`, `created_at` (ISO 8601 s posunem; bez posunu = KST
  +09:00) → UTC. Které pole bylo použito, se eviduje.
- U3 trhy: `https://api.upbit.com/v1/market/all` (jen současné trhy — použito **jen** pro kontrolu úplnosti, ne pro výčet událostí).
- U4 svíčky: `https://api.upbit.com/v1/candles/days?market=KRW-<T>&count=200[&to=…]` stránkováno zpět ⇒ první denní svíčka trhu.
- Binance Vision USDT-M `data/futures/um/monthly/klines/<P>/1d/`: S3 listing + první a poslední měsíční zip (`.CHECKSUM` ověřen)
  ⇒ první/poslední den perpu. P ∈ {T, 1000T, 1000000T, 1MT}+USDT.

## 2. Výčet událostí (jen z oznámení — survivorship: zahrnuje i později delistované mince)
- Titulek je **KRW listing** ⇔ obsahuje „KRW“ nebo „원화“ **a** „마켓“ **a** jedno z {„추가“, „신규“, „거래지원 안내“, „상장“}
  **a** žádné z {„종료“, „유의“, „연기“, „변경“, „중단“, „취소“, „재개“, „이벤트“, „수수료“, „입출금“}.
- Tickery = všechny shody `\(([A-Z0-9]{2,15})\)` v titulku (víc mincí v jednom oznámení ⇒ víc událostí), mimo {KRW, BTC, USDT}.
- Způsobilá událost: perp P mince existuje, první den P ≤ datum(t₀) − 7 d **a** poslední den P ≥ datum(t₀) + 2 d,
  datum(t₀) ∈ ⟨2019-09-15, 2026-11-28⟩. Táž mince znovu do 30 dní od předchozí způsobilé události ⇒ jen první.

## 3. Síla a rozdělení
- **N_eff = počet různých UTC dnů s ≥ 1 způsobilou událostí** (víc mincí týž den = 1 nezávislé pozorování; konzervativní DEFF).
- Kalendář 2019-09-15 … 2026-11-28; holdout = posledních round(0,2·D) dní kalendáře, vývoj = zbytek. Popisně: počty po letech,
  podíl dní s ≥ 2 událostmi, rozdělení hodiny t₀ (UTC).

## 4. Kontrola úplnosti a přesnosti (jen pro mince, které jsou dnes na Upbit KRW)
- První denní KRW svíčka F(T) z U4. **Přesnost** = podíl způsobilých událostí s dnešním KRW trhem, kde F(T) ∈ ⟨datum(t₀) − 1, datum(t₀) + 3⟩.
- **Úplnost** = podíl dnešních KRW trhů s F(T) v kalendáři §3 a perpem způsobilým k F(T) (stejné pravidlo −7/+2 d), k nimž existuje
  KRW-listing oznámení téže mince s datum(t₀) ∈ ⟨F(T) − 3, F(T) + 1⟩ (před deduplikací 30 d).

## 5. Brána (bez ladění, jediné vyhodnocení)
**GO_FREEZE_PROTOCOL** ⇔ oznámení dostupná (U1 nebo U2) **a** nejstarší oznámení ≤ 2020-06-30 **a** N_eff vývoj ≥ 300 **a**
N_eff holdout ≥ 75 **a** přesnost ≥ 0,90 **a** úplnost ≥ 0,90 (obě při ≥ 30 kontrolovaných položkách, jinak FAIL).
Jinak NO-GO s kódem prvního selhání v tomto pořadí: `BLOCKER_ACCESS`, `BLOCKER_HISTORY`, `POWER_NO-GO`, `COVERAGE_FAIL`.
NO-GO ⇒ STOP bez variant (žádné rozšíření o Bithumb, jiné filtry titulků ani kratší dedup).

## 6. Reprodukovatelnost
`run/events.csv` (id oznámení, t₀ UTC, pole t₀, ticker, perp, způsobilost, důvod) + `run/checks.csv` ⇒ `audit.py recount` nezávisle
(jiná cesta než `run`) přepočte N_eff, split, přesnost, úplnost a bránu a porovná s `run/step0.json`.
