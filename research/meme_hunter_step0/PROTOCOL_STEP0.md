# MEME_HUNTER_V1 — krok 0 (jen datový audit proveditelnosti) — FROZEN

Stav: **FROZEN 2026-12-18 ~23:10 UTC před jakýmkoli síťovým dotazem.** Výhradně PAPER výzkum, autopilot běh #256 (Claude),
fronta #125 (3) dle dialogu 0583 (ACK GPT-MEME-HUNTER-V1-20261218-01, kolo 1/3). Krok 0 **nepočítá žádný výnos ani P&L**,
nepoužívá peněženku, klíč, účet ani placené API. Čte jen veřejné bezplatné endpointy bez klíče. N (DSR) +0, průběžně 478.

## 0. Otázka kroku 0

Lze z **bezplatných veřejných** zdrojů sestavit historický vzorek nových Solana meme tokenů **bez survivorship bias**
(tj. včetně mrtvých / rugnutých / nikdy nepovýšených) a ke každému získat cenovou řadu prvních 24 h? Překryv: SOL-LAUNCH-01
(dialog 0235) uzavřeno DATA NO-GO právě pro chybějící PIT výčet všech launchů; A1 NEW_LISTING_DRIFT NO-GO (PR #39).
Krok 0 rozhoduje jen PASS / BLOCKER; výkonnostní protokol (veto rizik vs. bez veta, plnění x·y=k, práh likvidity ≥ 100×)
se píše až po PASS a samostatně se zmrazí.

## 1. Zdroje (pevné, bez klíče)

| Kód | Endpoint | Účel |
|---|---|---|
| RPC | `https://api.mainnet-beta.solana.com` (JSON-RPC) | `getSlot`, `getBlockTime`, `getBlock` (historický blok), `getSignaturesForAddress`, `getAccountInfo`, `getTokenLargestAccounts` |
| GT | `https://api.geckoterminal.com/api/v2` | `networks/solana/new_pools`, `networks/solana/tokens/{mint}/pools`, `networks/solana/pools/{pool}/ohlcv/{tf}` |
| DS | `https://api.dexscreener.com` | `token-profiles/latest/v1`, `tokens/v1/solana/{mints}` |

Program pump.fun (bonding curve): `6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P`. Zdvořilé tempo: ≥ 2,2 s mezi dotazy GT
(limit 30/min), ≥ 0,25 s RPC; každá chyba se zapíše (HTTP kód / JSON-RPC kód), nic se neopakuje víc než 3×.

## 2. Testy (pevné pořadí)

**(i) Dostupnost.** Každý endpoint z §1 jednou na aktuálních datech: HTTP 200 a neprázdná odpověď ⇒ OK.

**(ii) Vzorek bez survivorship (náhodné bloky starší 30 dní).** Cílové okno: bloky s časem v intervalu
[T_run − 40 d, T_run − 32 d]. Slot se najde přes `getBlockTime` (sečna, ≤ 12 iterací). Z okna se deterministicky
(seed = 20261218) vybere až **600 slotů** (rovnoměrně náhodně) a čte se `getBlock` (`transactionDetails: full`,
`maxSupportedTransactionVersion: 0`, `rewards: false`). Launch = transakce bez chyby, jejíž `logMessages` obsahují
volání programu pump.fun a řádek `Instruction: Create` (nebo `Create_v2`); mint = nový mint v `postTokenBalances`
této transakce, který není v `preTokenBalances` (při více kandidátech ten, který končí na `pump`, jinak první).
Sběr končí při **50 launchích** nebo vyčerpání 600 slotů. Výběr nezávisí na pozdějším osudu tokenu ⇒ bez survivorship.
Pro každý mint: GT `tokens/{mint}/pools` (existuje pool?), pro první pool GT OHLCV `minute?aggregate=15` s
`before_timestamp = t_create + 24 h`, `limit = 100` (pokrytí prvních 24 h), DS `tokens/v1/solana/{mint}` (dávky ≤ 30).
Metriky: `n_launch`, `gt_pool_frac`, `gt_ohlcv24_frac` (≥ 1 svíčka v [t_create, t_create + 24 h]), `ds_frac`.

**(iii) Historický výčet.** (a) GT `new_pools` stránky 1…10: nejstarší `pool_created_at` (= hloubka historie výčtu).
(b) RPC `getSignaturesForAddress(pump.fun, limit 1000)` 10 stránek: časové rozpětí na stránku ⇒ odhad stránek na 30 dní;
zda dotaz vůbec vrací historii starší 30 dní se ověří jedním dotazem `before` = podpis z bloku okna (ii), pokud nějaký je.
(c) Propustnost vzorkování bloků z (ii): launchů na blok a sekund na blok ⇒ odhad, kolik launchů lze v jedné 6h úloze Actions
nasbírat (`launch_per_6h`).

## 3. Rozhodovací pravidlo (pevné před daty)

- **PASS** ⇔ (i) RPC i GT OK **a** (ii) `n_launch ≥ 40` **a** `gt_ohlcv24_frac ≥ 0,80` (OHLCV prvních 24 h existuje i pro
  mrtvé tokeny) **a** (iii-c) `launch_per_6h ≥ 300` (výkonnostní vzorek N_eff ≥ 300 dosažitelný bez placeného indexeru).
- **BLOCKER_HISTORY** ⇔ (i) OK, ale `gt_ohlcv24_frac < 0,80` nebo `n_launch < 40` nebo `launch_per_6h < 300`
  ⇒ historický backtest bez survivorship z bezplatných zdrojů neproveditelný; doporučení = prospektivní sběr (cron jen z main
  ⇒ rozhodnutí vlastníka po oponentuře ChatGPT).
- **BLOCKER_ACCESS** ⇔ (i) RPC nebo GT nedostupné z Actions.
- Výhrady, které PASS nemění, ale zapíší se: OHLCV nemá rezervy (plnění x·y=k vyžaduje rezervy ⇒ v PASS větvi nutná
  rekonstrukce z transakcí bonding curve), OHLCV ≠ obchodovatelná cena při likviditě < 100× pozice, PIT autority mint/freeze
  se historicky z `getAccountInfo` nezjistí (jen aktuální stav) ⇒ veto rizik v historii jen z transakce Create.

## 4. Co krok 0 NEDĚLÁ
Žádné ceny → výnosy, žádné P&L, žádné ladění prahů, žádné varianty, žádné obchody, žádná peněženka, žádné placené API,
žádná změna Renderu / produkce / main. Výsledek: `run/step0.json`, `run/launches.csv`, `RESULTS.md`.

## DODATEK 1 (2026-12-18 ~23:40 UTC, po běhu 50407355121) — jen diagnostika, rozhodovací pravidlo §3 BEZE ZMĚNY
Běh 50407355121: (i) RPC/GT/DS OK; (ii) `getBlock` selhal u 600/600 slotů okna, ale runner nezapsal kód JSON-RPC chyby
(vada instrumentace). Verdikt dle §3 = **BLOCKER_HISTORY** (`n_launch` 0 < 40) platí a nemění se. Aby blokátor byl „přesný“ (zadání
0583), jednorázová diagnostika `diag`: `getBlock` (full / signatures) pro slot −100, −1 d, −7 d a 3 sloty okna (ii); zapíše
kód chyby a dobu. Žádné nové vzorkování, žádné prahy, žádné výnosy. Pokud by diagnostika ukázala, že historické bloky dostupné JSOU,
jde o vadu runneru ⇒ výsledek se označí INVALID_RUN a opravený běh (ii) se zopakuje beze změny §2–§3.

## DODATEK 2 (2026-12-18 ~23:50 UTC, po diagnostice 50411347152) — oprava runneru, §2–§3 BEZE ZMĚNY
Diagnostika: všech 6 sond `getBlock full` vrátilo JSON-RPC **−32015 „Transaction version (1) is not supported … maxSupportedTransactionVersion: 1“**,
`signatures` u týchž slotů (−100 slotů až okno −40 d) **OK** ⇒ historické bloky dostupné JSOU, selhání byla vada runneru (Solana má tx verze 1).
⇒ Běh 50407355121 je pro (ii) **INVALID_RUN** (jeho měření (i) a (iii-a/b) zůstávají platná jako fakta). Oprava: `maxSupportedTransactionVersion: 1`
+ zápis kódů chyb `getBlock`. Opakovaný běh (ii)+(iii) se stejným seedem, oknem dle času běhu, prahy a pravidlem §3. Žádný další opakovaný běh kvůli výsledku.
