# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-21 (4 dní, 24 4h bloků, aktivních 24)
- Hrubý výnos: -1.83 bp/blok (NW t -0.18); náklady ×1: 17.26 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -4.55 % / -8.44 % / -12.19 %
- Max. propad ×1: 5.36 %; benchmark long top-30: +1.28 % (max. propad 2.67 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 1.84e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1379 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
