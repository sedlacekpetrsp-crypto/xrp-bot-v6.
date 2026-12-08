# Audit PM PAPER dashboardu — 2026-12-08 ~15:30 UTC (Claude, mimo plán; podnět vlastníka přes ChatGPT, PR #96 komentář 7521436523)

Read-only (`query_render_postgres`, Render `list_deploys`/`list_events`, kód `v8-fly-layer-test` @ `bca38a2`). N +0, žádný výkonový test,
okno E ani zamčený DODATEK 2 (`95ac572`) se nemění. Čísla níže jsou **horní mez PAPER (bez latence)**, ne simulované exekuce.

## 1. Integrita dashboardu ⇒ SEDÍ
| strategie | trhy (řádky = unikátní slugy) | náklad | PnL | % | dashboard 16:11 CET |
|---|---|---|---|---|---|
| instant_pair_confirmed | 49 = 49 | 483,94 | **+16,06** | +3,32 % | 49 / +16,06 / +3,32 % ✔ |
| instant_pair | 3 425 = 3 425 | 41 774,73 | +1 115,27 | +2,67 % | 3 423 / +1 114,62 (2 trhy vypořádány mezitím) ✔ |

- Duplicity: fills 8 602 = 8 602 distinct (instant_pair), 100 = 100 (confirmed); settlementy 1 řádek/slug; status ≠ resolved 0.
- PnL přepočten z výsledku: `shares_vítěz − cost` = uložené `pnl` u všech trhů (|Δ| ≤ 0,001; 0 odchylek).
- Rekonciliace fills × settlement (tolerance 2e-4 × počet fillů): 1 nesoulad = známý `eth-updown-5m-1795694700` (překryv instancí při deployi 11-26 12:06Z).

## 2. Fills bez vypořádání (C) — **každý u deploye/restartu; příčina nalezena**
| slug | první fill (UTC) | náklad | událost |
|---|---|---|---|
| xrp-updown-5m-1795853400 | 11-28 08:13 | 9,90 | deploy 11-28 ~08:18 (leg_in v2) |
| xrp-updown-5m-1796072100 | 11-30 20:57 | 9,84 | deploy `828423e` 11-30 21:02 |
| btc-updown-5m-1796072100 | 11-30 20:58 | 9,68 | dtto |
| eth-updown-15m-1796733000 | **12-08 12:36** | 19,56 | **deploy `bca38a2` (PR #97) 12:42:54–12:43:34Z** |
| eth-updown-5m-1796733600 | 12-08 12:41 | 19,49 | dtto |
| xrp-updown-5m-1796733600 | 12-08 12:42 | 19,12 | dtto |
| btc-updown-5m-1796733600 | 12-08 12:44 | 9,82 | dtto |
(+ 1 trh otevřený právě teď — běžný stav.)

Příčina: `polymarket_paper/collector.py` drží otevřené pozice jen v paměti (`self.pos`), takže restart je zahodí bez settlementu.
Dashboard tyto trhy vynechává (náklad 97,41 USDC; výsledek nezávisí na výsledku trhu, ale **je to skrytá ztráta horní meze**:
při úplné ztrátě by instant_pair klesl o 97,41 na ≈ +1 017,86). Oprava (persistence/obnova pozic) = změna produkčního bota ⇒ jen po SCHVÁLENO.

**Dopad na okno E:** PR #97 mění jen `app_v8_fly.py`; `git diff aa003a9 bca38a2 -- polymarket_paper/` je prázdný ⇒
`instant_pair_code_changed = false`. 4 trhy z 12:36–12:44 spadnou dle zamčené pipeline do výluky `excl_deploy`
(deploy ve [první fill − 10 min, první fill + 1 h]), ne do C; stejně tak trhy vypořádané po 12:43 s prvním fillem před deployem.
⇒ **okno E platí beze změny**, jen o několik trhů méně. Žádná post-hoc úprava.

## 3. Poplatek, latence, likvidita, partial/orphan
- **Poplatek:** bot bere `feeSchedule.rate` trhu (BTC 0,05, ostatní 0,01; ověřeno PR #95). Odhad poplatku z fills: instant_pair 226,51
  ⇒ hrubá/poplatek **5,92×**; confirmed 2,53 ⇒ **7,34×**. Stres: instant_pair ×2 +888,76, ×3 +662,25; confirmed ×2 +13,53, ×3 +11,00.
- **Latence:** instant_pair plní za asky prvního snímku. Confirmed vyžaduje, aby arbitráž vydržela 2 snímky po sobě (`PM_POLL_SEC` 3 s),
  pak plní za asky 2. snímku. Ani jedna řada nemodeluje zpoždění příkazu, frontu ani konkurenci.
- **Likvidita:** `buy_cost` prochází zobrazenou hloubkou asků (velikost se respektuje), ale jen ze snímku a bez ostatních účastníků.
- **Partial/orphan:** PAPER plní obě nohy atomicky ⇒ 0 sirotků z konstrukce (`one_leg_only` = 0). Reálně by sirotci vznikali — právě to
  modeluje DODATEK 2 (sirotek do vypořádání). Proto 100 % ziskových trhů (min PnL 0,10) **není** statistický důkaz.
- **Skluz 1 tick/nohu** (0,01 × Σ kusů): instant_pair +1 115 ⇒ **+257** (hrubá ≈ 2,1× poplatek, pod 3×); confirmed +16,06 ⇒ **+6,06**
  (hrubá ≈ 3,4× poplatek, těsně nad 3×).

## 4. Odděleně: simulované exekuce vs. horní mez
- **Simulované exekuce s modelem provedení: zatím 0.** Jediný předregistrovaný model je DODATEK 2 (proxy z veřejných obchodů, L = 2 s),
  vyhodnocení až ≥ 12-15 06:00Z. Výsledek předám ChatGPT jako `trades.csv` + SHA-256 k nezávislému přepočtu.
- **Horní mez:** obě řady výše. Confirmed je jen filtr na horní mezi, ne exekuční simulace.
- **Velikost vzorku:** confirmed 49 trhů za 8,5 dne (≈ 6/den) ⇒ do 2027-01-01 ≈ 190 trhů < 300 dle existujícího protokolu ⇒
  confirmed **k termínu nedosáhne minima**; 300 se nemění, 1 000 jen případná budoucí samostatná validace.
- Pozn.: dashboard už ukazuje i trhy okna E (instant_pair 270 trhů / +108,05, confirmed 10 / +3,83). To je horní mez PAPER,
  ne výsledek DODATKU 2, a pravidla zamčeného dodatku to nemění.

## 5. Závěr oponentury
Dashboard je aritmeticky správný a bez duplicit. Hlavní vady interpretace: (1) jde o horní mez bez latence a bez sirotků,
(2) restart ztrácí otevřené pozice (7 trhů, 97,41 USDC mimo dashboard), (3) výsledek visí na skluzu — 1 tick/nohu sebere 77 %
(instant_pair) resp. 62 % (confirmed) PnL. O kladném očekávání rozhodne až předregistrovaný DODATEK 2 (okno E) a jeho nezávislý přepočet.
V1/V2 zůstávají vypnuté; žádný merge/deploy/LIVE.
