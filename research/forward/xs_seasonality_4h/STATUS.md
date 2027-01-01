# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-31 (14 dní, 84 4h bloků, aktivních 84)
- Hrubý výnos: -14.67 bp/blok (NW t -2.36); náklady ×1: 17.40 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -23.85 % / -34.26 % / -43.28 %
- Max. propad ×1: 24.50 %; benchmark long top-30: +0.56 % (max. propad 4.20 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 2.21e-16; chybějící nohy 0
- Neověřené nohy: 0 — nucené uzavření (FORCED) při chybějící svíčce za poslední známou cenu; skutečně dosažitelný fill nedoložen ⇒ čistý P/L není přesný (seznam `summary.json:unverified_forced_fills`, Dot PR #131).
- Povaha výsledku: **rekonstruovaný model z dat dostupných v době přepočtu, ne in-time pozorování**; Binance může denní zipy doplnit později a tím revidovat minulé bloky. Retrospektivně doplněné/změněné soubory celkem: 5 (`revisions.json`).
- Data: Binance Vision USDT-M 1h, 1979 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
