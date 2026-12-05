# PM-UPDOWN-PAIR — výsledek 7denního vyhodnocení (DODATEK 1), běh #164

- Spuštěno **2026-12-03 15:05:15Z** (≥ 15:05Z dle protokolu), read-only `query_render_postgres` na `xrp-bot-db`.
- Dotazy: `eval_d1.sql` beze změny (SHA-256 `5000a546…2915c7d1b`, ověřeno před spuštěním), verdikt `verdict_d1.py`
  beze změny (SHA-256 `6678cf15…ca349d6`). Okno [2026-11-26 12:06Z, 2026-12-03 12:06Z).
- Surové výstupy: `A.json`, `R.json`, `C.json`, `verdict.json`, `META.json`, hashe v `SHA256SUMS`.

## Zmrazený verdikt: **INVALID_RUN** (obě strategie)

| strategie | issues (verdict_d1.py) |
|---|---|
| instant_pair (primární) | pnl A=653,5386 ≠ R=653,6883; cost A=24 446,4618 ≠ R=24 456,3117; n_cost_mismatch=534; n_pnl_mismatch=534; n_share_mismatch=1 |
| instant_pair_confirmed | pnl A=7,7787 ≠ R=7,7789; cost A=232,2213 ≠ R=232,2211; n_cost_mismatch=4; n_pnl_mismatch=4 |
| C (fills bez settlementu v okně) | instant_pair 3 trhy; confirmed 0 |

Podle DODATKU 1 §2 se data ručně nečistí a dotaz se s jiným filtrem neopakuje bez dodatku 2. **Žádný výkonnostní závěr.**

## Integrity audit — povaha nesouladů (diagnostika, read-only, NEMĚNÍ verdikt)
Dva doplňkové dotazy (per-slug součet `fills.cost` × `settlements.cost`, bez DISTINCT; 0 duplicitních řádků fills):
- **530/538 nesouladů = zaokrouhlení**: settlement ukládá `cost` na 4 desetinná místa, součet nezaokrouhlených fills se liší
  o ≤ 0,0002 (526 instant_pair + 4 confirmed). Tolerance 1e-6 ve zmrazeném SQL byla na tento formát příliš přísná (vada protokolu, ne dat).
- **7 trhů** s rozdílem ±0,0002 (dvě zaokrouhlené nohy, 4–6 fills) — tentýž mechanismus.
- **1 trh `eth-updown-5m-1795694700`**: fills UP 20 / DOWN 20 (cost 19,6864, první fill 11-26 12:05:52Z), settlement
  jen 10/10 (cost 9,8375) ⇒ rozdíl 9,8489 a `n_share_mismatch=1`. Trh začal **před** koncem deploye 11-26 12:06Z ⇒ překryv
  dvou instancí (stejný jev jako překryv 11-30 21:03Z v registru). Okno protokolu tento trh nevyřadilo (vada protokolu).
- **C = 3** trhy instant_pair s fills bez settlementu (výběrové riziko; i bez vad by kladný verdikt nahradilo NEPRŮKAZNÉ).

## Popis (NE verdikt; horní mez, bez latence/hloubky — viz DODATEK 1 §3)
- instant_pair: n = 2 030 (H1 1 000 / H2 1 030), všech 2 030 trhů s PnL > 0 (pnl_min 0,10), PnL 653,54 na nákladu
  24 446 ⇒ **+2,67 %** z nákladu; H1 +334,11, H2 +319,43.
- **Stres nákladů:** poplatek ×2 (+0,07·p(1−p) navíc) ⇒ **−67,92**; ×3 ⇒ **−789,53**; +1 tick/nohu ⇒ +151,49.
  ⇒ Celá horní mez je menší než nejistota sazby poplatku; při ×2 je záporná. Bez skutečného `feeSchedule` a L2 dat nelze kladné
  očekávání tvrdit ani při opravě vad protokolu.
- instant_pair_confirmed: n = 23 (jen H2), verze 5,16 d < 7 d ⇒ v každém případě jen informativní.
- Pro srovnání (vypnuté varianty, stejné okno): leg_in −9 296,92 / 313 167 (−2,97 %), leg_in_v2 −6 049,37 / 121 410 (−4,98 %).

## Závěr a další krok
- PM-UPDOWN-PAIR 7denní vyhodnocení: **INVALID_RUN** (vady protokolu: tolerance zaokrouhlení, trh na hranici deploye) + C > 0.
  I hypotetický dodatek 2 (tolerance 1e-4/nohu, vyřazení trhů s fill < začátek okna) by kvůli C = 3 vedl nejvýše na
  **NEPRŮKAZNÉ**; navíc poplatek ×2 je záporný. ⇒ Opakování na stejných datech **nedoporučeno** (nic by nerozhodlo).
- Rozhodující je realistický replay se skutečnou sazbou poplatku a L2 daty ⇒ návrh izolovaného sběru (DODATEK 1 §4, Q59)
  čeká oponenturu ChatGPT. PAPER only, bez deploye/merge.
