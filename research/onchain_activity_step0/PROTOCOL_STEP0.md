# XS_ONCHAIN_ACTIVITY_SHOCK_1D — krok 0 (datový / power / překryvový audit) — protokol (**FROZEN 2026-12-24 ~04:30Z, před stažením dat Coin Metrics**)

Výhradně PAPER. Izolovaná větev `research/onchain-activity-step0-20261224`. N +0 (485). Žádné ceny po rozhodnutí (D 00:00 UTC a
později), žádné výnosy, žádné PnL. Data Coin Metrics NEstažena a NEprohlížena (shell nemá síť); stáhne je až GitHub Actions po
commitu `RUN_REQUEST`. Oponentura ChatGPT/Dot asynchronní (rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“), povinná až před
sloučením/nasazením.

## 0. Proč (desk P1–P5, autopilot běh #286)
- **Mechanismus:** počet aktivních on-chain adres je přímá míra skutečného užívání sítě (ne ceny ani burzovního objemu).
  Liu–Tsyvinski (RFS 2021, „Risks and Returns of Cryptocurrency“) dokládají, že růst uživatelů/adres souvisí s budoucími výnosy
  kryptoměn. Hypotéza pro případný backtest (zmrazit až v PROTOCOL.md po GO): průřezově **long 3 nejvyšší / short 3 nejnižší
  šoky aktivity aa** v PIT top-20, 24 h, perp.
- **Novost:** registr, inventář 110 hypotéz, IDEAS a celé `research/autopilot` — 0 shod pro active addresses / AdrActCnt /
  network growth / NVT / Tsyvinski. Nejbližší rodiny: XS_ABNORMAL_VOLUME (PR #135), XS_TRADE_SIZE (krok 0 NO-GO power),
  XS_TAKER_FLOW (PR #138), WIKI_ATTENTION (PR #136), XS_SIZE_LIQUIDITY (PR #128), K10 XRPL_EXCHANGE_INFLOW (jiný mechanismus:
  toky na burzy, jen XRP). Brána §5 vyžaduje |ρ̄| < 0,5 vůči objemovému šoku, šoku počtu obchodů, velikosti, obratu a toku.
- **P1** N_eff ≥ 300/75 — ověří tento krok; **P2** horizont 1 d; **P3** bezplatný zdroj na seznamu P3 probe běhu #285
  (`community-api.coinmetrics.io` HTTP 200 z Actions, `85a5ade`); **P4** mimo zamítnuté rodiny — ověří §5; **P5** bez holdu.
- **Předem známé slabiny:** (a) Coin Metrics nedává vintáže ⇒ hodnoty mohou být zpětně přepočteny při změně metodiky (počty
  z blockchainu jsou jinak deterministické); proto zpoždění o 1 den navíc (A(D−2)) a holdout/forward PAPER rozhodne. (b) Pokrytí
  community verze je jen část top-20 ⇒ proto brána ≥ 10 platných členů. (c) XS denní kandidáti z OHLCV měli hrubou hranu
  0,8–4,6 bp/den vs náklad ≈ 5 bp/den; GO zde ⇒ jen zmrazení backtestu s G0 hrubě ≥ 3× náklad a NW t ≥ 2.

## 1. Data
- **Univerzum beze změny** = `input/panel_xs_trade_size_1a50d0e.csv.gz` (PIT top-20 Binance spot USDT s USDT-M perpem, formační dny
  2020-01-01 … 2026-11-30, segmenty dev/hold = holdout posledních 20 % dní; vzniklo v kroku 0 XS_TRADE_SIZE_1D, run 50960308124,
  commit `1a50d0e` větve `research/xs-trade-size-step0-20261222`, SHA-256 `0e4caa1c…2a6f03`). Z panelu se berou sloupce D, seg,
  rank, sym, valid a kontroly av, an, size, ret1d, tf5 (všechny jen z dní ≤ D−1).
- **Signál:** Coin Metrics Community API v4 `timeseries/asset-metrics`, metrika `AdrActCnt`, `frequency=1d`, 2019-10-01 … 2026-11-30,
  bez klíče, pauza 0,7 s mezi dotazy. SHA-256 každé odpovědi a stav HTTP do `run/sources.json.gz`; `full_name` z `catalog/assets`
  popisně (kontrola kolize tickerů oponenturou).
- **Mapování** symbol → asset: odříznout `USDT`, odříznout úvodní `1000`, malá písmena; vyřadit báze s ≤ 2 znaky (riziko kolize),
  ne-ASCII a stablecoiny/zlato (usdc, usdt, fdusd, tusd, busd, dai, usdp, paxg, xaut, eur, usd1). Odpověď ≠ 200 ⇒ bez řady.

## 2. Příznak (jen dny ≤ D−2)
- **aa** = ln A(D−2) − ln průměr A(D−32 … D−3); všechny dny přítomné a > 0, jinak chybí (člen neplatný).
- Popisně **gr7** = ln průměr A(D−8 … D−2) − ln průměr A(D−36 … D−9) (pomalý růst; v bráně se nepoužije).
- Člen platný ⇔ `valid` = 1 v panelu **a** aa existuje.

## 3. Denní stav (jediné pořadí kontrol)
řádků univerza < 20 ⇒ `univ_lt20`; platných členů < 10 ⇒ `incomplete`; remíza aa na hranici 3./4. shora nebo zdola (|Δ| ≤ 1e−12)
⇒ `tie`; jinak **`valid`** (nohy top-3 / bottom-3).

## 4. Statistiky
- Počty dní podle stavu vývoj / holdout; Ø platných členů ve valid dnech; histogram počtu členů s aa; první valid den.
- Průřezová Spearman ρ(aa, k) za valid den, průměr přes dny, k ∈ {av, an, size, ret1d, tf5}; gr7 popisně. Den s chybějící kontrolou
  u některého platného člena se pro tu kontrolu vynechá.
- **N_eff** metodou A §5 (jako XS_TRADE_SIZE): pořadí aa normované na [−1, 1], ρ̄_k přes páry (symbol, D, D+k), k = 1…10, useknutí
  na prvním ρ̄_k ≤ 0; N_eff = min(N, N/(1 + 2Σρ̄_k)); zvlášť vývoj / holdout.

## 5. Brána (bez ladění, jediné vyhodnocení)
**GO_FREEZE_PROTOCOL** ⇔ N_eff vývoj ≥ 300 **a** N_eff holdout ≥ 75 **a** |ρ̄(aa, k)| < 0,5 pro všech 5 k. Jinak **NO-GO** bez ladění
a bez variant (jiné okno, gr7 místo aa, jiná metrika Coin Metrics, jiné mapování, menší minimum členů). Selhání API (žádná řada) ⇒
**NO-GO / BLOCKER_ACCESS**. GO není důkaz hrany; backtest dostane vlastní PROTOCOL.md (perp, vstup ≥ 00:05 UTC, 24 h, náklad 23 bp
round-trip ×1/×2/×3, skutečný funding, G0 hrubě ≥ 3× náklad a NW t ≥ 2, DSR s N 485 + počet variant, holdout až po validaci).

## 6. Reprodukovatelnost
`run/panel.csv.gz` (D, seg, rank, sym, valid, aa, gr7, av, an, size, ret1d, tf5) ⇒ `audit.py recount` druhou implementací (čistý Python)
přepočte počty valid dní, N_eff a ρ̄ pěti kontrol a porovná se `run/step0.json` (tolerance 1e−9); neshoda ⇒ job selže.
Hash protokolu, `audit.py`, testů a vstupního panelu ve `FROZEN.sha256` (kontrola v Actions před stažením dat).
