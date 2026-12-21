# Forward PAPER XS_INTRADAY_SEASONALITY_4H — stav (automaticky)

**Prototyp pro sběr dat, NE ověřená strategie** (historický test PR #127 = NO-GO na G0). Výhradně PAPER, virtuální kapitál 10,000 USD.

- Období: 2026-12-18 … 2026-12-20 (3 dní, 18 4h bloků, aktivních 18)
- Hrubý výnos: +6.44 bp/blok (NW t +0.64); náklady ×1: 17.81 bp/blok
- Čistý výsledek ×1 / ×2 / ×3: -2.07 % / -5.17 % / -8.18 %
- Max. propad ×1: 2.90 %; benchmark long top-30: +2.88 % (max. propad 1.14 %)
- Kontrola: nezávislý přepočet z ledgeru max. rel. odchylka 1.84e-16; chybějící nohy 0
- Data: Binance Vision USDT-M 1h, 1319 zipů ověřených CHECKSUM (SHA-256 v `data_source.json`), pool 60 symbolů zmrazen ex ante.

Interpretace: ziskovost se z několika týdnů neprokáže; sleduje se hlavně, zda hrubá hrana zůstává kladná a v jakém poměru k nákladům.
