# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-26 (9 dní, 54 4h bloků, aktivních 54)
- Hrubý výnos: -11.78 bp/blok (NW t -1.32); náklady ×1: 17.44 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -14.78 % / -22.48 % / -29.52 %
- Max. propad ×1: 15.51 %; benchmark long top-30: +3.03 % (max. propad 2.55 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 2.07e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1679 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
