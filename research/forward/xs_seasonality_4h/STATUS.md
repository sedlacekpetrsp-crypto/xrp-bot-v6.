# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-27 (10 dní, 60 4h bloků, aktivních 60)
- Hrubý výnos: -11.65 bp/blok (NW t -1.45); náklady ×1: 17.54 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -16.25 % / -24.66 % / -32.26 %
- Max. propad ×1: 16.96 %; benchmark long top-30: +2.03 % (max. propad 2.55 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 2.07e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1739 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
