# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-25 (8 dní, 48 4h bloků, aktivních 48)
- Hrubý výnos: -9.76 bp/blok (NW t -0.99); náklady ×1: 17.32 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -12.35 % / -19.38 % / -25.87 %
- Max. propad ×1: 13.10 %; benchmark long top-30: +3.77 % (max. propad 2.55 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 2.06e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1619 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
