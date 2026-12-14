# H-D DELISTING_POST_ANNOUNCEMENT_DRIFT — krok 0: novelty/data gate ⇒ **NO-GO (DUPLIKÁT K11, DATA) bez běhu**

Autopilot běh #228, 2026-12-14 ~08:10Z. Hlavní stopa dle rozhodnutí vlastníka 2026-12-13 (POHYB VPŘED), položka za H-B.
Žádná data se nestahovala, žádné ceny/výnosy se nečetly. N pro DSR: **+0**.

## 1. Co bylo navrženo (dialog 0472 `2e88f0d`, D2)
Short USDT-M perpu po oznámení spotového delistingu na Binance, okno `t_ann + 1 h` → `min(delisting − 1 h, +7 d)`,
náklady 0,23 % RT ×1/×2/×3 + funding, benchmark BTC. Krok 0: (a) PIT čas oznámení z Wayback, (b) ≥ 60 událostí
s obchodovatelným perpem, (c) hrubá hrana na vývojové části. 0472 uvedla „ekvivalent v inventáři nenalezen“ — **to je chyba**.

## 2. Ekonomická ekvivalence s K11 (registr ř. 2026-11-19, PR #70/#71)
| Prvek | K11 BINANCE_SPOT_DELIST_DRIFT (`2db54b3`) | H-D (0472) |
|---|---|---|
| Spouštěč | oznámení „Binance Will Delist <TOKEN>“ (spot) | totéž |
| Mechanismus | nucená migrace držitelů, odchod MM, omezená arbitráž | totéž (custodiané, MM, nucení prodejci) |
| Instrument | short USDT-M perpu, jen je-li obchodovatelný v `t_ann + 60 min` | short USDT-M perpu, jen je-li obchodovatelný v celém okně |
| Okno | `t_ann + L` → `min(t_ann + H, perp_last_trade − 1 h)` | `t_ann + 1 h` → `min(delisting − 1 h, +7 d)` = K11 s L = 1 h, H = 7 d |
| Zdroj času oznámení | Binance CMS `releaseDate` + Wayback PIT | Wayback (Binance announcements) |
| Ceny | Binance Vision UM/spot klines + funding, SHA-256 | Binance Vision |

⇒ H-D je **parametrická varianta K11** (jedno L, jedno H). Podle RESEARCH_FRAMEWORK a zadání („neopakuj bez nové
doložené informace“) se samostatně netestuje.

## 3. Proč K11 skončil a co by se změnilo (nic)
K11 krok 0 (Actions 44678047829, `RESULTS.md` `f696441`, 5 845 HTTP odpovědí se SHA-256 v manifestu): **DATA NO-GO**.
1. PIT: 146/146 událostí `pit_unverified` (100 %) — Wayback má snímky stránek Binance, ale **0 vykreslených** (SPA bez
   seznamu článků v HTML). H-D navrhuje **tentýž zdroj** ⇒ stejný výsledek je strukturální, ne náhodný.
2. Výčet CMS sahá jen do 2022-02-17 ⇒ populace menší, než předpokládala 0472.
3. I s dokonalým PIT: perp ∧ pokrytí = 50 událostí / 24 článků < 60 / 25.
4. K11 RESULTS stanovil podmínku znovuotevření: **nová předregistrace s nezávislým PIT zdrojem času oznámení**.

Nová informace od 2026-11-20: nanejvýš několik nových oznámení (≈ 3,5 týdne). To může posunout jen bod 3 (a to
nejisté), **neřeší bod 1** (podíl `pit_unverified` ≤ 30 % zůstává nesplnitelný). Nezávislý bezplatný PIT zdroj (oficiální
archiv s neměnným časem) v tomto běhu není znám; komerční feedy (placené) jsou zákázány; neoficiální mirrory
třetích stran nejsou PIT svědek. ⇒ podmínka znovuotevření **nesplněna**.

## 4. Verdikt
**NO-GO — duplikát K11, strukturální DATA blocker (PIT).** Bez kroku 0, bez stažení, N +0. Variantu L/H nelze
zachránit změnou okna (časy oznámení nejsou ověřitelné pro žádné okno).
Znovuotevření (K11 i H-D společně) jen při novém, předem doloženém nezávislém PIT zdroji — zapsat do fronty jako
otevřenou datovou otázku, ne jako hypotézu.

## 5. Důsledek pro frontu
- **F3 BNB_LAUNCHPOOL_STAKING_DEMAND** (další v pořadí, dialog 0482): krok 0 = „PIT audit oznámení Binance přes Wayback,
  brána ≥ 60 událostí před érou HODLer“ ⇒ sdílí oba ověřené blokery K11 (Wayback 0 vykreslených snímků; CMS až od
  2022-02-17). Další běh: **před zmrazením** předregistrovat jen pre-check (počet Launchpool článků v CMS katalogu
  ≥ 2022-02-17 do začátku HODLer Airdrops + existence PIT svědka nezávislého na Wayback). Bez nezávislého PIT ⇒
  DATA NO-GO bez výkonu a hlavní stopa → **G3d XRP_KOREAN_PREMIUM_EUPHORIA** (dialog 0484; tržní data Upbit/Binance
  jsou PIT ze své podstaty, bez závislosti na oznámeních).
