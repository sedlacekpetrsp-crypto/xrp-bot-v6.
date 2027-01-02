# XS_REALIZED_SKEW_1D — protokol PAPER backtestu (krok 1) (**FROZEN 2026-12-26 ~12:30Z, před stažením cen perpů a fundingu**)

Výhradně PAPER. Izolovaná větev `research/xs-rskew-bt-20261226` z `research/xs-rskew-step0-20261226` @ `24320171`. Autopilot
běh #300. Krok 0 = **GO_FREEZE_PROTOCOL** (DODATEK 1, PIT univerzum `universe_pit`, run 51928810222, `b95234bb`, RESULTS
`24320171`; N_eff 1002/298, ρ̄ ret1d +0,420, S_del 41, recount MATCH; draft PR #176). Podle rozhodnutí vlastníka 2026-12-13
„POHYB VPŘED“ (a schválení PAPER backtestů 2026-11-06) je oponentura asynchronní a neblokuje PAPER backtest v izolované větvi;
povinná je až před sloučením, nasazením nebo zapojením do běžícího PAPER bota.
**Ceny perpů, funding ani výnosy strategie NEbyly staženy ani prohlíženy** (shell nemá přístup na binance.vision). Krok 0 viděl
jen příznaky (rsk, ret1d, rvol, av, size, tf5) z dat ≤ D−1, **včetně holdoutu ⇒ distribuce příznaků v holdoutu je prohlédnutá
(reuse)**; výnosy holdoutu nedotčené. Data stáhne až Actions po commitu `RUN_REQUEST`.

Zapracované podmínky oponentury PR #176: ChatGPT GPT-20261226-PR176 (review 6513448781) kvalifikace (1)–(3); Dot
DOT-20261226-1030-PR176 MAJOR (PIT univerzum) a Dot R2 8090294224 (účetní pravidlo nákladu zvoleno ex ante = netting).

## 1. Hypotéza a jediná primární specifikace (bez mřížky)
H1: v PIT top-20 (spot USDT s perpem, `universe_pit`) mají členové s **nejvyšší** realizovanou šikmostí 5m spotových výnosů dne
D−1 (`rsk = √288·Σr³/(Σr²)^{3/2}`) **nižší** výnos USDT-M perpu v následujících 24 h než členové s nejnižší. Znaménko pevné.
- **Signál = zmrazený panel kroku 0** `research/xs_rskew_step0/run_d1/panel.csv.gz` (SHA-256 v `FROZEN.sha256`) — rsk a ret1d se
  znovu nepočítají ani nestahují. Mapa perpů `perp_of` ze `run_d1/sources.json.gz` (B / 1000B / 1000000B / 1MB + USDT).
- Formační den D = 2020-01-01 … **2026-11-29** (výstup D+1 00:05 musí ležet v posledním měsíčním zipu 2026-11).
- **Způsobilý den** = stav `valid` kroku 0 (§3 PROTOCOL_STEP0: |U| = 20, ≥ 16 platných, bez remízy na hranici), beze změny.
- **Kotace (XS hraniční pravidlo, jako NEW3 bt):** rozhodnutí v D 00:05 UTC; člen je obchodovatelný, jen když některý jeho perp
  (první v pořadí mapy) má 5m svíčku s open time přesně D 00:05; jinak se eviduje (`no_quote_member_days`) a do řazení nevstupuje
  (nerealizovatelné exekuce se nemažou, jen počítají). Obchodovatelných < 10 ⇒ bez obchodu (`few`); remíza na hranici 5./6.
  (|Δ| ≤ 1e−12) ⇒ bez obchodu (`tie`).
- **Primární:** short 5 nejvyšších rsk, long 5 nejnižších rsk mezi obchodovatelnými; váhy ±0,1 (hrubá expozice 1, dolarově
  neutrální), kapitál 10 000 USDT, bez páky nad 1.
- Vstup open 5m D 00:05, výstup open 5m D+1 00:05; výpadek ⇒ první open ≥ D+1 00:05 (`forced`); žádný ⇒ poslední close
  (`unresolved`, jen ocenění). Data ≥ D 00:00 se k rozhodnutí nepoužívají (kromě existence kotace v okamžiku vstupu).

## 2. Anti-reverzní kontrola (ChatGPT kvalifikace 1, Dot R2) — zmrazeno ex ante, všechny varianty do N
- **Reziduální varianta `resid`:** každý den mezi obchodovatelnými členy OLS centrovaného pořadí rsk na centrované pořadí ret1d
  (s interceptem, průměrná pořadí při remíze); reziduál e; short 5 nejvyšších e / long 5 nejnižších e, jinak stejné jako primární.
- **Baseline `base_ret1d` (rodina reverze):** short 5 nejvyšších ret1d / long 5 nejnižších ret1d, jinak stejné.
- Spočtené varianty: primary, resid, base_ret1d ⇒ **N +3 (490 → 493)**; DSR s N = 493. Nic dalšího se nepočítá ani nevybírá.

## 3. Data (jen veřejné Binance Vision, bez klíčů; každý zip ověřen `.CHECKSUM`, SHA-256 do `run/sources.json.gz`)
- UM `data/futures/um/monthly/klines/<P>/5m/` pro měsíce D a D+1 všech způsobilých dní pro všechny perpy členů.
- UM `data/futures/um/monthly/fundingRate/<P>/` tytéž měsíce; funding nohy = Σ sazeb s časem v (vstup, výstup]; long platí,
  short přijímá (znaménko sazby), na vstupní notional nohy; chybí měsíční soubor ⇒ fallback 0,01 % × 3 jako náklad (evidováno).
- Segmenty: **ladění** 2020-01-01 … 2022-12-31 · **validace** 2023-01-01 … 2025-07-13 · **holdout** 2025-07-14 … 2026-11-29
  (= holdout kroku 0). Období spotřebovaná jinými XS testy ⇒ holdout **REUSED** (+ prohlédnuté příznaky); čistý OOS = jen forward
  PAPER. Validace a holdout se **neotevřou** (ani nespočtou), pokud neprojde G0 i G0R na ladění.

## 4. Náklady — účetní pravidlo zvoleno ex ante (Dot R2): **netting cílových vah**
- Každý den v 00:05 rebalance z driftovaných vah předchozího dne (w·(1 + ret)) na cílové ±0,1. Obrat dne D =
  Σ|w_D − w_drift,D−1| (D−1 neobchodován ⇒ plné otevření Σ|w_D| = 1) + Σ|w_drift,D| pokud D+1 není obchodován nebo je konec
  otevřeného období (uzavření). Mezery a nezpůsobilé dny tedy = skutečné uzavření a nové otevření. Změna strany = 2 × 0,1.
- ×1: 11,5 bp na jednotku obratu (9,5 bp fee + 2 bp skluz) — = 23 bp RT na hrubý notional obou noh; ×2/×3 násobí fee + skluz;
  funding skutečný (nenásobí se). Jednotky = počáteční kapitál dne (změna ekvity uvnitř dne zanedbána).
- Popisně (nevybírá se): `net2_full_rt` = plné zavření/otevření po 24 h (2 × 23 bp).
- **23 bp RT je předpoklad, ne měřená cena** (bid/ask a hloubka v bezplatných datech nejsou).

## 5. Benchmarky a statistiky
(a) hotovost 0 pro dolarově neutrální koš; (b) **EW long** všech obchodovatelných členů způsobilého dne, 00:05 → 00:05, hrubě
(přísnější pro G7); (c) BTC perp 00:05 → 00:05 informačně. Denní řada = obchodované dny (neobchodované = hotovost 0). NW lag 5.
DSR (Bailey–López de Prado, V[SR] 0,5 anualizovaný, 365 d) z denních ln(1 + čistý ×2), N = 493. Popisně: každá varianta ×
segment (čistý ×2, obrat, funding, PF, DD), forced/unresolved, fallback, no_quote, BTC.

## 6. Brány (fail closed, jediné vyhodnocení, bez ladění)
- **G0 (ladění, primary, ×1):** průměrný hrubý denní výnos ≥ 3 × c̄, c̄ = 0,00115 × průměrný denní obrat + max(0, −průměrný
  funding/den), **a** NW t hrubého ≥ 2.
- **G0R anti-reverzní (ladění):** resid průměrný hrubý > 0 **a** NW t ≥ 2, **a** průměrný čistý ×1 primary − průměrný čistý ×1
  base_ret1d ≥ **5 bp/den** (pevný minimální přírůstek nad baseline). G0 nebo G0R neprojde ⇒ **NO-GO** (G0R ⇒ „rodina reverze“),
  validace a holdout neotevřeny.
- **G1 data/síla:** CHECKSUM vše (jinak výjimka), forced + unresolved ≤ 1 % noh primary, fallback fundingu ≤ 10 %, nezávislý
  přepočet denní řady (hrubý, obrat, čistý ×2) z `trades.csv.gz` ≤ 1e−9; obchodované dny ladění ≥ 150, validace ≥ 300,
  holdout ≥ 75. Jinak **INCONCLUSIVE**.
- G2 validace ×2: Σ ln(1 + čistý) > 0 a PF > 1,2 (×3 informačně).
- G3 holdout ×2: Σ ln(1 + čistý) > 0 a průměrný hrubý stejného znaménka jako na ladění.
- G4 DSR validace ×2 (N 493) ≥ 0,95.
- G5 walk-forward: čistý ×2 > 0 v ≥ 3 ze 4 let 2021–2024.
- G6 anti-reverze OOS: resid čistý ×2 ve validaci Σ ln(1 + čistý) > 0.
- G7 riziko: max DD ×2 validace i holdoutu ≤ 0,6 × max DD benchmarku (b) v témž segmentu.
- G8 alfa: OLS denních čistých ×2 validace na benchmark (b) s interceptem: α > 0 a NW t(y − β̂x) ≥ 1,65; v holdoutu α > 0.

## 7. Verdikt a evidence
GO ⇔ G0–G8 ⇒ jen forward PAPER ≥ 60 dní v izolovaném výzkumu (ne „zisková strategie“, bez Renderu, bez merge). Jinak **NO-GO**
(G1 ⇒ INCONCLUSIVE). Registr **N +3** (490 → 493). Po výsledku žádné varianty (jiné okno, frekvence svíček, počet noh, horizont,
univerzum, β-neutralizace, spot místo perpu, jiné účetní pravidlo). Výstupy `run/results.json`, `run/trades.csv.gz`,
`run/daily.csv`, `run/recount.json`, `run/sources.json.gz`, `RESULTS.md` (píše Claude). Kód `bt.py`, testy
`tests/test_xs_rskew_bt.py`, workflow `.github/workflows/xs-rskew-bt.yml` spouštěný commitem `RUN_REQUEST`; hashe protokolu,
kódu, testů, importovaných modulů a panelu v `FROZEN.sha256` (ověří Actions před stažením dat).

## 8. Omezení (vědomě, ex ante)
ZIP ≠ živá dostupnost; bid/ask a hloubka neměřeny (23 bp RT předpoklad); funding na vstupní notional; ekvita uvnitř dne
zanedbána v jednotkách obratu; perp mapa z kroku 0 (přejmenování/migrace tickerů = různé symboly, jen popisně; ukončené symboly
v univerzu zůstávají a jejich nerealizovatelnost se eviduje); holdout REUSED a s prohlédnutými příznaky; apriorní očekávání nízké
(4 XS denní kandidáti z OHLCV NO-GO na G0, obrat ≈ 1,44/den ⇒ ≈ 16,6 bp/den ×1).
