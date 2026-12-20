# MEME_HUNTER_V1 — krok 0c (rezervy AMM po přechodu z bonding curve, jen datový audit) — FROZEN

Stav: **FROZEN 2026-12-19 ~08:25 UTC před jakýmkoli síťovým dotazem kroku 0c.** Výhradně PAPER výzkum, autopilot běh #258 (Claude).
Navazuje na krok 0b (PROTOCOL_STEP0B `e008797` + DODATEK 1 `ab8057f`, RESULTS `669f692`, PR #140) = **BLOCKER_HISTORY_0B**:
cenová cesta 24 h z veřejného RPC jde (complete 1,00), rozpočet stačí (779 tokenů/6 h), ale `reserve_frac` 0,673 < 0,80 — rezervy
chybí v koších po přechodu tokenu z bonding curve pump.fun na AMM (token `7Z4mw7wU…` 52/52 košů jen záložní cenou, další 2 tokeny
po 1 koši). Krok 0c = varianta „dekódovat AMM“ z RESULTS 0b / dialogu 0587 (kolo 3/3). Proč teď bez odpovědi ChatGPT: rozhodnutí
vlastníka 2026-12-13 bod 1 (oponentura asynchronní, neblokuje krok 0 ani zmrazení protokolu v izolované větvi) a bod 3 (každý běh
posune hlavní stopu); připomínky ChatGPT/Dot se zapracují do dalšího kroku. **Žádný výnos, P&L ani simulace obchodu**; žádná
peněženka, klíč, účet ani placené API. N (DSR) +0, průběžně 478.

## 0. Otázka kroku 0c
Lze z veřejného Solana RPC bez klíče získat **rezervy x·y=k i po přechodu tokenu na AMM** (PumpSwap nebo jiný pool proti WSOL)
tak, aby (A) na **novém** vzorku launchů bez survivorship platilo complete ≥ 0,80 a rezervy ≥ 0,80, a (B) koše, které v kroku 0b
měly jen záložní cenu (právě „vítězové“ po přechodu), měly rezervy v ≥ 0,80 případů?

## 1. Zdroj (pevný)
Jen `https://api.mainnet-beta.solana.com` (JSON-RPC): `getSlot`, `getBlockTime`, `getBlock`, `getSignaturesForAddress`,
`getTransaction` (`encoding: json`, `maxSupportedTransactionVersion: 1`, `commitment: finalized`). Tempo ≥ 0,25 s mezi dotazy,
HTTP 429 ⇒ čekání 10/20 s, nejvýš 3 pokusy; každá chyba se zapíše. Žádné GT/DexScreener.

## 2. Vzorky (pevné)
- **Vrstva A (nový vzorek, bez survivorship):** metoda kroku 0 (`step0.py` @ `725b69c`): náhodné sloty z okna [T−40 d, T−32 d]
  (T = čas běhu), **seed 20261219** (krok 0 měl 20261218), nejvýš 1 200 slotů, cíl **100 launchů** pump.fun (instrukce Create/CreateV2),
  v pořadí slotů. Mints, které už byly ve vzorku 0b (`launches.csv` SHA-256 `9af792f8…a0ef5ffc`), se přeskočí (vzorek musí být nový).
  Počet launchů a doba výčtu se zapíší; rychlost výčtu `launch_per_6h_A` = launchů / blok · 6 h / (s / blok) z tohoto běhu.
- **Vrstva B (známé selhání 0b, inženýrská kontrola dekodéru, ne výkonnostní vzorek):** všechny tokeny z `run/tokens.csv` kroku 0b
  @ `669f692` s `n_fallback > 0`: `7opzvr9x…pump`, `HpMUxY9h…pump`, `7Z4mw7wU…pump` (3 tokeny, t_create z téhož souboru).
  Vrstva B se do brány complete/rezervy vrstvy A **nezapočítává**.

## 3. Postup na token (pevné pořadí; shodné s 0b + DODATEK 1 kromě bodu 4 a2)
1. Okno W = [t_create, t_create + 86 400 s), 96 košů po 15 min.
2. Výčet podpisů `getSignaturesForAddress(mint, limit 1000)` dozadu, nejvýš 40 stran; `covered` jako v 0b §2.2; `err ≠ null` vyřadit.
3. V každém koši podpisy od nejnovějšího; první **oceněná** transakce, nejvýš 20 `getTransaction` na koš; koš `NO_TRADE`
   (žádný podpis není obchod) se do `n_bucket` nepočítá, `UNRESOLVED` (strop / chyba RPC) je díra.
4. Ocenění transakce, v tomto pořadí:
   - (a) **událost pump.fun `TradeEvent`** s rezervami bonding curve — beze změny z 0b (`PRICED_EVENT`).
   - (a2) **NOVĚ: rezervy AMM z post-zůstatků poolu** (`PRICED_AMM`): v `meta.postTokenBalances` najdi vlastníky O ≠ plátce poplatku
     (accountKeys[0]), kteří v téže transakci drží **současně** účet s mintem tokenu (zůstatek > 0) **a** účet WSOL
     (`So11111111111111111111111111111111111111112`, zůstatek > 0), a jejichž zůstatek tokenu nebo WSOL se v transakci změnil
     (pre ≠ post). Z kandidátů se vezme ten s největším zůstatkem tokenu. Rezervy = (WSOL raw, token raw) **po** transakci,
     cena = (WSOL/1e9)/(token/10^decimals). Zapíše se, zda transakce obsahuje program PumpSwap
     `pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA` (v accountKeys nebo loadedAddresses) — jen popisně (`amm_pumpswap`).
     Pozn.: jde o skutečné rezervy poolu (u PumpSwap konstantní součin nad rezervami vaultů); u jiných typů poolů (CLMM, DAMM)
     je to jen aproximace — zapisuje se jako výhrada.
   - (b) **záložní cena bez rezerv** — beze změny z 0b (`PRICED_FALLBACK`).
5. Kontrola věrohodnosti (a2): u každé transakce oceněné (a2), kde existuje i záložní cena (b), se zapíše |ln(cena_a2 / cena_b)|.

## 4. Metriky a rozhodovací pravidlo (pevné před daty)
- Vrstva A: COMPLETE ⇔ `covered` a (`n_bucket = 0` nebo PRICED / `n_bucket` ≥ 0,95).
  `complete_frac_A` = COMPLETE / počet launchů A (jmenovatel všechny launchy A včetně chyb).
  `reserve_frac_A` = Σ (EVENT + AMM) / Σ PRICED přes COMPLETE tokeny A.
- `post_frac` = Σ AMM / Σ (AMM + FALLBACK) přes **A ∪ B** (podíl rezerv v koších mimo bonding curve), jmenovatel `post_den`.
- `tokens_per_6h_A` = 21 600 / (průměr `sec`/token A + 21 600 / `launch_per_6h_A`).
- `sanity_med` = medián |ln(cena_a2/cena_b)| přes A ∪ B, `sanity_n` = počet porovnání.
- **PASS_0C** ⇔ RPC dostupné **a** počet launchů A ≥ 80 **a** `complete_frac_A ≥ 0,80` **a** `reserve_frac_A ≥ 0,80`
  **a** `post_den ≥ 20` **a** `post_frac ≥ 0,80` **a** `tokens_per_6h_A ≥ 300` **a** (`sanity_n < 10` nebo `sanity_med ≤ 0,10`)
  ⇒ smí se psát a **samostatně zmrazit** výkonnostní protokol MEME_HUNTER_V1 na historických datech (survivorship-free vzorek
  z náhodných bloků, plnění x·y=k z rezerv, práh likvidity ≥ 100× pozice, veto rizik jen z transakce Create, chronologický holdout,
  náklady ×1/×2/×3, DSR s N průběžně). Ani PASS_0C neznamená hranu.
- **INCONCLUSIVE_0C** ⇔ RPC dostupné, všechny ostatní brány splněny, ale `post_den < 20` (málo košů po přechodu k posouzení).
- **BLOCKER_HISTORY_0C** ⇔ RPC dostupné a některá brána nesplněna (mimo případ INCONCLUSIVE) ⇒ historická cesta uzavřena
  definitivně (kolo 3/3), zbývá jen prospektivní sběr (cron z main ⇒ rozhodnutí vlastníka po oponentuře). Další krok 0d se nepíše.
- **BLOCKER_ACCESS** ⇔ ≥ 50 % tokenů A s chybou RPC nebo výběr vzorku A selže.
- Zapisované výhrady (verdikt nemění): rozdělení AMM košů podle `amm_pumpswap`, počet tokenů A s ≥ 1 košem AMM/FALLBACK
  (podíl „graduated“), medián `n_sig_W`, strop 40 stran, tokeny bez obchodu.

## 5. Co krok 0c NEDĚLÁ
Žádné výnosy, P&L, simulace vstupů/výstupů, ladění prahů ani varianty; opakovaný běh jen při doložené vadě runneru jako DODATEK
s pravidlem §4 beze změny (verdikt opakovaného běhu je konečný). Žádná změna Renderu / produkce / main. Výstup: `run/step0c.json`,
`run/tokens.csv`, `run/launches_A.csv`, `RESULTS.md`.
