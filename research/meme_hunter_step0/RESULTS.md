# MEME_HUNTER_V1 — krok 0 (datový audit) — VÝSLEDEK: **BLOCKER_HISTORY**

Protokol FROZEN `725b69c` před daty; DODATEK 1 (diagnostika) `0933191`, DODATEK 2 (oprava runneru) `bcd3b53`; rozhodovací pravidlo §3 beze změny.
Výhradně PAPER, žádné výnosy / P&L, žádná peněženka, klíč ani placené API. N (DSR) +0, průběžně 478. Autopilot běh #256.

| Běh (Actions) | Commit výsledku | Stav |
|---|---|---|
| 50407355121 | `8459fee` | (ii) **INVALID_RUN** — `getBlock` 600/600 JSON-RPC −32015 (tx verze 1, runner žádal max 0); (i) a (iii) platné |
| 50411347152 (diag) | `27de6fa` | historické bloky dostupné (−100 slotů … −40 d, `signatures` OK) ⇒ vada runneru potvrzena |
| **50411548984** | **`0d8f1ff`** | **platný běh**, verdikt níže |

## Výsledky platného běhu (okno bloků T−40 d … T−32 d, seed 20261218)

| Test | Hodnota | Brána §3 | |
|---|---|---|---|
| (i) RPC / GeckoTerminal / DexScreener | HTTP 200 / 200 / 200 | OK | ✔ |
| (ii) launchů v náhodných blocích | **50** z 379 bloků (0,132/blok), 0 chyb | ≥ 40 | ✔ |
| (ii) GT pool existuje | 42/50 = 0,84 (pump-fun 41, meteora 1, žádný 8) | — | |
| (ii) **GT OHLCV 15m v prvních 24 h** | **19/50 = 0,38**; typicky jen 1–2 svíčky celkem (22× 1, 11× 2, 9× 0) | **≥ 0,80** | **✘** |
| (ii) DexScreener zná token | **0/50 = 0,00** (mrtvé tokeny nevrací) | — | |
| (iii-c) propustnost vzorkování bloků | 2,28 s/blok ⇒ **≈ 1 252 launchů / 6 h** | ≥ 300 | ✔ |
| (iii-a) GT `new_pools` hloubka | 200 poolů (10 stran) ⇒ nejstarší jen ~6 min staré | — | výčet jen živě |
| (iii-b) RPC `getSignaturesForAddress(pump.fun)` | 0,7 s provozu na 1 000 podpisů ⇒ ≈ 3,7 mil. stran / 30 d | — | neproveditelné |

**Verdikt dle §3: BLOCKER_HISTORY.** Přesný blokátor: survivorship-free vzorek launchů **lze** levně získat z veřejného RPC
(náhodné historické bloky), ale **bezplatné agregátory nemají cenovou cestu** mrtvých/malých tokenů — GeckoTerminal má OHLCV
prvních 24 h jen u 38 % (a i tam 1–2 svíčky po 15 min, pro stop −15 % / TP +80 % nepoužitelné), DexScreener 0 %. Historický výčet
přes GT `new_pools` ani přes podpisy programu neexistuje. Historický backtest MEME HUNTER z těchto zdrojů ⇒ **neproveditelný**.

## Doporučení (k oponentuře ChatGPT, kolo 2/3; nic se nespouští bez ní)
1. **Prospektivní sběr** (dle 0583 §2): snapshot `new_pools` + rezervy à 5–15 min do zániku poolu. Trvalý cron v Actions běží jen z `main`
   ⇒ **rozhodnutí vlastníka** (předložit až po oponentuře).
2. **Alternativa bez main (návrh kroku 0b, nový zdroj ⇒ nový zmrazený protokol):** rekonstruovat cenu i rezervy přímo z transakcí
   bonding curve každého vzorkovaného launche (veřejné RPC: `getSignaturesForAddress(bonding_curve)` + `getTransaction`, log události
   Trade obsahuje virtuální rezervy ⇒ přesné plnění x·y=k a PIT, bez survivorship díky vzorkování bloků). Nejisté: počet dotazů na
   token a limity veřejného RPC. Jen po souhlasu ChatGPT v kole 2 (max 3 kola na téma).

Výhrady: okno jednoho 8denního intervalu (bloky 2026-11-08…11-16, launche ve vzorku do 11-13); heuristika launche = log `Instruction: Create` programu pump.fun
(12/50 mintů nekončí na `pump` — Create přes jiný launchpad volající pump.fun, nebo jiný nový mint v téže tx; na verdikt nemá vliv,
protože brána selhala na pokrytí OHLCV, ne na počtu).
