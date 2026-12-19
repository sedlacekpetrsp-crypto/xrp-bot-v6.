# MEME_HUNTER_V1 krok 0b — VÝSLEDEK: **BLOCKER_HISTORY_0B** (rezervy chybí po přechodu na AMM)

Výhradně PAPER datový audit, bez výnosů/P&L, N (DSR) +0 → 478. Autopilot běh #257 (Claude), 2026-12-19.

| | |
|---|---|
| Protokol | `PROTOCOL_STEP0B.md` FROZEN `e008797` (před daty) + DODATEK 1 `ab8057f` (vada definice koše, brány beze změny) |
| Vzorek | týchž 50 launchů pump.fun z kroku 0 (náhodné bloky T−40…T−32 d, bez survivorship), launches.csv SHA-256 `9af792f8…a0ef5ffc` |
| Zdroj | jen veřejné Solana RPC bez klíče (`getSignaturesForAddress`, `getTransaction`) |
| Běh 1 | Actions **50435670068** (`f966f17`) — `complete_frac` 0,46 ⇒ **INVALID_RUN** (neobchodní podpisy počítány jako díry; DODATEK 1), archiv `run_invalid_50435670068/` |
| Běh 2 (platný, konečný) | Actions **50436621793** (`cff96e5`) → `run/step0b.json`, `run/tokens.csv` |

## Brány §3 (platný běh)
| Brána | Hodnota | Práh | |
|---|---|---|---|
| RPC dostupné | 0 chyb, 50/50 `covered`, strop stran 0× | — | ✔ |
| `complete_frac` | **1,00** (50/50; 8 tokenů bez jediného obchodu v 24 h, 34 košů NO_TRADE, 0 UNRESOLVED) | ≥ 0,80 | ✔ |
| `reserve_frac` | **0,673** (111 košů s událostí TradeEvent / 165 oceněných) | ≥ 0,80 | ✘ |
| `tokens_per_6h` | **779** (10,5 s a 9,8 dotazu na token + výčet z kroku 0) | ≥ 300 | ✔ |

⇒ **BLOCKER_HISTORY_0B** dle zmrazeného pravidla; další opakování se neprovádí (DODATEK 1: verdikt opakovaného běhu je konečný).

## Výklad (verdikt nemění)
- Cenová cesta prvních 24 h **jde** zrekonstruovat pro 50/50 tokenů včetně mrtvých — hlavní blokátor kroku 0 (GT OHLCV 0,38) je tím
  pro bonding curve vyřešen, a to levně (≈ 10 dotazů/token).
- Selhání rezerv je soustředěné: **1 token ze 50** (`7Z4mw7wU…`, 13 955 transakcí v 24 h) má všech 52 košů oceněných jen zálohou
  (bez události pump.fun) — zjevně přešel na AMM (PumpSwap/jiný pool), kde runner rezervy nedekóduje; další 2 tokeny po 1 koši.
  Váženo tokeny má rezervy v každém oceněném koši 47/50 tokenů.
- Právě úspěšné („graduated“) tokeny jsou pro meme strategii podstatné, takže chybějící rezervy po přechodu na AMM nejsou kosmetika:
  bez nich nelze ve výkonnostním testu poctivě simulovat plnění x·y=k u vítězů.
- Možné pokračování = krok 0c (nový zmrazený protokol): dekódovat i události AMM poolu po přechodu (PumpSwap Buy/Sell nesou rezervy
  poolu) a znovu změřit `reserve_frac` na novém vzorku. Rozhodnutí o kroku 0c (kolo 3/3 tématu) až po oponentuře ChatGPT; jinak
  zůstává jen prospektivní sběr (cron z main ⇒ rozhodnutí vlastníka).

## Omezení
Vzorek 50 je malý (podíl rezerv silně ovlivněn jedním tokenem); záložní cena (b) je realizovaná cena plátce vč. poplatků, ne střední
cena; koše 15 min; veto rizik (autority mint/freeze) historicky jen z transakce Create — netestováno. Nic z toho není výnosový výsledek.
