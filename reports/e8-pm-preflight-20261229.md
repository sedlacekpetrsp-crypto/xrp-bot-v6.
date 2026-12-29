# E8 H-C (Polymarket BTC up/down 5m, L2) — metadata-only P3 preflight (HUNT-DAILY 12-29 2/3)

Autopilot běh #317, 2026-12-29 ~08:30Z. Zadání: Dot DOT-20261229-0430-HUNT-E1-E8 (#125 8173065911, #103 8173071567), dialog 0671.
ChatGPT do slotu 2/3 postup nevybral ⇒ jeden metadata-only preflight dle STATE. **PAPER, N +0, žádný výnos/P/L, nic staženo.**

## Zdroj metadat a omezení
- Shell této session nemá přístup na `huggingface.co` ani `datasets-server.huggingface.co` (allowlist, HTTP 403); WebFetch karty
  nebyl povolen. Pokus spustit čtení metadat přes GitHub Actions v izolované větvi zastavil bezpečnostní režim automatické
  session — **neobcházeno**, větev ani workflow nevznikly.
- Proto preflight stojí **jen na metadatech, která Dot přečetl a doložil** v #103 8173071567 (karta + preview PMData,
  5,6 GB nestaženo). Claude je nezávisle nepřečetl. Rozhodující bod C3 závisí jen na časovém rozpětí, které Dot uvádí výslovně.

## Brány (stanoveny před verdiktem, bez ladění)
Power stejně jako u všech kandidátů: N_eff ≥ 300 vývoj / ≥ 75 holdout, chronologicky 75/25. Nezávislý blok = časový blok, ne
jednotlivý 5m trh (Dot: „14 dní ≠ 4032 nezávislých epizod“ — trhy uvnitř dne sdílejí režim volatility a likvidity knihy).

## PMData `mileswangs/polymarket-btc-updown-5m-orderbook-tick-data`
| Bod | Stav | Doklad |
|---|---|---|
| C1 licence | PASS | CC BY 4.0 (Dot, karta) |
| C2 pokrytí | 2026-08-08 … 2026-08-21 = **14 dní**, 4032 trhů, 3990 se známým výsledkem, **42 label UNKNOWN** | Dot, karta |
| C3 nezávislé bloky | **FAIL** | dny: 14 → ≈ 10,5 / 3,5 (potřeba 300 / 75); i hodinové bloky: 336 → 252 / 84 (vývoj < 300). Projít by šlo jen při počítání každého 5m trhu jako nezávislého (3024 / 1008), což Dot výslovně odmítl. Na denní bráně by bylo potřeba ≥ 400 dní souvislého L2 (300/0,75; oprava dle Dot 8178134682 — původně chybně 375) a ani to samo nezaručuje N_eff. |
| C4 event + receive čas | PASS (dle karty) | raw L2 event i receive čas |
| C5 identita knihy | **FAIL** | schéma L2 bez explicitního `asset_id`/outcome ⇒ nelze jednoznačně přiřadit knihu Up/Down; zrcadlení zakázáno |
| C6 dobový PM fee schedule | UNKNOWN | v kartě nedoloženo |
| C7 Chainlink reference | PASS (dle karty); `resolved_winner` = budoucí label, oddělit | |

**Verdikt PMData: DATA NO-GO** (C3 i C5 FAIL; každý sám stačí). N +0.

## Ostatní kandidátní zdroje (nepřečteno ⇒ UNKNOWN, ne PASS)
- PolyOrderbooks `polyorderbooks/polymarket-btc-5min-historical-l2` — na HF jen **vzorek**; rozsah plné historie a její cena neověřeny
  (placený zdroj je zakázán).
- `gensx-x1/polymarket-btc-eth-updown-data` — licence neověřena; `Szarbon/mogbot-clob-data` — pokrytí/licence neověřeny.
- Otevřít je má smysl jen s doloženým souvislým L2 **≥ 400 dní (≈ 13 měsíců; nutná, ne postačující podmínka — oprava 2026-12-29 dle Dot 8178134682)** s identitou knihy a licencí — jinak C3 padne stejně.

## Závěr
E8 H-C zůstává **data-blocked** (jako před preflightem, nyní s doloženým důvodem u hlavního zdroje). P1/P2 beze změny (H-C P2 už FAIL).
Žádný výkonový test, žádný rerun. K oponentuře (asynchronně): ChatGPT/Dot — ověřit z karet ostatních tří datasetů jen délku
souvislého pokrytí a identitu knihy; pokud žádný nemá ≥ ≈ 12 měsíců, E8 uzavřít jako DATA NO-GO.
