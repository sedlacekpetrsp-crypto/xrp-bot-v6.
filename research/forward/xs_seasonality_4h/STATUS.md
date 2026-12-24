# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-23 (6 dní, 36 4h bloků, aktivních 36)
- Hrubý výnos: -1.33 bp/blok (NW t -0.14); náklady ×1: 16.92 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -6.49 % / -12.05 % / -17.29 %
- Max. propad ×1: 7.50 %; benchmark long top-30: +2.01 % (max. propad 2.55 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 1.84e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1499 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
