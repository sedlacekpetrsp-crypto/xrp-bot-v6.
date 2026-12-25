# Archiv vyřazených PAPER strategií — 25. 12. 2026

Pokyn vlastníka: nevyhovující boty odstranit z aktivního seznamu 24/7, ale zachovat strategie pro budoucí výzkum. PAPER only. Tento archiv je oddělený od nasazené větve; žádný merge, deploy, LIVE ani zápis do databáze.

## Obnovitelný zdroj

Tato větev vychází přímo ze skutečně nasazeného commitu `a50c71d26341604de462af300773c08f0ceea79e` (Render deploy dep-dckpev6c6qcc73dghug0, live od 21.12.2026 21:18 UTC). Původní zdroj, závislosti a testy z tohoto commitu zůstávají v Git historii. K obnovení výzkumu použít izolovanou větev z tohoto commitu, nikoliv opětovné aktivování v produkční službě.

## Vyřazené strategie

Read-only kontrola Render PostgreSQL 25.12.2026 cca 08:31 UTC. Historické součty evidovaného realizovaného PnL přes všechny epochy; nejsou to nové nezávislé OOS testy. Poplatky znova neodečítat; jednotlivé měny, epochy a účtování se liší a součty nejsou dohromady sčitatelné jako čistá hodnota portfolia.

| Strategie | Obchody | Evidovaný PnL | Kód | Historie v PostgreSQL | Provoz |
|---|---:|---:|---|---|---|
| FLY | 287 | -821.80 | app_v8.py, v8_fly_layer.py, app_v8_fly.py | v8fixed_trades, v8fixed_state, fly_trade_exclusions, fly_accounting_reconciliations | PAUSED |
| FAST | 104 | -413.46 | fast_scalper.py | fast_scalp_trades, fast_scalp_state | PAUSED |
| LEAD-LAG | 8 | -50.44 | lead_lag_scalper.py | leadlag_trades, leadlag_state | PAUSED |
| TV CONSENSUS | 112 | -436.87 | tv_consensus_scalper.py | tv_consensus_trades, tv_consensus_state | PAUSED |
| BLUE WHALE | 10 | -727.70 | app_blue_whale_mirror.py | blue_whale_trades, blue_whale_state | PAUSED |
| BEST-OF | 132 | -390.85 | bestof_bot.py | bestof_trades, bestof_state | PAUSED |
| LIQUIDITY HUNTER V2 (LIQUIDITY-LOCAL; MONITOR je alias) | 93 | -546.62 | liquidity_local.py, liquidity_hunter.py, liquidity_monitor.py | liquidity_v2_trades, liquidity_v2_state, paper_epoch_resets | ARCHIVED (#108 nasazen) |

FLY součet vylučuje tři explicitně vyloučené řádky dle fly_trade_exclusions. Hunter V2 po aktuálním epoch resetu 71 obchodů, balance 9468.47 (z 10000), tedy -531.53; poslední obchod 20.12.2026, fresh cycle 25.12., position=null. Všechny výše uvedené účty při této DB kontrole neobsahovaly otevřené pozice; FLY DB stav je historický, nelze jej vydávat za nový runtime heartbeat. Všechny tabulky zůstávají nedotčeny.

Doplňující archiv Hunter V2: HUNTER_V2_ARCHIVE.md, HUNTER_V2_COMPONENTS.md a PR #108. Nezaměnit Hunter V2 za LH-WHALE: LH-WHALE má v aktuální epoše 2 obchody a +123.23, nedostatečný vzorek, ponechat PAPER. Nepozastavovat celý xrp-fly-whale-24-7. MAX_EFFECT, ELITE, PM, Multi AI Hunter V1, nové výzkumné kandidáty tímto neměnit. Samostatné staré Free Render služby nejsou doložené jako 24/7 a mají nevyjasněné závislosti; nemazat.

## Historie a návrat k výzkumu

Zachovat zdrojový commit, immutable reference a původní DB účty. Nikdy neresetovat ani nepřepisovat obchodní historii. Již existující čtecí endpointy: /fly/status, /fast/status, /leadlag/status, /tv/status, /whale/status, /bestof/status, /liquidity-v2/archive. Status endpointy mohou mít omezené množství historie; úplná historie zůstává v uvedených tabulkách. Nové zkoumání pouze na oddělených datech, po předregistraci hypotézy, realistických nákladech a nezávislé validaci. Toto není návrh nasazení ani tvrzení o ziskovosti.

Zdroj: issue #145, PR #108, uvedený nasazený SHA a read-only SQL 25.12.2026.