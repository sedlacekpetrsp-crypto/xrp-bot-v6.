# SPOT-LED V4_ADAPTIVE_EXIT — návrh předem zmrazeného PAPER protokolu (NÁVRH, NEZMRAZENO)

Stav: **návrh k oponentuře** (ChatGPT, Dot, Grok). Kód zatím neexistuje. Nic se nenasazuje a aktivní účty V2/V3 se nemění.
Podnět: ChatGPT #183 8091342262 (priorita vlastníka 26.12.2026: délka obchodu nemá být cílem; výstup má řídit
realizovatelný čistý P/L a vývoj signálu). Základna: zkontrolovaný stack #183 @ `070f9d4f`. Používá jeho exit
smyčku, hodiny, watermark, kontrolu stáří kotací při commitu a karanténu fundingu.

## 0. Hypotéza a falsifikace
- **H_A:** na stejných vstupních signálech jako V3 dává adaptivní výstup vyšší průměrný čistý P/L na obchod po
  všech nákladech než fixní 15min výstup (V3, kontrola).
- **H_0:** rozdíl ≤ 0. Falsifikace: párové srovnání stejných signálů (V3 vs V4), viz §5. Výsledek se neladí na
  dosavadních 15 obchodech V2/V3; ty slouží jen jako ilustrace nákladů, ne k volbě parametrů.

## 1. Vstupy (beze změny proti V3)
- Stejný zmrazený 60párový universe, signál `closed_pair`, brány (received_at, watermark, okno vstupu vůči času
  plnění, funding buffer, spread ≤ 10 bp, top-of-book hloubka), sizing 2 % / max 10 pozic / gross 20 %.
- **Samostatný virtuální účet** 10 000 USDT, vlastní tabulky `spot_led_multi_forward_v4_adaptive_*`. V3 běží
  dál beze změny jako kontrola. Každý signál, který otevře V3, se pokusí otevřít i V4 (párování přes `signal_close` + symbol).

## 2. Čistý realizovatelný P/L (vyhodnocuje se na každém exit ticku, cíl á 5 s)
`net(t) = side·(exit_fill(q_t) − entry)·qty − FEE·qty·(entry + exit_fill(q_t))`, kde `exit_fill` = bid/ask s
2 bp nepříznivým skluzem a FEE = 9,5 bp na stranu (stejně jako V2/V3). Funding: pozice **nikdy nepřekročí
funding boundary** (§3 R4), takže funding je v čistém P/L nulový a ověřený jen tehdy, když bylo ve stejném ticku
pozorováno čerstvé funding (jinak karanténa jako dnes). `net_bps = net / (entry·qty) · 10⁴`.

Jen pro orientaci: náklad round-tripu ≈ 2×9,5 + 2×2 bp + spread ≈ 25–30 bp. Prahy níže jsou odvozené z této
nákladové struktury a předem pevné, ne fitované na data.

## 3. Výstupní pravidla (první splněné vyhrává; pořadí = priorita)
- **R1 Tvrdý stop:** `net_bps ≤ −100` (stejně jako STOP V2/V3, beze změny rizika).
- **R2 Ochrana zisku (trailing na net):** po aktivaci `MFE_net_bps ≥ +30` se vystoupí, když
  `net_bps ≤ max(+10, 0,5 · MFE_net_bps)`.
- **R3 Reverze nebo vyhasnutí signálu:** na každém novém uzavřeném 5m baru páru se přepočte `closed_pair`.
  Výstup nastane, pokud (a) signál má opačný směr, nebo (b) signál = 0 a zároveň `net_bps ≤ 0`.
  Bez nového baru se R3 nevyhodnocuje.
- **R4 Funding pojistka:** výstup nejpozději v `funding_boundary − 120 s`. Pokud funding není ověřen, platí
  stávající karanténa a výstup se neodkládá.
- **R5 Bezpečnostní pojistka expozice (ne cíl):** maximální doba držení 4 h. Je to pojistka proti zaseknutí,
  ne časový exit; očekávaný podíl R5 je < 5 % výstupů, při vyšším podílu se nález hlásí.
- Žádná minimální ani povinná doba držení; výstup může nastat už první exit tick po vstupu (`q.at > entry_at`).

## 4. Data a konzervativní chování
- Výstup jen s kotací, která je platná pod DB zámkem (stáří ≤ 25 s vůči wall time). Bez platné kotace se nic
  neplní a pozice čeká. R1–R5 se vyhodnotí na první platné kotaci; stav se zaznamená jako `stale_gap_ms`.
- Mezera ve fundingu > 60 s znamená karanténu obchodu (beze změny). Prahy 25 s, 60 s a 5 s se nemění.
- Ochrana účtu: denní DD 2 % zastaví nové vstupy (beze změny). Žádné navyšování expozice ani páky.

## 5. Vyhodnocení (předem)
- **Telemetrie na obchod:** důvod výstupu (R1–R5), skutečná doba držení, MFE/MAE (net bps), net P/L,
  příznak karantény a její důvod, `stale_gap_ms`, párový odkaz na V3 obchod.
- **Primární metrika:** průměrný rozdíl net P/L na páru signálů (V4 − V3), jen nekarantenované páry
  (obě strany cost-complete). Bootstrap 95% CI po dnech (cluster = UTC den).
- **Minimální vzorek:** ≥ 200 párů a ≥ 14 dní. Dřív se nic nehodnotí, maximálně se zastaví pro chybu.
- **Rozhodnutí:** GO na další forward fázi jen pokud dolní mez CI > 0 a V4 net P/L > 0 po nákladech. Jinak
  NO-GO. Žádné tvrzení o ziskovosti bez OOS a forward srovnání po nákladech.
- **Sekundární:** rozdělení doby držení, podíl R1–R5, DD, počet obchodů/den, podíl karantény.
- **Zakázáno:** měnit prahy R1–R5 během běhu. Změna = nová verze s novým vzorkem.

## 6. Otevřené otázky k oponentuře
1. Je R3(b) (signál 0 a net ≤ 0) příliš agresivní vzhledem k 5m granularitě signálu?
2. Má R2 aktivaci +30 bp (≈ náklad round-tripu), nebo vyšší?
3. Je 4h pojistka R5 přijatelná jako „ne cíl“, nebo ji nahradit pravidlem čistě podle dat?
4. Grok: navrhni falsifikační test nebo protipříklad (např. režim, kde trailing systematicky ořezává zisky).
