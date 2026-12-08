# Audit LIQUIDITY HUNTER V2 (issue #100) — 2026-12-08 19:05 UTC, autopilot běh #195

Režim: read-only (DB `xrp-bot-db`, kód `v8-fly-layer-test` @ `bca38a2`). Žádný zápis do produkce, žádný reset, žádné ladění. N +0 (žádná nová testovaná varianta).

## Zdroje
- `liquidity_v2_state` (id=1): balance 9 617,82, count 53, wins 14, activated_at 1793971102774 (= epoch 2026-11-06, `a1b9497`, reset na žádost vlastníka s archivací), peak 10 094,35, max_drawdown_pct 5,33 (vč. otevřených pozic), pozice žádná, risk_guard `DRAWDOWN_THROTTLE x0.5`.
- `liquidity_v2_trades`: 75 řádků = 22 před epochou (10-23 – 11-06) + 53 v epoše; 53 = `state.trades` 1:1.
- Kód: `liquidity_local.py` beze změny od `e64c6c4` (2026-11-09, zapojení Risk Guard); `liquidity_hunter.signal_from_closed_candles` a `paper_stop_policy` beze změny od 10-23 / 10-13. V epoše tedy jediná změna = Risk Guard (11-09), parametry FEE 0,05 %, SLIP 0,02 %, RISK 0,5 %, RR 2.
- Data: `trades.csv` (53 obchodů, z DB), `results.json` (přepočet), `raw.txt` (surový export dotazu).

## Výsledky epochy (2026-11-07 08:30Z – 2026-12-08 18:00Z, 53 uzavřených obchodů)
| Metrika | Hodnota |
|---|---|
| Net PnL | **−382,18 USDT (−3,82 %)**; balance 9 617,82 = state ✓ |
| Přepočet PnL z entry/exit/qty/fee | max. odchylka 0,00 ✓ |
| Win rate | 14/53 = **26,4 %** |
| Průměrný zisk / ztráta | +41,53 / −24,71 ⇒ payoff **1,68** (nominálně 2,0) |
| Realizovaný break-even WR | **37,3 %** (nominálně 33,3 %) |
| Profit factor | **0,60** |
| Expectancy | −7,21 USDT/obchod, t = −1,61 |
| Poplatky / odhad slippage | 181,48 / 72,58 ⇒ náklady 254,06 |
| Hrubě před náklady | **−128,11** (záporné i bez nákladů) |
| Náklady ×2 / ×3 | −636,24 / −890,30 |
| Max DD (uzavřené obchody) | 4,77 % (state vč. otevřených 5,33 %) |
| LONG / SHORT | 24 obch. 5 výher −157,84 / 29 obch. 9 výher −224,34 |
| Před epochou (22 obch.) | 7 výher, −15,09, PF 0,94 |
| Binomický test WR ≤ 14/53 při p = 1/3 | p = 0,18 (neprůkazné) |

Benchmark: XRP v okně 1,18 → 0,79 (≈ −33 %); strategie obousměrná, překonání ztrátového B&H nic nedokazuje (RESEARCH_FRAMEWORK).

## Chyba implementace, nebo absence edge?
Implementace je **konzistentní** (PnL, poplatky, balance i počet sedí na cent; signál jen z uzavřených svíček, bez look-ahead). Záporný je už **hrubý výsledek před náklady** ⇒ hlavní příčina = **absence prokázané výhody**, ne účetní chyba. Nalezené odchylky od zamýšleného chování (nemění znaménko, ale zhoršují/zkreslují):
1. **Ztráty ≈ 1,19 R místo 1,0 R.** Průměrná ztráta 24,71 vs. medián referenčního R z TP obchodů 20,06. Příčiny: (a) SL se kontroluje na 5s pollované ceně a plní se za pozorovanou cenu (gap; největší ztráta −58,51 ≈ 2,9 R při 11-25), (b) pokud je v prostředí `PAPER_STOP_DISTANCE_MULTIPLIER` > 1 (max. 1,15), stop je rozšířen bez změny TP ⇒ ztráta 1,15 R. Hodnotu env proměnné jsem záměrně nečetl (výpis by vrátil i tajné hodnoty) — **ověří vlastník/ChatGPT**.
2. **Skutečné riziko ≈ 0,2 %, ne 0,5 %.** Limit nominálu 35 % zůstatku (`qty=min(..., balance*.35/entry)`) váže téměř vždy (průměrný nominál 3 424 USDT); dashboard ukazuje `risk_pct=.5`. Náklady (≈ 4,8 USDT/obchod) tak tvoří ≈ 24 % R.
3. **„50 obchodů, WR 22 %“ na screenshotu** odpovídá pravděpodobně oknu `trades[:50]` (snapshot vrací max. 50 obchodů), skutečný počet v té době 52. Zůstatek 9 577,40 sedí (9 577,40 + 40,43 posledního TP = 9 617,83). Kosmetické, neověřeno ve frontendu.

## Závěr a doporučení
- **Bez prokázané výhody.** Pozorovaná čistá expectancy je záporná (PF 0,60, hrubě −128), statisticky však neprůkazná (t −1,61; 53 obchodů). Na stejných 53 obchodech **nic neladit** (stop, RR, filtry) — byl by to in-sample fitting.
- **Doporučení: STOP nových vstupů** Hunter V2 (zachovat historii, žádný reset), protože ani hrubý výsledek nenaznačuje edge a strategie nemá předregistrovanou hypotézu. Pozastavení = změna produkce + deploy ⇒ jen po výslovném SCHVÁLENO vlastníka a **ne před koncem deploy freeze (2026-12-15 00:00Z)**. Peníze ani riziko nehrozí (PAPER), čekání do 12-15 nic nestojí.
- Bezpečná alternativa: ponechat běžet beze změny jako zmrazený forward test s předem stanoveným kritériem ukončení (např. po 100 obchodech v epoše STOP, pokud net expectancy ≤ 0 nebo PF < 1,1).
- Izolovaná oprava (SL na intrabar high/low místo pollu, jasné riziko %) má smysl **jen** jako nová předregistrovaná hypotéza s nezávislou historickou validací (OOS, náklady ×1–×3, DSR), ne jako záplata živého bota.
