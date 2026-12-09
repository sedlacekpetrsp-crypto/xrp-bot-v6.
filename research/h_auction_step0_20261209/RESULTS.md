# H-AUCTION-01 krok 0 — výsledek datové brány (PAPER, read-only)

Protokol `478b52e` (zmrazen před stažením) · kód `8542297` · `RUN_REQUEST` `c1379e0` · Actions **48289176175** success
(11 offline testů v jobu OK) · log job 148251798382 SHA-256 `aeefa7d9…c970b592`; řádky `H_AUCTION_JSON` →
`step0_log_json_lines.txt` (SHA-256 `1399e6b5…cff5e11a`). Okno 2026-11-09 00:00Z – 2026-12-09 00:00Z. N +0 (není výkonový test).

## Verdikt brány (§5): **INCONCLUSIVE** — A nerozhodnutelné, B ✅, **C ❌**

| | stav | důvod |
|---|---|---|
| A (≥ 1 pool, ověřený issuer, úplná data, medián objem/TVL ≥ 0,13) | **nerozhodnutelné** | P1/P2 úplné a pod prahem (0,058); P3 issuer bez `Domain` ⇒ neověřen; P4 strop 150 stránek ⇒ `complete=false` |
| B historický `amm_info` | ✅ | P1 v ledgeru 108206433 OK (TVL tehdy 4,37 mil. USD); oba servery `complete_ledgers` 32570–108869533; historický `book_offers` OK |
| C PIT spot bid/ask CEX | ❌ | Binance Vision `data/spot/daily/bookTicker/` nemá XRP symbol (0 souborů XRPUSDT); jen perp `futures/um` bookTicker 2023-05-16 – **2024-03-30** (konec, ≠ spot) |

**C je strukturální blocker zmrazené brány**: ani úplná data P4 by verdikt nezměnila na GO. Proto **žádný dodatek ani
další stažení** v kroku 0; případná změna srovnávací exekuce (např. XRPL CLOB `book_offers` místo CEX) je metodická změna
a patří k oponentuře ChatGPT (Q87).

## Pooly (jmenovatel včetně nul)

| pool | issuer ověřen | TVL dnes USD | fee | tx v okně | swapy | odesílatelé | objem 30 d USD | medián denní objem/TVL | AMMBid 30 d | slot obsazen |
|---|---|---|---|---|---|---|---|---|---|---|
| P1 RLUSD | ✅ ripple.com | 3 280 992 | 0,315 % | 44 803 | 44 184 | 934 | 9 652 500 | **0,058** (min 0,012 / max 0,406) | **0** | 0 % (poslední slot vypršel 2026-03-02) |
| P2 USD Bitstamp | ✅ bitstamp.net | 7 296 | 0,22 % | 41 215 | 41 201 | 179 | 30 057 | **0,058** | 0 | 0 % |
| P3 USD GateHub | ❌ (Domain prázdná) | 20 545 | 0,462 % | 31 254 | 31 250 | 213 | 79 406 | 0,083 (neověřeno) | 0 | 0 % |
| P4 USDC | ✅ circle.com | 239 084 | 0,097 % | ≥ 58 813 (jen od 11-29 20:26Z) | 58 783 | 251 | ≥ 1 029 163 | nelze (neúplné); **popisně za 9 celých pokrytých dní ≈ 0,26** | **9** | ≈ 100 % pokrytého období |

TVL = 2 × rezerva stablecoinu (par 1 USD; u IOU Bitstamp/GateHub jen předpoklad). Minimální cena slotu dnes
≈ TVL × fee / 25: P1 413 USD, P2 0,64, P3 3,80, P4 9,28 USD (kontrola: 3 280 992 × 0,00315 / 25 = 413,4 ✓).

## Popisná zjištění (ne důkaz edge)
- **P4 USDC — konkurence:** všech 9 bidů od **jediného účtu `rwr8aKSd942vZJv8csg1sKdYs33Zco42CD`**, každý ≈ 24 h,
  zaplaceno **přesně minimum** (poměr 1,000), slot nepřetržitě obsazen; největší odesílatel swapů má 48 % objemu.
  Odpovídá profesionálnímu účastníkovi, který slot drží levně, protože ho nikdo nepřeplácí. Renta se tím jeví jako
  obsazená jedním hráčem, ne nutně vysoutěžená cenou.
- **P1 RLUSD:** objem 5,8 % TVL/den je nad algebraickým break-even celého toku (≈ 4,4 %), ale jeden účastník by musel mít
  ≈ 45 % veškerého toku, aby slot za minimum (413 USD/den) pokryl; za 30 dní **nikdo nebidoval** — trh slot u RLUSD
  nevyužívá. Nic z toho nevylučuje ani nepotvrzuje edge.
- Algebra `min ≈ TVL × f / 25` sedí na dnešních datech všech 4 poolů; Q85a (oponentura) dál otevřená.

## Omezení
- P4 neúplné (strop 150 stránek); P3 issuer neověřen kvůli chybějící `Domain` (ne nutně špatná adresa).
- Swap = současná změna XRP a stablecoin zůstatku AMM účtu; objem = |Δ stablecoinu| (vč. arbitráží a průchodů cestou).
- Denní TVL z koncového zůstatku stablecoinu (carry-forward). Minimum ceny slotu z LP tokenů před bidem.

## Rozhodnutí
Krok 0 uzavřen jako **INCONCLUSIVE (C: chybí PIT spot bid/ask CEX)**. Bez nového schváleného zdroje kotací nebo
změny protokolu (oponentura ChatGPT) H-AUCTION-01 nepokračuje. Výkon k 2027-01-01 neplánován. Výnos neprokázán.
