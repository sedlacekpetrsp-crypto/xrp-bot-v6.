# XS_KOREAN_PREMIUM_1D — krok 0: VÝSLEDEK = **NO-GO / BLOCKER_SURVIVORSHIP** (PAPER, N +0)

- Protokol + kód FROZEN `eb4d3731` (před daty) → run 51888274200 **INVALID_RUN** (technický pád `UnicodeEncodeError` na ne-ASCII
  bázi, žádný výstup bran) → DODATEK 1 `2f3024e1` (jen ASCII báze) → RUN_REQUEST `fde7a3a1` → Actions **51890941749** success
  (testy 10/10, `sha256sum -c` OK) → výstup `3fe13bfc`; nezávislý recount z CSV **MATCH**.
- **A1 ✔** `market/all` HTTP 200, 308 KRW trhů. Kandidátů (Binance spot USDT báze vč. delistovaných) 719; Upbit svíčky vrátil
  **jen pro 208 dnes listovaných** trhů. Všech 511 ostatních kódů KRW-<báze> = **HTTP 404**.
- **D2 ✘ S_del = 0** (< 5): API Upbitu historii delistovaných KRW trhů nevrací ⇒ výčet univerza z dnešních trhů = survivorship
  bias (mince delistované Upbitem — typicky po pádu — v panelu chybí). Dle protokolu první selhání rozhoduje ⇒ **BLOCKER_SURVIVORSHIP,
  STOP bez variant** (žádný Bithumb, Wayback ani doplnění ručním seznamem).
- Pro úplnost (nerozhoduje): D3 ✔ mismatch 1,45 % (3 153 / 217 972 mince-dní); P1 ✔ N_eff 1 772 / 699; P5 ✔ průměr ρ(x, r1)
  −0,140, ρ(x, r5) −0,089. Binance archivy 7 265, 0 neshod `.CHECKSUM`. Žádné budoucí výnosy ani PnL se nečetly.
- Znovuotevření jen s nezávislým bezplatným PIT zdrojem historie delistovaných KRW trhů dostupným z Actions (nová doložená
  informace). N +0 (490). Bez merge/deploy/LIVE.
