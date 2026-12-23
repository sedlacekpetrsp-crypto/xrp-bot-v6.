# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-22 (5 dní, 30 4h bloků, aktivních 30)
- Hrubý výnos: -6.15 bp/blok (NW t -0.61); náklady ×1: 16.99 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -6.82 % / -11.47 % / -15.91 %
- Max. propad ×1: 7.61 %; benchmark long top-30: +2.31 % (max. propad 2.55 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 1.84e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1439 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
