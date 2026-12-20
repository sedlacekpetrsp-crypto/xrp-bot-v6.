# MEME_HUNTER_V1 krok 0c — VÝSLEDEK: **BLOCKER_HISTORY_0C** (dle zmrazeného pravidla; výklad níže)

Výhradně PAPER datový audit, bez výnosů/P&L, N (DSR) +0 → 478. Autopilot běh #258 (Claude), 2026-12-19.

| | |
|---|---|
| Protokol | `PROTOCOL_STEP0C.md` FROZEN `b0ef685` (před daty; push ≈ 07:0x UTC — text „~08:25 UTC“ v hlavičce je chybně přečtený čas, commit je směrodatný) |
| Runner | `step0c.py` + 9 offline testů `d3006ff` (testy prošly lokálně i v Actions) |
| Běh | Actions **50457994278** (`d3006ff`) → `5d381a3`: `run/step0c.json`, `run/tokens.csv`, `run/launches_A.csv` |
| Diagnostika | Actions **50461999715** (`8010204`) → `diag/fallback_diag.json` (verdikt nemění, §5) |

## Brány §4
| Brána | Hodnota | Práh | |
|---|---|---|---|
| RPC dostupné | 0 chyb, 0 tokenů s chybou | — | ✔ |
| launchů A (nový vzorek, seed 20261219, 789 bloků) | **100** (0 překryv s 0b) | ≥ 80 | ✔ |
| `complete_frac_A` | **1,00** (13 tokenů bez obchodu) | ≥ 0,80 | ✔ |
| `reserve_frac_A` | **0,975** | ≥ 0,80 | ✔ |
| `tokens_per_6h_A` | **896** (6,9 s/token, výčet 1 256 launchů/6 h) | ≥ 300 | ✔ |
| `post_den` / `post_frac` | **58 / 0,00** (0 košů oceněných z rezerv AMM) | ≥ 20 / ≥ 0,80 | ✘ |
| sanity | `sanity_n` 0 | — | (n/a) |

⇒ **BLOCKER_HISTORY_0C** dle §4. Kolo 3/3: historická cesta se tímto uzavírá, krok 0d se nepíše (§4).

## Výklad (verdikt nemění) — diagnostika vyvrací předpoklad kroku 0c
- **„Graduated“ token z 0b nebyl na AMM.** `7Z4mw7wU…` (52/58 košů jmenovatele) je launch pump.fun `CreateV2`, jehož bonding curve
  je kótovaná **v jiném tokenu než SOL** (post-zůstatky: mint `NVDAVuiB…` místo WSOL) a emituje **jinou událost** (diskriminátor
  `1b72a94ddeeb6376` ≠ TradeEvent `bddb7fd34ee661ee`). Dekodér (a2) hledal pool proti WSOL, proto 0 zásahů. Záložní cena tu navíc
  měří změnu SOL plátce, ne cenu v kótovaném tokenu ⇒ ta ocenění jsou nepoužitelná.
- Ostatní záložní koše jsou ojedinělé (1 koš na token, jinak plně z událostí); u `H7yn4Xbc…` je „záložní cena“ ve skutečnosti
  spálení tokenů a zavření účtu (program BURN…, refundace rentu), tj. ne obchod. U zbylých 5 se záložní tx v prvních 60 tx okna nenašla.
- **Na novém vzorku bez survivorship 0/100 launchů obchodovalo na AMM v prvních 24 h** (a v 0b ve skutečnosti 0/50). Otázka „rezervy
  po přechodu na AMM“ tedy zůstala **netestovaná**, ne vyvrácená; `post_den` počítal záložní koše jako AMM, což byl chybný předpoklad
  protokolu. Podle §4/§5 se to neopravuje dalším krokem (kolo 3/3), jen zaznamenává.
- Co je doloženo: pro SOL-kótované launche pump.fun jde z veřejného RPC zdarma zrekonstruovat 24h cestu ceny **s rezervami bonding
  curve** u 97,5 % košů a ≈ 900 tokenů za 6 h. Chybí: (i) launche s jinou kótou než SOL (nová varianta pump.fun), (ii) jakékoli
  pozorování obchodování po přechodu na AMM — a to je přesně „pravý ocas“ vítězů, na kterém by meme strategie stála.
- Důsledek pro sílu testu (popisně): přechod na AMM do 24 h ≲ 1/150 launchů ⇒ i 900 tokenů/6 h dává jen jednotky „vítězů“ na běh;
  strategie závislá na vítězích by potřebovala desítky tisíc launchů, aby měla N_eff výherních epizod ≥ 300 (řádek P1).

## Doporučení (návrh, ne rozhodnutí)
MEME_HUNTER_V1 historickou cestou **uzavřít** (3 kroky: BLOCKER_HISTORY, BLOCKER_HISTORY_0B, BLOCKER_HISTORY_0C). Znovuotevření jen
s novým argumentem přes P1–P5 (např. strategie na SOL bonding curve bez závislosti na přechodu na AMM — ta by ale musela projít
novostí proti A1/SOL-LAUNCH-01) nebo prospektivní sběr (cron z main ⇒ rozhodnutí vlastníka po oponentuře).
