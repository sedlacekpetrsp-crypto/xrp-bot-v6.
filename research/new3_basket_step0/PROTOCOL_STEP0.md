# NEW3 C BASKET — krok 0 (datový / power audit) — protokol (**FROZEN 2026-12-22 ~00:30Z, před stažením dat**)

Výhradně PAPER. Hypotéza C ChatGPT GPT-NEW3-20261221-R1 (#125 komentář 7910873447): „Nucený prodej koše … ve společných
prodejních minutách ≥ 15 z ostatních 19 měřit vlastní prodejní tlak. Long vysoké basket, short nízké. Bez epizody vynechat.
Zamítnout při překryvu s prostým obratem ceny, betou nebo tokem bez synchronizace.“ Triáž P1–P5 `6375ba4`: C = fronta za A,
**povinně reziduál po betě**. A skončil NO-GO na G0 (`4088212`, PR #144) ⇒ C je na řadě (STATE běh #272, další krok (a)).
Podle rozhodnutí vlastníka 2026-12-13 „POHYB VPŘED“ oponentura asynchronní, neblokuje PAPER krok 0 v izolované větvi.
**Krok 0 = jen data, síla a překryv. Žádné ceny po vstupu (D 00:00 UTC a později), žádné výnosy strategie, žádné PnL.** N +0 (482).
Data NEstažena a NEprohlížena (shell nemá přístup na binance.vision); stáhne je až Actions po commitu `RUN_REQUEST`.
Skóre = `research/new3/core.basket` (`6375ba4`) beze změny.

## 1. Data a PIT univerzum — beze změny jako krok 0 A (`research/new3_cadence_step0/PROTOCOL_STEP0.md` §1–§2, FROZEN `d95d116`)
- Stejné funkce (`s3_list`, `fetch_zip` s ověřením `.CHECKSUM`, `universe`, `tf5`, `segment`) importované z `audit.py` A beze změny;
  SHA-256 každého zipu do `run/sources.json.gz`. Top-20 denně D 00:00 UTC, D = 2020-01-01 … 2026-11-30, holdout od 2025-07-14.
- Navíc se ze spot 1d čte **close** (sl. 4) a ze spot 1m **open/close** (sl. 1/4) — pouze pro dny ≤ D−1 (před rozhodnutím).

## 2. Okno a příznaky (posledních 60 uzavřených minut = 23:00–23:59 UTC dne D−1)
- Člen platný ⇔ všech 60 svíček, q > 0, 0 ≤ tb ≤ q·(1+1e−9), open/close > 0. x = (2·tb − q)/q.
- **basket_i = core.basket(x_i, x ostatních 19)** jen když je všech 20 členů platných (jinak „ostatní 19“ neexistují).
- Kontroly překryvu (vše z dat před D 00:00 UTC):
  - **nf** = (2·Σtb − Σq)/Σq za hodinu, **Σx** = nevážený součet x — „tok bez synchronizace“;
  - **TF5** jako krok A (proxy XS_TAKER_FLOW);
  - **beta_p** = cov(r_i, r_m)/var(r_m), denní log výnosy close D−30 … D−1, r_m = průměr ostatních 19 členů téhož dne;
    chybí-li kterýkoli close kteréhokoli člena ⇒ den bez beta_p;
  - **bflow / bresid** (reziduál po betě toku): regrese x_i(t) = a + b·m_i(t) + e(t) přes 60 min, m_i = průměr x ostatních 19;
    bflow = −b·mean_{sell} m_i, bresid = −mean_{sell} e (sell = minuty, kde prodává ≥ 15 z 19 ostatních);
  - **ret1h** = ln(close 23:59 / open 23:00) dne D−1, **ret1d** = ln(close D−1 / close D−2) — „prostý obrat ceny“.
- nsell = počet prodejních minut člena (popisně, pokrytí).

## 3. Denní stav (jediné pořadí kontrol)
univerzum < 20 ⇒ `univ_lt20`; některý člen neplatný ⇒ `incomplete`; žádný člen nemá epizodu ⇒ `no_episode`;
jen část členů má epizodu (typicky právě 15/20 prodává ⇒ prodávající vidí jen 14 ostatních) ⇒ `partial` (bez obchodu,
popisně kolik a jakého pořadí obratu); remíza na hranici 5/6 nebo 15/16 (|Δ| ≤ 1e−12) ⇒ `tie`; jinak **`valid`**
(plně řaditelný den; nohy top-5 long / bottom-5 short podle basket).

## 4. Statistiky
- Počty dní podle stavu zvlášť vývoj / holdout; kvantily max. počtu prodejních minut v úplných dnech; průměrné nsell ve valid dnech.
- **Pokrytí podle strany (Dot):** průměr nsell, beta_p a nf v long a short noze (valid dny).
- Průřezová Spearman ρ(basket, k) za každý valid den (jen když k má všech 20 hodnot), průměr přes dny, k ∈ {nf, Σx, TF5, beta_p,
  bflow, ret1h, ret1d}; bresid jen popisně.
- **N_eff** stejnou metodou jako A §5 (pořadí basket na [−1, 1], ρ̄_k k = 1…10, useknutí na prvním ρ̄_k ≤ 0), zvlášť vývoj / holdout.
- Jaccard noh den → den, rozdělení basket (popisně).

## 5. Brána (bez ladění, jediné vyhodnocení)
**GO na zmrazení protokolu backtestu** ⇔ N_eff vývoj ≥ 300 **a** N_eff holdout ≥ 75 **a** |ρ̄(basket, k)| < 0,5 pro všech 7
k ∈ {nf, Σx, TF5, beta_p, bflow, ret1h, ret1d}. Jinak **NO-GO** bez ladění, bez variant (např. jiný práh 15/19, částečné dny).
GO není důkaz hrany; backtest pak dostane vlastní PROTOCOL.md (stejná pravidla jako A: perp ×1 vstup ≥ 00:05, 24 h, 23 bp,
skutečný funding, ×1/×2/×3, G0 hrubě ≥ 3× náklad a t ≥ 2, DSR s N 482 + počet variant).

## 6. Reprodukovatelnost
`run/panel.csv.gz` (D, symbol, platnost, nsell, basket, Σx, nf, TF5, beta_p, bflow, bresid, ret1h, ret1d) ⇒ `audit.py recount`
nezávisle (čistý Python) přepočte N_platných, N_eff a ρ̄ a porovná s `run/step0.json` (tolerance 1e−9); neshoda ⇒ job selže.
