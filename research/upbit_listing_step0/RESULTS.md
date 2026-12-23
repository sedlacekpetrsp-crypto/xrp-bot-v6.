# UPBIT_KRW_LISTING_SHOCK — krok 0: VÝSLEDEK = **NO-GO / BLOCKER_ACCESS** (PAPER, N +0)

- Protokol FROZEN `efaebf8` (před daty) → RUN_REQUEST `1a40280` → Actions **51415138189** success (testy 10/10, `sha256sum -c` OK)
  → výsledek `b28bf7d` (`run/step0.json`, `run/sources.json.gz`, `run/events.csv`, `run/checks.csv`); nezávislý recount **MATCH**.
- U1 `api-manager.upbit.com/api/v1/announcements?…category=trade` z GitHub Actions **HTTP 403 Forbidden**; záloha U2
  `…/api/v1/notices` **HTTP 404**. ⇒ 0 oznámení, PIT výčet událostí (vč. delistovaných mincí) nelze sestavit.
- Pro kontext (nepoužito pro bránu, §1 U3/U4 jen kontrola úplnosti): `api.upbit.com/v1/market/all` HTTP 200 (308 dnešních KRW trhů),
  denní svíčky dostupné pro všech 308. Výčet jen z dnešních trhů = survivorship (delistované mince chybí) ⇒ protokolem ex ante vyloučeno.
- **Brána §5: první selhání = `BLOCKER_ACCESS` ⇒ NO-GO, STOP bez variant** (žádný Bithumb, Wayback, jiný filtr ani výčet ze svíček).
  Žádné ceny po události, žádné výnosy; N +0 (485).
- Znovuotevření jen s nezávislým bezplatným PIT zdrojem oznámení Upbitu dostupným z Actions (nová doložená informace).
