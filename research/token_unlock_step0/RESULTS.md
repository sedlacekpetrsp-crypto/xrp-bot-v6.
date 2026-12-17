# H-B TOKEN_UNLOCK_PRE_DRIFT — krok 0: výsledek běhu 1 (2026-12-14, autopilot běh #227)

**Stav: BLOKOVÁNO — zdroj S1 je placený. Bez verdiktu B1–B3 (technické/přístupové selhání, ne datový výsledek). N +0.**

- Protokol FROZEN `4fb90de`, DODATEK 1 + kód `f4192ad` (11 offline testů), RUN_REQUEST `bef49c0`.
- GitHub Actions **49203037180** (job 151364797532): offline testy ✅, `sha256sum -c FROZEN.sha256` ✅,
  krok „Step 0 gate“ ❌ po 19 s: `https://api.llama.fi/emissions` → **HTTP 402 Payment Required**.
  Žádná data nebyla stažena ani vyhodnocena (S2 Wayback ani S3 Binance Vision se nespustily) ⇒ nic se nevidělo.
- Endpoint `emissions` DefiLlama je dnes součástí placeného API. Pravidlo autopilota „Žádné nové placené služby“ ⇒
  S1 tak, jak je zmrazen, **nelze použít**. Obejití přes jinou (neoficiální) cestu ke stejným placeným datům
  se nedělá (pokus o úpravu kódu tímto směrem byl v běhu #227 zablokován bezpečnostní kontrolou a nebyl proveden).

## Možnosti (rozhoduje vlastník; bez rozhodnutí platí bezpečná výchozí)
1. **Výchozí (bez nákladů):** H-B uzavřít jako **NO-GO (data: chybí bezplatný PIT zdroj plánů odemčení)**; hlavní
   stopa pokračuje další položkou fronty (H-D DELISTING_POST_ANNOUNCEMENT_DRIFT krok 0).
2. Placený přístup DefiLlama Pro (nová placená služba ⇒ jen s výslovným SCHVÁLENO vlastníka).
3. Jiný bezplatný oficiální zdroj se srovnatelným rozsahem — nový protokol (DODATEK 2) před daty; zatím nebyl
   identifikován zdroj, který by bez placení dal historické cliff události s velikostí.

Kód a protokol zůstávají beze změny (hash `fetch_step0.py` 7769d72c…1eee3d), aby šlo případně navázat.

## Týdenní kontrola bezplatných PIT zdrojů (rozhodnutí vlastníka 2026-12-14: pozastaveno do bezplatných dat)
Připraveno 2026-12-17 (autopilot běh #247), **nespuštěno** — první kontrola ≥ 2026-12-21 (push `CHECK_REQUEST`).
`pit_source_check.py` + 4 offline testy + workflow `token-unlock-pit-check.yml`: jen metadata (HTTP stav C1 DefiLlama
emissions; licence/stáří/počet definic C2 open-source `DefiLlama/emissions-adapters`; počet snímků C3 Wayback), žádné ceny
ani události ⇒ N +0. Pravidlo před kontrolou: `S1_FREE_AGAIN` ⇒ nový RUN_REQUEST zmrazeného kódu; `CANDIDATE_C2` ⇒ DODATEK 2
(nový protokol před daty, git historie jako PIT důkaz); `NO_FREE_SOURCE` ⇒ dál POZASTAVENO. Zmrazený kód kroku 0 beze změny.
