**LOCKED** 2026-12-07T19:04Z — PM-UPDOWN-PAIR — DODATEK 2 (předregistrace zamčena před oknem E; pipeline = PIPELINE_E.sha256 f527b9d1…, ověřeno 9/9 OK, 29 passed)

- Sepsáno: autopilot běh #182, 2026-12-06 ~15:30 UTC (Claude). Stav: **NÁVRH**. Zamčení = samostatný commit měnící jen
  1. řádek tohoto souboru na `**LOCKED**`, nejpozději **2026-12-07 23:00Z, tj. před začátkem okna E** (§3). Po zamčení se
  model, parametry, okno ani kritéria nemění; změna jen novým dodatkem a novým oknem.
- Podklad: ChatGPT 0502 (Q73 SOUHLAS **pouze** s předregistrací modelu zpoždění, bez výkonového běhu); PM-FEE-VERIFY krok 0
  (PR #95: sazby API BTC 0,05 / ostatní 0,01, popisně R jen poplatek ≈ 5,9×, s 1 tick/nohu ≈ 1,24×); DODATEK 1 §3
  (v DB nejsou snímky knihy ⇒ L2 replay nemožný).
- **Bez změny produkce:** produkční PAPER bot `instant_pair` běží dál beze změny; DODATEK 2 jen čte jeho fills/settlements
  (read-only) a veřejnou historii obchodů Polymarketu (GitHub Actions, veřejné GET, bez klíčů). Žádný deploy, merge ani LIVE.
  Schválení vlastníka není potřeba.

## 1. Otázka

Zůstane hrana `instant_pair` kladná a ≥ 3× poplatek, když se plnění nohy uzná jen tehdy, pokud **po zpoždění L** skutečně
existovala likvidita za cenu nohy doložená veřejnými obchody, a nespárovaná noha nese skutečný výsledek trhu?

## 2. Model proveditelnosti (proxy, ne L2 replay)

Pro každou nohu PAPER fillu `f` (slug, side ∈ {UP, DOWN}, ts `t` [s, ms přesnost], shares `q`, cost `c`):

1. **Token:** `clobTokenIds` trhu podle slugu z Gamma API (UP = outcome „Up“, DOWN = „Down“); sazba `r` z `feeSchedule.rate`.
2. **Čistá cena nohy** `p` z `c/q = p + r·p·(1−p)` (kořen v [0, 1]; `r` z bodu 1).
3. **Veřejné obchody** tokenu z `data-api.polymarket.com/v2/trades?condition=…&taker_only=true` (v1 vyřazena, HTTP 410;
   viz `KROK_0B_DODATEK_1.md`; pole `token_id`, `side` = strana takera, `price`, `size`, `timestamp` [s]). Pro nohu se berou jen obchody s `side = BUY` (taker kupoval ⇒ existoval ask) a `price ≤ p + 1e-9`.
4. **Noha je proveditelná při zpoždění L**, právě když součet `size` takových obchodů s `timestamp ∈ [⌊t⌋ + L, ⌊t⌋ + L + W]`
   je **≥ 2·q** (náš příkaz by soutěžil o tutéž likviditu ⇒ požadujeme dvojnásobek). Plnění se pak účtuje za `p`
   (beze změny ceny); nedoložená likvidita = neplnění (konzervativní: absence obchodu ≠ absence askú).
5. **Parametry (pevné):** primární **L = 2 s**, **W = 5 s**; sekundárně jen popisně L ∈ {1, 5} s při stejném W.
6. **Trh (pár):**
   - obě nohy proveditelné ⇒ PnL = `q_UP·1[winner=UP] + q_DN·1[winner=DOWN] − Σ cost_k` (cost s poplatkem `k·r`, k = 1, 2, 3);
   - jen jedna noha ⇒ **sirotek drženy do vypořádání**: PnL = `q·1[winner=side] − cost_k` této nohy (skutečný výsledek
     ze settlementu; strategie drží do konce, nejde o look-ahead);
   - žádná noha ⇒ PnL 0, trh se počítá jako zmeškaný (`n_missed`).
   Více fillů jedné nohy se hodnotí každý zvlášť; noha je proveditelná po fillech. **Upřesnění #184 (před daty E):** fills
   téže strany s |⌊t_j⌋ − ⌊t_i⌋| ≤ W soutěží o tytéž obchody ⇒ požadavek bodu 4 je 2 × součet jejich kusů (`PIPELINE_E.md` §4).
7. **Poplatek ×k:** `cost_k = q·(p + k·r·p·(1−p))`. Kritérium „hrana ≥ 3× poplatek“ ⇔ PnL při k = 3 > 0.

## 3. Data a okno

- **Okno E (nezávislé, OOS):** trhy, jejichž settlement `ts ∈ [2026-12-08 00:00Z, 2026-12-15 00:00Z)` =
  `[1796688000, 1797292800)`; poloviny dělí `1796990400` (12-11 12:00Z). Strategie `instant_pair` (primární);
  `instant_pair_confirmed` jen popisně.
- **Vývojové okno D** = [2026-11-26 12:06Z, 2026-12-03 12:06Z) (už viděné v #164/#180/#181) se smí použít **jen** pro krok 0b
  (datová brána, §4) a popis; nerozhoduje.
- Výluky (předem): (a) trh s prvním fillem před začátkem okna nebo s fills dvou instancí (≥ 1 deploy služby
  `srv-dang770ae00c73em1sm0` dle `list_events` ve [first_fill − 10 min, settlement]); (b) rekonciliace fills × settlement
  s tolerancí **1e-4 na nohu** (zaokrouhlení na 4 místa, poučení z #164); jiný nesoulad ⇒ trh vyřazen a započten do
  `n_recon_bad`; (c) **C** (fills bez settlementu do konce okna + 1 h) ⇒ účtovat jako **úplná ztráta nákladu** (nejhorší případ).
- Integrita běhu: `n_recon_bad / n ≤ 1 %`, C ≤ 1 % trhů, token a sazba nalezeny u ≥ 99 % trhů, historie obchodů kompletní
  (stránkování dosáhlo obchodu staršího než první fill trhu, nebo trh má < limit obchodů) u ≥ 95 % trhů — jinak **INVALID_RUN**
  (žádný verdikt, žádné opakování s jiným filtrem bez nového dodatku).
- Verze: změna kódu `instant_pair` v produkci během okna E ⇒ INVALID_RUN (kontrola commitu `list_deploys` začátek/konec okna).
- Původ dat: dotazy SQL (read-only) + surové JSON odpovědi API v artefaktu Actions se `SHA256SUMS`; hashe do RESULTS.md.

## 4. Krok 0b — datová brána (před oknem E, na vývojovém okně D, bez verdiktu)

Na 40 náhodných trzích okna D (seed 20261206, stratifikace 8 segmentů × 5) ověřit v Actions: `data-api /trades` vrací pro
oba tokeny obchody pokrývající [první fill − 60 s, settlement], pole dle §2.3, stránkování. Brána: ≥ 95 % trhů kompletní.
NO-GO ⇒ DODATEK 2 se nespouští (PM-UPDOWN-PAIR k termínu neprokazatelné). Popis podílu proveditelných noh na D je povolen
(jen popisně, parametry L/W jsou zmrazeny výše a na D se **neladí**).

## 5. Verdikt (okno E, `instant_pair`, L = 2 s, W = 5 s)

**PROŠLO (proxy)** — všechny body:
1. integrita §3 splněna; `n` (trhy po výlukách, aspoň jedna noha proveditelná) **≥ 500**;
2. PnL při k = 1 > 0 v celku i v H1 i v H2;
3. PnL při k = 3 > 0 (≡ hrubá hrana po modelu provedení ≥ 3× poplatek);
4. blokový bootstrap (bloky = UTC hodina vypořádání, 10 000 replik, seed 20261208) — **jednostranná dolní 99% mez**
   PnL (k = 1) > 0 (α = 0,05 / 5 pokusů rodiny PM-UPDOWN: leg_in, leg_in_v2, instant_pair, instant_pair_confirmed, D2).

**NEPROŠLO** — PnL (k = 1) ≤ 0 v celku. **NEPRŮKAZNÉ** — vše ostatní (vč. n < 500).
Popisně (nerozhoduje): L ∈ {1, 5}, k = 2, podíl sirotků, `n_missed`, segmenty aktivum × horizont, drawdown kumulativního PnL
po trzích, expozice (max souběžný náklad).

**Interpretace předem:** proxy je jednostranně konzervativní (nevidí asky, které nikdo nezobchodoval) i optimistická
(neuvažuje frontu před námi nad rámec 2·q a částečné plnění). PROŠLO (proxy) **neznamená** ziskovou strategii — opravňuje jen
návrh forward PAPER s latencí přímo v botu (🔴 vyžaduje SCHVÁLENO vlastníka) a ≥ 60 dní forward dle RESEARCH_FRAMEWORK §3.
NEPROŠLO ⇒ PM-UPDOWN-PAIR k termínu 2027-01-01 neprošlo; žádná další varianta bez nové hypotézy.

**Doplněk interpretace (běh #185, 2026-12-07 ~03:15Z, před zamčením a před daty E; pravidla §2–§5 beze změny):**
proxy modeluje vykonavatele, který po zpoždění L pošle na každou nohu **limit za p** (nehoní cenu). Noha je proveditelná,
jen když takeri po t+L kupovali za ≤ p, tj. typicky když cena té strany mezitím **klesla**; strana, jejíž cena vzrostla, se
nevyplní. Sirotci jsou proto směrově vybraní ve prospěch prohrávající strany (adverzní výběr). Je to věrný rys limitního
vykonavatele s latencí (skutečné riziko nohy), **ne** vada měření — ale znamená to, že výsledek E platí jen pro tento typ
provedení. Vykonavatel, který by druhou nohu dokupoval za vyšší cenu (marketable), proxy nehodnotí; NEPROŠLO tedy
neznamená „hrana neexistuje při žádném provedení“, nýbrž „neprokázána při limitu za p s L = 2 s“. Případná varianta
s honěním ceny = nová hypotéza s vlastním zdůvodněním a předregistrací (ne k termínu 2027-01-01 bez nového okna).
Popisně se v RESULTS.md uvede výhra/prohra sirotků zvlášť (z `legs.csv`, nerozhoduje).

## 6. Harmonogram

| krok | kdy | co |
|---|---|---|
| oponentura ChatGPT | do 12-07 ~20:00Z | MAJOR ⇒ úprava před zamčením; mlčení ≠ souhlas, ale nezdržuje (rozhodnutí vlastníka 12-04) |
| krok 0b | běh 12-07 | Actions fetch 40 trhů okna D, brána §4 |
| pipeline E | běh #184 | `PIPELINE_E.md` + `assemble_d2.py`, `run_e.py`, `e_inputs.sql`, workflow `pm-d2-eval.yml` (zamyká se spolu) |
| zamčení | ≤ 12-07 23:00Z | 1. řádek `**LOCKED**`; `PIPELINE_E.sha256` (SHA-256 všech souborů pipeline vč. workflow a testů) |
| sběr E | 12-08 00:00Z – 12-15 00:00Z | jen běží produkční PAPER (beze změny) |
| výkon | běh ≥ 12-15 06:00Z | SQL read-only + Actions fetch + `eval_d2.py` ⇒ RESULTS.md; nezávislý přepočet z trades.csv |

## 7. Evidence

Pokus N +1 v rodině PM-UPDOWN až při výkonovém běhu (ne návrhem). Vyhodnocovač `eval_d2.py` (čisté funkce, bez sítě),
syntetické testy `test_eval_d2.py`.
