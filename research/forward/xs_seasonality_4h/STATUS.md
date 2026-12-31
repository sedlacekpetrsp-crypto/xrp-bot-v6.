# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-29 (12 dní, 72 4h bloků, aktivních 72)
- Hrubý výnos: -13.32 bp/blok (NW t -1.93); náklady ×1: 17.43 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -20.07 % / -29.55 % / -37.94 %
- Max. propad ×1: 20.75 %; benchmark long top-30: -0.43 % (max. propad 4.31 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 2.21e-16; chybějící nohy 0
- Neověřené nohy: 0 — nucené uzavření (FORCED) při chybějící svíčce za poslední známou cenu; skutečně dosažitelný fill nedoložen ⇒ čistý P/L není přesný (seznam `summary.json:unverified_forced_fills`, Dot PR #131).
- Data: Binance Vision USDT-M 1h, 1859 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
