# Provozní poznámky ke kroku 0 (PROTOCOL.md zůstává FROZEN `1e9f043d`, definice beze změny)

## Běh 1 — Actions 51683377000 (2026-12-24 23:05–23:16Z) = BLOCKER_ACCESS (technický)
- Sken titulků doběhl jen do `end` ≈ 2025-01 (424 stránek, 421 527 uzavřených návrhů, 1 570 shod regexu titulku);
  smyčka skončila předčasně na stránce s < 1000 řádky (hub vrací kratší stránky i uprostřed historie — pravděpodobně
  skryté/označené návrhy). Následné načtení detailů dávkou 200 id vrátilo 6× HTTP 500 ⇒ `hub nedostupný`.
- Výsledkový soubor se necommitnul: `git add a b` selhal na chybějícím `events.csv`.
- Viděno jen: počty titulků (žádné ceny, výnosy, váhy hlasů ani symboly). Regex, pravidlo většiny, mapování, univerzum,
  deduplikace, split ani brány se **nemění**.

## Opravy pro běh 2 (jen mechanika stahování)
1. Sken končí jen prázdnou stránkou (ne krátkou); kurzor `end_gte` = poslední `end`, bez posunu ⇒ +1 s.
2. Detaily po 25 id; při chybě se dávka půlí až na 1 id; nenačtená id se evidují (`details_failed`);
   > 5 % nenačtených ⇒ `BLOCKER_ACCESS`.
3. Workflow přidává výsledkové soubory jednotlivě (chybějící `events.csv` už neblokuje `step0_result.json`).
4. Test `test_fetch_details_split` (5 testů celkem).
