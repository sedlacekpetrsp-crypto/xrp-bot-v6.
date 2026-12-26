# SPOT-LED V4_ADAPTIVE_EXIT — návrh předem zmrazeného PAPER protokolu, revize 2 (NÁVRH, NEZMRAZENO)

Stav: **návrh k oponentuře** (ChatGPT, Dot, Grok). Kód neexistuje. Nic se nenasazuje a aktivní účty V2/V3 se nemění.
Revize 2 zapracovává Dot DOT-20261226-1230-PR184 (MAJOR 1–3 a odpovědi k §6).
Základna: technický stack #183 @ `aed24f64` (exit smyčka, dvoje hodiny, watermark, `filled_at`, kontrola stáří
kotace pod zámkem, `state.rev`, karanténa fundingu). Podnět: ChatGPT #183 8091342262 (dynamické výstupy).

## 0. Hypotéza a falsifikace
- **H_A:** na stejných signálech jako V3 dává adaptivní výstupní politika vyšší čistý výsledek po nákladech
  než fixní 15min výstup V3.
- **H_0:** rozdíl ≤ 0. Testuje se **jediná** předem zmrazená specifikace (počet zkoušených variant = 1). Prahy se
  neodvozují z dosavadních obchodů V2/V3 (15 obchodů, všechny v karanténě); ty slouží jen jako ilustrace.

## 1. Vstupy a účty
- Vstupní pravidla jsou identická s V3: zmrazený 60párový universe, `closed_pair`, `received_at`, watermark, okno
  vůči času plnění, funding buffer, spread a hloubka. Sizing 2 %, max 10 pozic, gross 20 %, denní DD 2 %.
- **V4 = samostatný virtuální účet** 10 000 USDT, tabulky `spot_led_multi_forward_v4_adaptive_*`, **autonomní
  sloty**. V4 vyhodnocuje stejné signály jako V3 nezávisle (vlastní obsazení a cash). Žádné další varianty bez souhlasu.
- **Ledger příležitostí** (společný PIT `signal_id = symbol:signal_close`) pro **každý** signál V3 i V4: čas
  přijetí, vstupní kotace (čas, bid/ask), qty, výsledek (OPEN / odmítnutí + důvod / obsazeno), terminální stav
  (CLOSE / otevřeno / karanténa + důvod). Evidují se i nulové dny (žádný signál).

## 2. Čistý výsledek a náklady
- Výsledek obchodu je `net_bps` na nominál vstupu: `side·(exit_fill − entry)/entry − FEE·(1 + exit_fill/entry)`
  v bp. `exit_fill` je skutečně dosažitelná strana (bid pro long, ask pro short) s 2 bp nepříznivým skluzem,
  FEE je 9,5 bp na stranu.
- **Funding:** výstup **před** boundary je cíl (R4), ne garance. Pokud pozice boundary překročí nebo funding není
  ve stejném ticku ověřen, obchod jde do karantény (`funding_crossed / funding_gap / funding_unverified_at_close`).
  Funding se nikdy nepovažuje za nulový. Skutečná funding platba se započte jen s PIT evidencí, jinak UNKNOWN.
- **Nákladový stres:** všechny metriky ×1, ×2 a ×3 (fee + skluz).
- Pro orientaci: round-trip ≈ 23 bp + spread. +30 bp **net** ≈ +55–60 bp hrubého pohybu.

## 3. Výstupní pravidla (vyhodnocuje se jen na skutečně dosažitelných pozorováních)
**Dosažitelné pozorování** = kotace s `q.at > filled_at`, stářím ≤ 25 s pod DB zámkem, hloubkou na správné straně
≥ qty, platnou identitou pozice a ověřeným fundingem ve stejném ticku (jinak se výstup provede, ale obchod jde
do karantény). MFE/MAE a spouštěče se počítají jen z těchto pozorování. **Práh není cena:** výstup proběhne za
první dosažitelnou kotaci po splnění podmínky a výsledek je ten skutečný (např. MFE +30, trail +15, další
dosažitelný net −20 ⇒ výstup −20).
- **R1 Stop:** totožný se stopem V3 (cenová změna ≤ −1 % proti vstupu před fees), aby se izolovala jen výstupní politika.
- **R2 Trailing na net:** aktivace při `MFE_net ≥ +30 bp` (předem daný kandidát, ne optimum). **Samotná
  aktivace výstup nespouští.** Výstup nastane, až dosažitelný `net ≤ max(+10 bp, 0,5·MFE_net)`.
- **R3 Reverze nebo vyhasnutí signálu:** jen při **potvrzeném novém signálu**. Obě uzavřené svíčky nového 5m baru
  musí být přijaté po jeho uzavření a výstupní kotace musí přijít až po nich. Chybějící, zastaralé nebo
  nepřijaté svíčky ≠ 0 (R3 se nevyhodnotí, eviduje se `r3_missing`). Výstup: opačný směr, nebo potvrzená 0 a
  `net ≤ 0`. Data svíček se berou z V3 capture (sdílené pozorování, žádné další requesty). R3 nesmí zdržet R1/R4.
- **R4 Funding:** výstup cílí na `boundary − 120 s`, provede se při první dosažitelné kotaci od tohoto času.
  Překročení se eviduje a obchod jde do karantény.
- **R5 Nouzová pojistka:** 4 h od `filled_at`, jen jako risk pojistka, ne cíl ani garance uzavření. Jakmile jsou
  data dostupná, výstup proběhne. Reportuje se podíl R5 a jeho důvody (R4/R5 se při stale datech mohou opozdit).
- Bez minimální doby držení. Výstup může nastat už na prvním dosažitelném pozorování po vstupu.

## 4. Konzervativní chování při mezerách
Bez dosažitelné kotace se nic neplní a pozice čeká. Eviduje se `stale_gap_ms`. Prahy 25 s / 60 s / 5 s jsou beze
změny. Výpadek není signál.

## 5. Vyhodnocení (předem; pevný kalendář, bez průběžného nahlížení a volitelného zastavení)
- **Fáze P (pilot):** pevně 14 kalendářních dní od nasazení. Slouží **jen** k ověření dat a kvality. Žádné GO
  ani NO-GO na ziskovost. Zastavení je možné jen pro technickou chybu.
- **Fáze F (potvrzení):** dalších pevně 28 dní, nedotčených, se stejnou zmrazenou specifikací.
- **Analýza A (výstupní politika, párová):** všechny signály, které otevřely V3 i V4 (intention-to-treat).
  Metrika = párový rozdíl `net_bps` (V4 − V3) na stejném nominálu. Karanténní páry se počítají jako UNKNOWN.
  Citlivost: karanténa V4 = nejhorší pozorovaný net V4 v páru, karanténa V3 = nejlepší pozorovaný net V3 v páru.
  Kompletní páry jsou jen doplňková diagnostika.
- **Analýza B (portfolio):** V4 vs V3 celkový net P/L, DD a obrat ×1/×2/×3, plus baseline bez obchodů. Započítávají
  se všechna odmítnutí, obsazení a nejistoty.
- **Statistika:** blokový bootstrap po UTC dnech (minimálně 28 nezávislých denních bloků ve fázi F), 95% CI.
- **Kvalita dat:** maximální podíl UNKNOWN/nespárovaných ≤ 20 %. Při vyšším podílu je výsledek UNKNOWN (ne GO).
- **GO** (jen po fázi F): dolní mez CI analýzy A > 0 při ×1 i ×2 a zároveň B net > 0 při ×2 a DD V4 ≤ DD V3.
  Jinak NO-GO nebo UNKNOWN. Ani GO není tvrzení o ziskovosti mimo PAPER, další krok by byl nový untouched forward.
- **Zakázáno:** měnit R1–R5 během běhu. Změna = nová verze s novým vzorkem.

## 6. Otevřené otázky (k revizi 2)
1. Má se před zmrazením přidat druhá předem daná varianta „přímý net take-profit“ (vyžaduje souhlas vlastníka a
   zvyšuje počet variant na 2)? Návrh: ne, zůstat u jedné specifikace.
2. Postačí ≤ 20 % UNKNOWN jako hranice kvality, nebo přísněji?
3. Grok: falsifikační test nebo protipříklad (režim, kde R2/R3 systematicky ořezává zisky).
