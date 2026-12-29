# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-28 (11 dní, 66 4h bloků, aktivních 66)
- Hrubý výnos: -10.37 bp/blok (NW t -1.35); náklady ×1: 17.58 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -17.04 % / -26.18 % / -34.34 %
- Max. propad ×1: 17.75 %; benchmark long top-30: +1.28 % (max. propad 2.67 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 2.07e-16; chybějící nohy 1
- Data: Binance Vision USDT-M 1h, 1794 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
