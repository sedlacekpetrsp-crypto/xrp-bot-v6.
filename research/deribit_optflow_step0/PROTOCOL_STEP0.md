# DERIBIT_OPTION_FLOW_1D — krok 0 (datový / power / překryvový audit) — protokol (**FROZEN 2026-12-26 ~16:40Z, před stažením dat**)

Výhradně PAPER. Izolovaná větev `research/deribit-optflow-step0-20261226`. Autopilot běh #301 (příprava), HUNT-DAILY **12-27 (1/3)**:
denní strop 3/3 pro 12-26 je vyčerpán (PERP_LAUNCH #297, XS_KOREAN #298, XS_REALIZED_SKEW #299) ⇒ `RUN_REQUEST` smí být
commitnut **nejdřív 2026-12-27 00:00 UTC** a hypotéza se počítá do 12-27. N +0 (493). Krok 0 **nečte žádné ceny od D 00:00 UTC dál,
žádné výnosy strategie ani PnL**. Data NEstažena a NEprohlížena (shell nemá přístup na deribit.com ani binance.vision); stáhne je až
GitHub Actions. Oponentura ChatGPT/Dot asynchronní (rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“), povinná až před sloučením/nasazením.

## 0. Hypotéza, mechanismus, novost
- **Mechanismus:** informovaní obchodníci preferují opce (páka, skrytí) ⇒ směr agresivně kupovaných opcí nese informaci, kterou
  podkladové aktivum vstřebá se zpožděním (Easley–O'Hara–Srinivas 1998; Pan–Poteshman 2006 RFS: poměr put/call z nákupů
  předpovídá výnosy akcií další den a týden). Deribit = ~85–90 % světového objemu krypto opcí ⇒ jediný reprezentativní zdroj.
  **Směr zmrazen ex ante:** převaha taker nákupů callů ⇒ lepší výnos BTC/ETH v dalších 24 h, převaha putů ⇒ horší.
- **Skóre:** pro aktivum C ∈ {BTC, ETH} a den D: z obchodů opcí Deribit s časem v [D−1 00:00, D 00:00) UTC a `direction = buy`
  (taker kupuje): `CB` = Σ amount × index_price u callů, `PB` = totéž u putů (typ = poslední znak `instrument_name`, C/P);
  `flow(D) = (CB − PB) / (CB + PB)`. Všechny obchody vč. blokových (jedna definice, bez filtru splatnosti/strike).
  `z(D) = (flow(D) − průměr) / sm. odch.` z platných `flow` dní D−91 … D−2 (≥ 60 platných, sd > 0), jinak z = None.
- **Plán kroku 1 (jen informace; zmrazí se vlastním PROTOCOL.md až po GO, před cenami):** D 00:05 UTC na USDT-M perpu Binance
  long C při z ≥ +1, short při z ≤ −1, jinak bez pozice; držení 24 h; BTC a ETH každý 50 % kapitálu; náklady 0,095 % + 0,02 % na
  stranu ×1/×2/×3 (pozice se nepřeotevírá, pokud následující den drží stejný směr), skutečný funding; G0 hrubě ≥ 3× náklad
  a NW t ≥ 2 jen na ladění; validace/holdout až po PASS G0 (šablona Dot PR #185: do PASS G0 nestahovat ceny val/hold).
  Jedna varianta, bez ladění prahu 1, okna 90 d, horizontu ani filtrů.
- **Novost (P4):** registr, inventář a TEST_LOG — 0 shod pro tok opčních obchodů (taker nákupy call/put). Nejbližší: `btc_option_skew_risk_on`
  (`c115dfb`, cena opcí = implikovaná šikmost, NEPROŠEL), `btc_variance_risk_premium` (`caf3894`, DVOL − RV, NEPROŠEL), K6 VRP_BVOL
  (DATA NO-GO), K8 DERIBIT_MONTHLY_EXPIRY (kalendář expirací), spotový taker flow (XS_TAKER_FLOW PR #138, SPOT_LED). Proto §5
  vyžaduje |ρ| < 0,5 vůči ret1d, ret5d, rozpětí (rvol), spotovému taker flow a změně objemu opcí.
- **P1** ověří tento krok; **P2** horizont 24 h, konkrétní mechanismus; **P3** bezplatný zdroj `history.deribit.com` (veřejné API bez klíče;
  obchod = neměnný záznam s časovým razítkem a `trade_id`, PIT podle času obchodu; revize archivu nelze ověřit ⇒ SHA-256 každé
  stránky odpovědi do `run/sources.json.gz`) + Binance Vision 1d spot (`.CHECKSUM`); **P5** bez holdu.
- **Předem známá slabina:** potřebná hrubá hrana ≥ 3 × 23 bp ≈ 69 bp na aktivní den; na akciích efekt řádu desítek bp/den v extrémních
  kvantilech. GO zde ⇒ jen zmrazení backtestu s G0; nic víc.

## 1. Data
- Formační dny D = **2019-07-01 … 2026-11-30** (ETH opce Deribit od 2019-03; 90denní báze ⇒ první z ≈ 2019-07). Holdout = posledních
  20 % kalendářních dní (stejné pravidlo jako `segment` šablon).
- Deribit: `GET https://history.deribit.com/api/v2/public/get_last_trades_by_currency_and_time?currency=C&kind=option&start_timestamp=S&end_timestamp=E&count=1000&sorting=asc`
  po jednotlivých dnech; stránkování: další `S` = čas posledního obchodu stránky (včetně), deduplikace podle `trade_id`; konec, když
  `has_more = false`. **Den je úplný** jen pokud stránkování doběhlo bez chyby (≤ 5 opakování s čekáním) a nezacyklilo se
  (stránka 1000 obchodů se stejným časem ⇒ den neúplný, fail closed). Obchody mimo [S, E) se zahazují.
- Binance Vision spot 1d BTCUSDT / ETHUSDT 2019-03 … 2026-11 (měsíční zipy, `.CHECKSUM`): kontroly ze dne D−1 a dřív.

## 2. Platný den (C, D) — vše z dat ≤ D−1 23:59:59 UTC
Den D−1 úplný, ≥ 100 opčních obchodů, CB + PB > 0, z ≠ None. Stav: `incomplete` / `thin` / `no_base` / `valid`;
`active` = valid a |z| ≥ 1 (směr = znaménko z).
Kontroly (spot 1d Binance): `ret1d = ln(C_{D−1}/C_{D−2})`, `ret5d = ln(C_{D−1}/C_{D−6})`, `rng = ln(H_{D−1}/L_{D−1})`,
`tf1d = taker_buy_quote/quote_volume − 0,5` dne D−1, `dvol_opt = ln((CB+PB)(D) / průměr (CB+PB) D−31 … D−2)` (chybí-li ⇒ None).

## 3. Statistiky (zvlášť vývoj / holdout, zvlášť BTC / ETH a součet)
- Počty dní podle stavu; podíl úplných dní (pokrytí); počet aktivních (C, D) a z toho long/short.
- **N_eff:** pro každé aktivum řada s(D) ∈ {−1, 0, +1} (0 pro neaktivní i neplatné dny) za segment; ρ_k = autokorelace s(D) pro
  k = 1…10, useknutí na prvním ρ_k ≤ 0; N_eff(C) = min(N_act, N_act / (1 + 2 Σ ρ_k)); N_eff = součet přes BTC a ETH.
- **Překryv:** Spearman ρ(z, k) přes platné dny vývoje i holdoutu dohromady, zvlášť pro BTC a ETH, k ∈ {ret1d, ret5d, rng, tf1d, dvol_opt}
  (None vynechat; < 100 párů ⇒ None). Popisně ρ(z_BTC, z_ETH) a autokorelace z lag 1.
- Popisně: průměr flow, podíl blokových obchodů na notional, počet obchodů/den (medián), počet stránek.

## 4. Brány (bez ladění, jediné vyhodnocení; první selhání v tomto pořadí rozhoduje)
1. **D1 data:** pokrytí úplnými dny ≥ 95 % ve vývoji i holdoutu u obou aktiv, jinak **DATA_NO-GO** (zdroj nedostupný ⇒ **DATA_BLOCKED**).
2. **P1 power:** N_eff vývoj ≥ 300 **a** holdout ≥ 75, jinak **POWER_NO-GO**.
3. **P5 překryv:** |ρ| < 0,5 pro všech 5 kontrol u obou aktiv (None = selhání), jinak **OVERLAP_NO-GO**.
4. Vše ✔ ⇒ **GO_FREEZE_PROTOCOL** (jen zmrazení PROTOCOL.md kroku 1 před cenami po D 00:00; není důkaz hrany).
Jinak STOP bez variant (jiný práh, okno, filtr splatnosti/bloků, jen BTC, jiný horizont).

## 5. Reprodukovatelnost
`run/panel.csv.gz` (asset, D, seg, state, n_trades, CB, PB, flow, z, s, ret1d, ret5d, rng, tf1d, dvol_opt) ⇒ `audit.py recount` bez sítě
(stejnou čistou funkcí `stats`, tj. kontrola reprodukovatelnosti z panelu, ne nezávislá implementace) přepočte pokrytí, N_eff a ρ a porovná s `run/step0.json` (tolerance 1e−9); neshoda ⇒ job selže. `run/sources.json.gz` = SHA-256 všech
stránek Deribit (po dnech) a zipů Binance. Hash protokolu, `audit.py` a testů v `FROZEN.sha256` (kontrola v Actions před stažením dat).
RESULTS.md píše Claude. Bez merge/deploy/LIVE.

## DODATEK 1 (2026-12-26 ~16:00Z, po Dot DOT-20261226-1630-PR187 nad `02ff98c6`; FROZEN před prvním stažením dat)
Data dosud nestažena (`RUN_REQUEST` neexistuje). Přijaty 2× MAJOR + MINOR; žádná nová varianta signálu, prahy beze změny.
- **P1 power (MAJOR 1, přijato):** součet N_eff BTC + ETH předpokládal nezávislost. **Nově rozhoduje společný kalendář:** pro každý den
  segmentu p(D) = s_BTC(D) + s_ETH(D); N_act = počet dní, kdy je aktivní **aspoň jedno** aktivum (max. 1 událost/den); ρ_k =
  autokorelace p, k = 1…10, useknutí na prvním ρ_k ≤ 0; N_eff = min(N_act, N_act/(1 + 2Σρ_k)). Brána 300/75 beze změny.
  Popisně: N_eff každého aktiva zvlášť, dny se souběhem, souběh stejným směrem, korelace s_BTC × s_ETH. Výběr jen BTC po výsledku
  je zakázán (jediná specifikace = obě aktiva).
- **Úplnost dat (MAJOR 2, přijato):** odpověď musí mít `trades` (seznam) a `has_more` (bool), jinak den neúplný. Každý obchod musí mít
  neprázdné řetězcové `trade_id`, celočíselný `timestamp`, `direction` ∈ {buy, sell}, typ C/P z `instrument_name`, `amount` > 0 a
  `index_price` > 0 (konečné); jediný vadný záznam ⇒ den neúplný (fail closed, nic se nenahrazuje nulou). Ukládá se manifest
  dne: počet unikátních `trade_id` a SHA-256 jejich seřazeného seznamu (vedle SHA-256 stránek). **Nezávislá kontrola úplnosti:**
  20 úplných dní na aktivum vylosovaných pevným semenem 20261227 se stáhne znovu jinou cestou stránkování (24 hodinových oken);
  množina `trade_id` se musí přesně shodovat se stažením po dni. Jediná neshoda/chyba ⇒ **DATA_NO-GO**. Stránkování po instrumentu
  (doporučení Deribitu) se nepoužívá kvůli objemu; časové stránkování „včetně“ + deduplikace je bezztrátové, pokud na jedné ms není
  > 1000 obchodů (to je detekováno a fail closed) — hodinová kontrola je jeho nezávislá zkouška, ne důkaz.
- **Recount:** `audit.py recount` je **rekonstrukce z denních agregátů** v panelu (bez sítě), ne nezávislý přepočet z raw obchodů;
  výsledek hodinové kontroly se přebírá ze `step0.json`.
- **MINOR (přijato):** (i) blokové obchody zůstávají v jediné specifikaci; caveat: `direction` u bloků (off-book, často vícenohé)
  je označení strany, ne nutně agresivní informovaný nákup ani otevření delta pozice; podíl bloků se reportuje po segmentech a
  aktivech (sloupec `block` v panelu). (ii) **P5 brána jen na vývoji** (každé aktivum zvlášť); ρ v holdoutu jen popisně, označené jako
  reuse holdout příznaků (ceny/výnosy holdoutu dál nedotčené). (iii) `dvol_opt` přejmenováno na **`tbuy_opt`** = ln(taker-buy
  notional call+put dne D−1 / průměr D−31 … D−2), ne celkový objem opcí.
- Hash protokolu (vč. dodatku), `audit.py`, testů (16) a workflow v `FROZEN_D1.sha256`; `FROZEN.sha256` zůstává jako záznam `02ff98c6`.
