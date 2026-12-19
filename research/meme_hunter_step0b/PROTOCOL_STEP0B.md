# MEME_HUNTER_V1 — krok 0b (rekonstrukce ceny a rezerv z transakcí, jen datový audit) — FROZEN

Stav: **FROZEN 2026-12-19 ~03:20 UTC před jakýmkoli síťovým dotazem kroku 0b.** Výhradně PAPER výzkum, autopilot běh #257 (Claude).
Navazuje na krok 0 (PROTOCOL_STEP0 `725b69c`, RESULTS `a828050`, PR #139) = BLOCKER_HISTORY: vzorek launchů bez survivorship
z náhodných bloků JDE (50 launchů, ≈ 1 252 / 6 h), ale bezplatné agregátory nemají cenovou cestu mrtvých tokenů
(GT OHLCV 24 h jen 0,38, DexScreener 0/50). Krok 0b = cesta (2) z dialogu 0586 (Q128b'). Proč teď a ne až po odpovědi
ChatGPT: rozhodnutí vlastníka 2026-12-13 bod 1 (oponentura asynchronní, neblokuje krok 0 ani zmrazení protokolu v izolované
větvi); připomínky ChatGPT/Dot se zapracují do dalšího kroku. Krok 0b **nepočítá žádný výnos ani P&L**, nepoužívá peněženku,
klíč, účet ani placené API. N (DSR) +0, průběžně 478.

## 0. Otázka kroku 0b
Lze pro **týž vzorek 50 launchů z kroku 0** (soubor `research/meme_hunter_step0/run/launches.csv` @ `a828050`, vybraný z náhodných
bloků bez ohledu na pozdější osud tokenu) zrekonstruovat **z veřejného Solana RPC bez klíče** cenovou cestu prvních 24 h
v rozlišení 15 min **včetně virtuálních rezerv** (nutné pro plnění x·y=k ve výkonnostním protokolu) a v rozpočtu, který
umožní výkonnostní vzorek N ≥ 300 tokenů v jedné 6h úloze Actions?

## 1. Zdroj (pevný)
Jen `https://api.mainnet-beta.solana.com` (JSON-RPC): `getSignaturesForAddress`, `getTransaction`
(`encoding: json`, `maxSupportedTransactionVersion: 1`, `commitment: finalized`). Tempo ≥ 0,25 s mezi dotazy, HTTP 429 ⇒
čekání 10/20 s, nejvýš 3 pokusy; každá chyba se zapíše. Žádné GT/DexScreener (ty krok 0 vyloučil).

## 2. Postup na token (pevné pořadí)
1. `t_create` = `block_time` řádku launches.csv; okno W = [t_create, t_create + 86 400 s).
2. **Výčet podpisů:** `getSignaturesForAddress(mint, limit 1000)` od nejnovějšího dozadu (`before` = poslední podpis stránky),
   nejvýš **40 stran**. `covered` = True, pokud stránkování dosáhlo podpisu s `blockTime ≤ t_create` nebo vrátilo stránku < 1000
   (začátek historie adresy). Podpisy s `err ≠ null` se vyřadí.
3. **Výběr transakcí:** W se rozdělí na 96 košů po 15 min; z každého koše s ≥ 1 podpisem v W se vezme **poslední** podpis koše
   (nejvyšší `blockTime`, při shodě první v pořadí odpovědi RPC). Navíc nejstarší podpis v W (vytvoření). ⇒ ≤ 97 `getTransaction`/token.
4. **Cena z transakce:**
   - (a) **událost s rezervami** — Anchor událost `TradeEvent` programu pump.fun (`6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P`),
     diskriminátor = `sha256("event:TradeEvent")[:8]`, hledaná v řádcích `Program data: <base64>` logu **i** v datech vnitřních
     instrukcí (emit_cpi, prefix `sha256("anchor:event")[:8]`, base58). Layout: mint(32) sol_amount u64 token_amount u64 is_buy u8
     user(32) timestamp i64 virtual_sol_reserves u64 virtual_token_reserves u64 (další pole se ignorují). Událost platí jen při
     shodě `mint`. Cena = (virtual_sol / 1e9) / (virtual_token / 1e6) SOL za token; rezervy = (virtual_sol, virtual_token).
     Při více událostech v tx se bere poslední.
   - (b) **záložní cena bez rezerv** — jen když (a) chybí (typicky po přechodu na AMM): změna SOL plátce poplatku (lamporty
     + poplatek, + změna WSOL `So11111111111111111111111111111111111111112` téhož vlastníka) / změna zůstatku tokenu `mint`
     téhož vlastníka; platí jen při nenulových změnách opačného znaménka. Označí se `fallback`.
   - jinak koš **nepřiřazen**.
5. Metriky na token: `covered`, `n_sig_W`, `n_bucket`, `n_priced`, `n_event`, `n_fallback`, `calls`, `sec`.
   Token je **COMPLETE** ⇔ `covered` **a** (`n_bucket = 0` nebo `n_priced / n_bucket ≥ 0,95`).
   (`n_bucket = 0` při covered = token bez úspěšné transakce v W kromě nulové aktivity — platná informace „mrtvý“, ne díra.)

## 3. Rozhodovací pravidlo (pevné před daty)
- `complete_frac` = počet COMPLETE / 50 (jmenovatel = všech 50 launchů, i ty s chybou).
- `reserve_frac` = Σ `n_event` / Σ `n_priced` přes COMPLETE tokeny (podíl ocenění s rezervami pro x·y=k).
- `tokens_per_6h` = 21 600 / (průměr `sec`/token + 21 600 / 1 252,1) — rozpočet výčtu z kroku 0 (iii-c) + rekonstrukce.
- **PASS_0B** ⇔ RPC dostupné **a** `complete_frac ≥ 0,80` **a** `reserve_frac ≥ 0,80` **a** `tokens_per_6h ≥ 300`
  ⇒ smí se psát (a samostatně zmrazit) výkonnostní protokol MEME_HUNTER_V1 na historických datech (survivorship-free vzorek
  z náhodných bloků, plnění x·y=k z rezerv, práh likvidity ≥ 100× pozice, veto rizik jen z transakce Create, holdout).
- **BLOCKER_HISTORY_0B** ⇔ RPC dostupné, ale některá brána nesplněna ⇒ historická cesta uzavřena; jediná zbývající možnost
  = prospektivní sběr (cron jen z main ⇒ rozhodnutí vlastníka po oponentuře).
- **BLOCKER_ACCESS** ⇔ `getSignaturesForAddress` nebo `getTransaction` z Actions nefunguje (≥ 50 % tokenů s chybou RPC).
- Zapisované výhrady (verdikt nemění): podíl COMPLETE tokenů s `n_fallback > 0` (přechod na AMM), medián `n_sig_W`, počet
  tokenů, které narazily na strop 40 stran, kompatibilita událostí napříč verzemi programu.

## 4. Co krok 0b NEDĚLÁ
Žádné výnosy, P&L, simulace vstupů/výstupů, ladění prahů ani varianty; žádný opakovaný běh kvůli výsledku (jen při doložené vadě
runneru, jako DODATEK s pravidlem §3 beze změny). Žádná změna Renderu / produkce / main. Výstup: `run/step0b.json`,
`run/tokens.csv`, `RESULTS.md`.

## DODATEK 1 (2026-12-19 ~03:35 UTC, po běhu 50435670068) — vada definice koše, §3 (brány) BEZE ZMĚNY
Běh 50435670068 (`run/step0b.json`): RPC OK (0 chyb), `covered` 50/50, strop stran 0×, `reserve_frac` 0,966, `tokens_per_6h` 822, ale
`complete_frac` 0,46 ⇒ dle §3 **BLOCKER_HISTORY_0B** (zapsáno jako fakt tohoto běhu). Rozbor `run/tokens.csv`: nepřiřazené koše jsou
z velké části koše, jejichž **poslední podpis není obchod** (převod tokenu, zavření účtu, samotné `Create` bez dev-buy — např. 9 tokenů
s jediným podpisem = Create bez obchodu). §2 krok 3 bral slepě poslední podpis koše a §2 krok 5 počítal koš bez obchodu jako díru v datech,
přestože v koši bez obchodu se cena (rezervy bonding curve) nemění — není co rekonstruovat. Měřicí vada definice, ne nedostupnost dat
(obdoba DODATKU 2 kroku 0). ⇒ běh 50435670068 se pro `complete_frac` označí **INVALID_RUN (vada definice)**; ostatní metriky zůstávají fakty.

Oprava (pevná před opakovaným během, bez znalosti jeho výsledku):
- §2 krok 3/4: v každém koši se prochází podpisy od nejnovějšího ke staršímu a vezme se **první oceněná** transakce (událost (a), jinak
  záloha (b)), nejvýš **20 `getTransaction` na koš**.
- Klasifikace koše: `PRICED` (nalezena), `NO_TRADE` (prošly se všechny podpisy koše a žádný není obchod ⇒ cena beze změny, koš se
  **nepočítá** do `n_bucket`), `UNRESOLVED` (strop 20 vyčerpán bez obchodu nebo chyba RPC ⇒ **díra**, počítá se).
- `n_bucket` = PRICED + UNRESOLVED; COMPLETE ⇔ `covered` a (`n_bucket = 0` nebo PRICED / `n_bucket` ≥ 0,95) — beze změny.
- Brány §3 (0,80 / 0,80 / 300), vzorek (týchž 50 launchů, SHA-256 launches.csv `9af792f8…`), zdroj a tempo **beze změny**.
  `tokens_per_6h` se počítá ze skutečné doby opakovaného běhu (víc dotazů ⇒ přísnější). Verdikt opakovaného běhu je konečný;
  další opakování jen při nové doložené vadě runneru.
