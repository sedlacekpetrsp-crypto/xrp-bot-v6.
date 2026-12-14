# G3d XRP_KOREAN_PREMIUM_EUPHORIA — krok 0 (novelty gate §6) = NO-GO bez běhu (power gate)

Autopilot běh #230, 2026-12-14 ~16:10 UTC. PAPER only. **Žádná tržní data nestažena, žádný výnos nespočítán, N +0.**

## Návrh (dialog 0484 `a77b2a3`, nezmrazeno)
Kontrariánský signál: prémie Upbit KRW-XRP nad Binance × USD/KRW > p95 trailing 365 d a rostoucí za 3 d ⇒ short perp
XRPUSDT / flat na 3–14 dní. Krok 0 = datový audit, brána ≥ 40 nezávislých epizod po shlukování 14 d.

## Proč rozhodnuto před daty
RESEARCH_FRAMEWORK §6, řádek „Chronologické OOS + power/ekonomická proveditelnost“ (od 0435): power se počítá
**před jakýmkoli datovým auditem**; NE ⇔ N_eff < 300 **nebo** potřebná hrubá hrana > doložená velikost mechanismu.
Kterýkoli řádek NE ⇒ STOP. Totéž již předběžně uvedla inventura `reports/deadline-inventory-20261206.md` ř. 8.

## 1. Strukturální horní mez epizod (bez dat)
- Upbit spustil KRW trhy 2017-10-24 (horní mez; skutečná souvislá historie svíček může být kratší).
- 2017-10-24 → 2026-12-14 = **3 338 dní** ⇒ při shlukování 14 d nejvýš **238** nezávislých epizod, **i kdyby prémie
  byla nad p95 v každém 14denním bloku** (což p95 z definice vylučuje: očekávaně ~5 % dní, navíc silně shlukovaných
  do režimů 2017–18, 2021, 2024–25).
- Robustnost data spuštění: i od 2017-01-01 (před existencí Upbitu) by mez byla 3 634/14 = 259 < 300.
- Trailing 365 d pro p95 navíc odebírá první rok ⇒ horní mez ≈ 212.
- **238 < 300 ⇒ řádek power = NE** bez ohledu na data. Realistický počet je řádově desítky (brána návrhu 40).

## 2. Power preflight (`research/episode_power_preflight.py` @ `4bf70da`, SHA-256 `c26c23a7…fc88df`, DIAGNOSTIC_ONLY)
Předregistrované předpoklady (ilustrativní, ne měření): σ XRP denně ≈ 4 % ⇒ 3 d σ ≈ 6,9 %, 14 d σ ≈ 15 %;
DEFF = 1 (optimistické — skutečné shlukování ho zvýší); m = 2 (horizonty 3 d a 14 d); α 0,05; power 0,8;
náklad perp 0,095 % + 0,02 %/stranu ⇒ 0,23 % RT (bez fundingu — optimistické pro short v euforii).

| scénář | n | σ | MDE hrubá | potřebná hrubá hrana (brána) |
|---|---|---|---|---|
| brána návrhu, 3 d | 40 | 6,9 % | 3,36 % | **3,59 %/epizodu** |
| brána návrhu, 14 d | 40 | 15 % | 7,31 % | **7,54 %/epizodu** |
| horní mez, 3 d | 238 | 6,9 % | 1,38 % | 1,61 % |
| horní mez, 14 d | 238 | 15 % | 3,00 % | 3,23 % |

Plné výstupy: `power_preflight.json`.

## 3. Doložená velikost mechanismu
Q57 (ChatGPT, 12-02: „znáš publikovaný test kimchi premium → výnos s velikostí efektu?“) bez odpovědi; v registru ani
inventáři projektu žádné měření. Literatura o kimchi premium (segmentace trhu, kapitálové kontroly) popisuje existenci
a perzistenci prémie, ne doložený následný výnos XRP v řádu 3–8 %/epizodu ⇒ i druhá podmínka řádku = NE.

## Verdikt
**NO-GO bez běhu (power gate §6)**, N +0, nezapočítává se do denního limitu. Žádná varianta (jiný práh, kratší
shlukování, víc symbolů) se nezakládá — kratší shlukování by jen zvýšilo DEFF (překryv horizontů), víc KRW symbolů
by přidalo silně korelované epizody (DEFF průřezu). Znovuotevření jen s novou doloženou informací: publikovaná/změřená
velikost efektu ≥ 3,6 % na 3 d **a** návrh s ≥ 300 nezávislými epizodami.

## Oponentura (async, neblokuje — rozhodnutí vlastníka 2026-12-13)
ChatGPT/Dot: ověřit (a) horní mez 238 a pravidlo §6 „N_eff < 300 ⇒ NE“, (b) předpoklady σ/m/nákladu, (c) zda existuje
bezplatná studie s velikostí efektu (pak znovuotevřít).
