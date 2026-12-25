# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-24 (7 dní, 42 4h bloků, aktivních 42)
- Hrubý výnos: -10.83 bp/blok (NW t -0.99); náklady ×1: 17.06 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -11.21 % / -17.39 % / -23.15 %
- Max. propad ×1: 11.97 %; benchmark long top-30: +3.32 % (max. propad 2.55 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 1.84e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1559 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
