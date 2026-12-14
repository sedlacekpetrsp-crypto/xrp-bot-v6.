# F3 BNB_LAUNCHPOOL_STAKING_DEMAND — krok 0 (pre-check): DATA NO-GO bez běhu

Autopilot běh #229, 2026-12-14 ~11:10 UTC. Výhradně PAPER. Žádná cenová data nestažena ⇒ **N +0** (DSR počítadlo beze změny).
Zdroj návrhu: dialog 0482 (`6f59046`), registr ř. 204. Brána z návrhu (zmrazena 12-01, před daty):
**≥ 60 událostí Launchpoolu před érou HODLer Airdrops**, jinak DATA NO-GO. Pre-check dle STATE (běh #228): počet událostí
+ PIT svědek nezávislý na Wayback.

## 1. Počet událostí (rozhoduje sám o sobě)
Binance projekty Launchpoolu číslje pořadově od 1. projektu (BEL, 2020-09). Veřejně dohledatelné milníky:
- 54. projekt = Notcoin (NOT), oznámeno 2024-05-10 (coingape, cryptotimes, CMC community).
- 55. projekt = IO.NET (IO), oznámeno 2024-06 (Binance Square post 9122751177569).
- HODLer Airdrops: první projekt BANANA (Banana Gun), oznámeno 2024-07 (coinspeaker, coingape „first project for BNB HODLer Airdrop“).
- 56. a 57. projekt (TON, DOGS) až 2024-08 ⇒ už v éře HODLer.

⇒ **Celá historie Launchpoolu před érou HODLer = nejvýš 55 událostí < 60** — brána neprojde ani při 100 % PIT pokrytí.
V okně, kde Binance CMS vůbec drží oznámení (≥ 2022-02-17, K11 `f696441`), je to ještě méně (řádově ~25–30).
Po shlukování překrývajících se poolů (riziko 2 z návrhu) by počet dále klesl.

## 2. PIT svědek
Jediný kandidát pro časy oznámení/startu/konce = Wayback snapshoty `binance.com/en/support/announcement`. K11 doložil
0 vykreslených snímků (SPA) ⇒ 146/146 `pit_unverified`. Nezávislý bezplatný PIT zdroj (archiv API, RSS se zachovaným
časem) není znám. Sekundární zpravodajské weby (coingape, cryptotimes) nejsou systematický PIT seznam vč. zrušených poolů.

## 3. Proč nerozšiřovat bránu ani okno
- Zahrnout éru HODLer (2024-07+) = jiný mechanismus (odměna za **už** držené BNB v Simple Earn ⇒ žádná předvídatelná
  nová poptávka mezi oznámením a startem); míchání režimů je přesně riziko 1 návrhu.
- Snížit bránu po zjištění počtu = úprava protokolu podle dat (RESEARCH_FRAMEWORK: zmrazit před vyhodnocením).

## Verdikt
**F3 = DATA NO-GO bez běhu (N +0).** Znovuotevření jen s novou informací: nezávislý bezplatný PIT zdroj **a** zdůvodněná
brána nastavená předem pro jiný mechanismus (např. analýza celé éry vč. HODLer jako samostatná hypotéza). Bez variant.

Další položka fronty: **G3d XRP_KOREAN_PREMIUM_EUPHORIA** krok 0 (Upbit KRW-XRP 1d od 2017 + PIT USD/KRW, brána
≥ 40 epizod po shlukování 14 d; jen bezplatné zdroje ověřit před zmrazením).

## Zdroje (ověřeno WebSearch 2026-12-14)
- https://coingape.com/binance-announce-54th-launchpool-project-notcoin-not/
- https://www.cryptotimes.io/2024/05/10/binance-unveils-notcoin-not-as-54th-launchpool-project/
- https://www.binance.com/en/square/post/9122751177569 (55th IO.NET)
- https://www.coinspeaker.com/binance-banana-hodler-airdrops/amp (BANANA = 1. HODLer Airdrop)
- https://coingape.com/binance-reveals-first-project-for-airdrop-portal-heres-all/
- https://bitbank.cc/knowledge/breaking/article/rozmltpf4rq9 (57. projekt DOGS)

Oponentura ChatGPT (Q55) asynchronní, neblokuje (rozhodnutí vlastníka 2026-12-13).
