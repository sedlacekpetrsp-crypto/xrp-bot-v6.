# NEW3 A CADENCE — krok 0 (datový / power audit) — protokol (**FROZEN 2026-12-21 ~15:30Z, před stažením dat**)

Výhradně PAPER. Hypotéza A ChatGPT GPT-NEW3-20261221-R1 (#125 komentář 7910873447), triáž P1–P5 `6375ba4`
(`reports/new3-triage-20261221.md`), STATE `427f3e7` fronta #125 bod (4). Podle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“
oponentura asynchronní, neblokuje PAPER krok 0 v izolované větvi.
**Krok 0 = jen data a síla. Žádné ceny po vstupu, žádné výnosy, žádné PnL.** N +0 (478). Data NEstažena a NEprohlížena
(shell nemá přístup na binance.vision); stáhne je až Actions po commitu `RUN_REQUEST`. Skóre = `research/new3/core.cadence`
(`6375ba4`) beze změny.

## 1. Data (jen veřejné Binance Vision, bez klíčů; SHA-256 každého zipu do `run/sources.json.gz`)
- Spot `data/spot/monthly/klines/<SYM>/1d/` 2019-11 … 2026-11: quote volume (sl. 7), taker buy quote (sl. 10). `.CHECKSUM` ověřen.
- Spot `.../<SYM>/1m/` jen měsíce, kdy je symbol v PIT top-20 (okno 22:56–23:59 UTC dne D−1). `.CHECKSUM` ověřen.
- USDT-M `data/futures/um/monthly/klines/<P>/1d/`: S3 listing měsíců + první a poslední měsíční zip ⇒ první/poslední den perpu.
- Časové razítko > 10^14 ⇒ µs → ms. Fail closed: nesedící CHECKSUM ⇒ výjimka.
- ZIP není důkaz tehdejší dostupnosti (živě by byl REST v 00:00) — omezení, ne předmět kroku 0.

## 2. PIT univerzum (denně, formační okamžik D 00:00 UTC, D = 2020-01-01 … 2026-11-30)
- Spot symbol `<BASE>USDT`, mimo stablecoiny/fiat (`STABLE_BASES` v `audit.py`), s perpem `P ∈ {BASE, 1000BASE, 1000000BASE, 1MBASE}+USDT`.
- Perp dostupný v D ⇔ měsíc D je v listingu P a první den P ≤ D ≤ poslední den P (mezery uvnitř měsíce ignorovány — omezení).
- Obrat = Σ quote volume spot 1d za D−30 … D−1; způsobilý jen s 30 přítomnými denními svíčkami. Top-20 sestupně (remíza: symbol).
  Zaniklé symboly jsou v listingu (survivorship OK).

## 3. Příznaky na člena (posledních 60 uzavřených minut = 23:00–23:59 dne D−1)
- Platný ⇔ všech 60 svíček, quote > 0, 0 ≤ tb ≤ quote·(1+1e−9). x = (2·tb − q)/q. Skóre `cadence(x)`.
- Σx (nevážený součet x) a čistý tok nf = (2·Σtb − Σq)/Σq (vážený objemem).
- TF5 = (1/5)·Σ_{k=1..5}(tbq/qv − 0,5) ze spot 1d D−5 … D−1 (proxy skóre XS_TAKER_FLOW `c022bb2`, tam z perp 1h; zde spot — omezení).
- Posun fáze s = 1…4 min: totéž okno posunuté o s min dříve (popisně).

## 4. Denní pozorování a remízy
- Den platný ⇔ univerzum má 20 členů, všech 20 platných (jinak bez obchodu) a **není remíza na hranici**: v řazení skóre
  sestupně |c₅ − c₆| ≤ 1e−12 nebo |c₁₅ − c₁₆| ≤ 1e−12 ⇒ bez obchodu. Legs: top-5 long, bottom-5 short.

## 5. Statistiky
- Rozdělení skóre (kvantily, podíl přesných nul), podíl úplných dní, podíl remíz, počet dní s univerzem < 20.
- Průřezová Spearman ρ za každý platný den: (cadence, Σx), (cadence, nf), (cadence, TF5; jen když TF5 má všech 20); průměr přes dny.
- **N_eff** (zvlášť vývoj / holdout): r(s,D) = průřezové pořadí skóre normované na [−1, 1] v platném dni. ρ̄_k = Pearson přes
  všechny páry (r(s,D), r(s,D+k)) s oběma dny platnými v segmentu, k = 1…10. K* = poslední k před prvním ρ̄_k ≤ 0.
  N_eff = N_platných / (1 + 2·Σ_{k≤K*} ρ̄_k) (nikdy víc než N_platných). Nohy se nepočítají jako nezávislé.
- Persistence noh: Jaccard long-setu a short-setu mezi po sobě jdoucími platnými dny (popisně).
- Posun fáze: průměrná Spearman ρ(cadence₀, cadence_s) a překryv noh (popisně).
- **Split:** kalendář 2020-01-01 … 2026-11-30 (2 526 dní); holdout = posledních round(0,2·2 526) = 505 dní (od 2025-07-14), vývoj = zbytek.

## 6. Brána (bez ladění, jediné vyhodnocení)
GO na zmrazení protokolu backtestu ⇔ N_eff vývoj ≥ 300 **a** N_eff holdout ≥ 75 **a** |ρ̄(cadence, Σx)| < 0,5 **a**
|ρ̄(cadence, nf)| < 0,5 **a** |ρ̄(cadence, TF5)| < 0,5 (průměry přes všechny platné dny). Jinak **NO-GO** bez ladění a bez variant.
Large_trade_followthrough nelze z klines změřit ⇒ zůstává otevřeným bodem P4 pro protokol (ne pro tuto bránu).

## 7. Reprodukovatelnost
`run/panel.csv.gz` (D, symbol, platnost, cadence, Σx, nf, TF5, cadence_s1…s4) ⇒ `audit.py recount` nezávisle (čistý Python,
jiná cesta než `analyze`) přepočte N_platných, ρ̄, N_eff a bránu a porovná s `run/step0.json` (tolerance 1e−9).
