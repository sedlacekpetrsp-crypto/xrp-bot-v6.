# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-18 (1 dní, 6 4h bloků, aktivních 6)
- Hrubý výnos: +31.36 bp/blok (NW t +2.40); náklady ×1: 18.45 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: +0.74 % / -0.37 % / -1.47 %
- Max. propad ×1: 0.00 %; benchmark long top-30: +2.88 % (max. propad 0.00 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 1.80e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1199 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
