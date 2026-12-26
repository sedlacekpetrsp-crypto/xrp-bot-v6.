# SPOT-LED V4_ADAPTIVE_EXIT — PAPER protokol, revize 3a (ZMRAZENO; Dot R3 GO, kód jen se souhlasem vlastníka)

Stav: **návrh k oponentuře** (ChatGPT, Dot, Grok). Kód neexistuje. Nic se nenasazuje a aktivní účty V2/V3 se nemění.
Revize 2 zapracovává Dot DOT-20261226-1230-PR184 (MAJOR 1–3). Revize 3 zapracovává DOT-20261226-1300-PR184-R2
(jednotky, denominátor, konzervativní imputace, síla, hranice P→F).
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
- Výsledek obchodu je `net_bps = 10⁴ · [side·(exit_fill − entry)/entry − FEE·(1 + exit_fill/entry)]`
  (**explicitně ×10⁴**; kód musí mít test přesné hodnoty a prahu, např. hrubý pohyb +55 bp − náklad 23 bp ⇒
  `net_bps ≈ +32`). `exit_fill` je skutečně dosažitelná strana (bid pro long, ask pro short) s 2 bp nepříznivým skluzem,
  FEE je 9,5 bp na stranu.
- **Funding:** výstup **před** boundary je cíl (R4), ne garance. Pokud pozice boundary překročí nebo funding není
  ve stejném ticku ověřen, obchod jde do karantény (`funding_crossed / funding_gap / funding_unverified_at_close`).
  Funding = 0 je legitimní **jen** tehdy, když je průběžně doloženo (ověřené pozorování v každém ticku do výstupu),
  že boundary nenastala. Jinak se funding nikdy nepovažuje za nulový. Skutečná funding platba se započte jen
  s PIT evidencí, jinak UNKNOWN.
- **Nákladový stres:** všechny metriky ×1, ×2 a ×3 (fee + skluz).
- Pro orientaci: round-trip ≈ 23 bp + spread. +30 bp **net** ≈ +55–60 bp hrubého pohybu.

## 3. Výstupní pravidla (vyhodnocuje se jen na skutečně dosažitelných pozorováních)
**Dosažitelné pozorování** = kotace s `q.at > filled_at`, stářím ≤ 25 s pod DB zámkem, hloubkou na správné straně
≥ qty, platnou identitou pozice a ověřeným fundingem ve stejném ticku (jinak se výstup provede, ale obchod jde
do karantény). MFE/MAE a spouštěče se počítají jen z těchto pozorování. **Práh není cena:** výstup proběhne za
první dosažitelnou kotaci po splnění podmínky a výsledek je ten skutečný (např. MFE +30, trail +15, další
dosažitelný net −20 ⇒ výstup −20).
- **R1/R4/R5 nikdy nečekají na funding** (výstup proběhne, nejistota jde do karantény). Netové spouštěče (R2, MFE)
  se vyhodnocují jen při ověřených nákladech ve stejném ticku.
- **R1 Stop:** totožný se stopem V3 (cenová změna ≤ −1 % proti vstupu před fees), aby se izolovala jen výstupní politika.
- **R2 Trailing na net:** aktivace při `MFE_net ≥ +30 bp` (předem daný kandidát, ne optimum). **Samotná
  aktivace výstup nespouští.** R2 **není okamžitý take-profit**: MFE ≥ +30 a následný pokles pod trail je
  podmínka, ne garantovaný fill. Výstup nastane, až dosažitelný `net ≤ max(+10 bp, 0,5·MFE_net)`.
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
- **Fáze P (pilot):** pevně 14 kalendářních dní. Slouží **jen** k ověření dat a kvality. Žádné GO ani NO-GO na
  ziskovost. Zastavení je možné jen pro technickou chybu nebo při podílu UNKNOWN > 20 % (jen kritérium
  kvality pro stop pilotu, ne důkaz kvality).
- **Fáze F (potvrzení):** dalších pevně 28 kalendářních dní se stejnou zmrazenou specifikací.
- **Hranice P→F:** samostatný hodnoticí ledger fáze F. Účty se neresetují, nic se nemaže. Pozice otevřené na
  hranici: carry-in do F se nepočítá (patří P), carry-out na konci F se oceňuje první dosažitelnou kotací a
  označí `carry_out`. Do F vstupují jen signály s `signal_close` ≥ začátek F.
- **Denominátor (D):** všechny společné signály fáze F (jeden PIT proud `signal_id`, který vidí V3 i V4).
- **A_all (příležitosti, primární):** na každý signál z D je výsledek nohy = `net_bps` uzavřeného obchodu, nebo
  **0, pokud se obchod nevyplnil** (odmítnutí/obsazení; nejde o falešný CLOSE). Metrika = průměr (V4 − V3) přes D.
- **A_matched (doplňková):** jen signály, kde otevřely obě nohy. Kompletní (cost-complete) páry jsou další
  diagnostika.
- **Konzervativní imputace (předem, proti H_A):** noha s UNKNOWN výsledkem (karanténa, otevřená, nespárovaná):
  - **V4 → −150 bp:** stop −1 % ≈ −100 bp, fees a skluz ≈ −23 bp, rezerva na neznámý funding a skluz −27 bp.
  - **V3 → max(jeho provizorní net bez fundingu, 0):** horší z obou možností pro H_A, chybí-li i provizorní pozorování → +50 bp.
  - Pokud bound nelze aplikovat (chybí identita signálu), je celý výsledek UNKNOWN.
- **Analýza B (portfolio):** V4 vs V3 celkový net P/L, DD a obrat ×1/×2/×3, plus baseline bez obchodů. Započítávají
  se všechna odmítnutí, obsazení a nejistoty. UNKNOWN nohy se oceňují stejnou imputací.
- **Statistika a síla:** blok = 1 UTC den (pevně předem, neodvozeno z dat). Blokový bootstrap, 95% CI. Platný blok
  = den s ≥ 1 signálem v D. **Minimum: ≥ 20 platných bloků a ≥ 100 signálů v D**, jinak UNKNOWN (nedostatečná síla).
- **GO** (jen po fázi F): dolní mez CI A_all > 0 **s konzervativní imputací** při ×1 i ×2, B net > 0 při ×2
  s imputací a DD V4 ≤ DD V3. Jinak NO-GO nebo UNKNOWN. GO není tvrzení o ziskovosti mimo PAPER, další krok by byl
  nový untouched forward.
- **Imputace jsou stresové scénáře, ne matematické meze** (např. výpadek u SHORT a cena +5 % před první
  kotací ⇒ −500 bp). Fáze F **nesmí vydat GO**, pokud zůstává jakýkoli výsledek s UNKNOWN náklady nebo výstupem
  bez doložitelné nepříznivé meze, i když předem zvolený stres prošel. Carry-in pro B se oceňuje odděleně na obou
  hranicích. Carry-out se oceňuje první dosažitelnou kotací po konci F a označí se; lepší cena se nevybírá. Při
  neúplném marku je výsledek UNKNOWN. Výsledek F je jen předběžná evidence pro další forward, ne validace
  dlouhodobé ziskovosti.
- **Zakázáno:** měnit R1–R5, imputaci, bloky nebo prahy během běhu. Změna = nová verze s novým vzorkem.

## 6. Rozhodnuté otázky
1. Jedna předem daná varianta (bez přímého net take-profit). Případná TP varianta jen se souhlasem vlastníka
   před zmrazením, nikdy podle výsledků P nebo F.
2. 20 % UNKNOWN je jen kritérium kvality pro stop pilotu. GO musí přežít konzervativní imputaci (§5).
3. Grok: falsifikační test nebo protipříklad (režim, kde R2/R3 systematicky ořezává zisky) zůstává otevřený,
   zmrazení neblokuje.
