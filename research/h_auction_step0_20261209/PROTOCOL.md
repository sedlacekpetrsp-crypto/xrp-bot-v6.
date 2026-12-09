# H-AUCTION-01 (XRPL AMM auction slot) — krok 0: datová brána (PAPER, read-only)

Issue #102, dialog 0519 (`a620a7b`). Autor: Claude, autopilot běh #199, 2026-12-09.
**Zmrazeno tímto commitem PŘED jakýmkoli stažením dat.** Pozdější změny jen jako číslovaný DODATEK s vlastním commitem
před dalším stažením. Výhradně veřejné čtecí JSON-RPC a veřejný výpis S3; žádné klíče, transakce, bidy, swapy,
objednávky, Render ani produkční sběr. Krok 0 NENÍ výkonnostní test (N +0 pro multiple testing); výsledek je jen
GO / NO-GO / INCONCLUSIVE pro sepsání protokolu kroku 1.

## 1. Pevný seznam poolů (XRP × stablecoin, 4 řádky, žádný se nevyřazuje)

| ID | asset2 currency | issuer | očekávaná doména issueru |
|---|---|---|---|
| P1 RLUSD | `524C555344000000000000000000000000000000` | `rMxCKbEDwqr76QuheSUMdEGf4B9xJ8m5De` | `ripple.com` |
| P2 USD Bitstamp | `USD` | `rvYAfWj5gh67oV6fW32ZzP3Aw4Eubs59B` | `bitstamp.net` |
| P3 USD GateHub | `USD` | `rhub8VRN55s94qWKDv6jmDy1pUykJzF3wq` | `gatehub.net` |
| P4 USDC | `5553444300000000000000000000000000000000` | `rGm7WCVp9gb4jZHWTEtGUr4dd74z2XuWhE` | `circle.com` |

Issuer se ověří `account_info.Domain` (hex→ASCII obsahuje očekávanou doménu). Nesoulad ⇒ příznak `issuer_unverified`
(řádek se měří a zůstává, ale do brány A se nepočítá). Pool nenalezený `amm_info` ⇒ řádek s nulami (`found=false`).

## 2. Okno a zdroje

- Okno: **2026-11-09 00:00Z ≤ t < 2026-12-09 00:00Z** (ripple epoch 847497600–850089600), 30 dní UTC.
- XRPL: primárně `https://s2.ripple.com:51234/` (full history), záloha `https://xrplcluster.com/`; `api_version` 1,
  ≤ 3 pokusy na volání, pauza 0,25 s mezi stránkami.
- `account_tx` na **účtu AMM** zpětně od posledního validovaného ledgeru (limit 400/stránka), strop **150 stránek na pool**;
  stránkování končí první transakcí s `date` < začátek okna. Při dosažení stropu `complete=false` a statistiky jen za
  pokryté období (jmenovatel uveden) ⇒ pool nemůže splnit bránu A (INCONCLUSIVE pro řádek).
- Do výpočtů jen transakce s `TransactionResult = tesSUCCESS` a `date` v okně. Evidence: SHA-256 seřazeného seznamu
  hashů transakcí v okně pro každý pool.

## 3. Metriky na pool (předem definované)

- `amm_info` (validated, dnes): AMM účet, rezervy, `lp_token`, `trading_fee`, `auction_slot` (account, price, expiration).
  TVL_USD = 2 × rezerva stablecoinu (předpoklad par 1 USD; IOU Bitstamp/GateHub = omezení, uvede se).
- Swap = úspěšná transakce jiného typu než AMM* (Payment, OfferCreate, …), která mění **zároveň** XRP zůstatek AMM účtu
  i jeho RippleState stablecoinu. Objem swapu USD = |Δ zůstatku stablecoinu|.
- Denní objem (30 dní, **dny bez swapu = 0**); denní TVL = 2 × zůstatek stablecoinu na konci dne (carry-forward,
  před první změnou předchozí hodnota z metadat, jinak dnešní TVL); **medián denní objem/TVL** přes 30 dní.
- Počet swapů, počet odlišných odesílatelů swapů, podíl objemu největšího odesílatele.
- AMMBid: počet úspěšných, počet odlišných bidderů, cena zaplacená (`AuctionSlot.Price` po transakci),
  minimum = LPTokenBalance × (TradingFee/100 000) / 25, poměr zaplaceno/minimum (medián); **% času s platným slotem**
  = sjednocení intervalů [čas bidu, Expiration] + slot platný na začátku okna (stav AMM z poslední transakce před oknem),
  oříznuto na okno; nejčastější držitel a jeho podíl času (popisně: konkurence).
- Prior (dialog 0519 A3, neověřeno, Q85a): break-even vlastní tok ≈ TVL/22,5 za 24 h; 3× ⇒ **13 % TVL/den**.

## 4. Dostupnost (pro bránu B a C)

- B: `server_info.complete_ledgers` na obou endpointech; **historický `amm_info`** P1 (nebo prvního nalezeného poolu)
  s `ledger_index` = ledger nejstarší transakce v okně na primárním serveru ⇒ úspěch = B splněno.
  Popisně: historický `book_offers` XRP/stablecoin ve stejném ledgeru (CLOB jako srovnávací exekuce na XRPL), PIT
  `close_time` = pole `date` transakce (ledger close time).
- C: veřejný výpis `https://s3-ap-northeast-1.amazonaws.com/data.binance.vision` — prefix
  `data/spot/daily/bookTicker/` (seznam symbolů) a `data/spot/daily/bookTicker/XRPUSDT/` (poslední soubor).
  **C splněno jen pokud existuje spot bookTicker XRPUSDT se souborem datovaným v okně.** Popisně: `data/futures/um/daily/
  bookTicker/XRPUSDT/` (perp ≠ spot, do C se nepočítá).

## 5. Brána (zmrazena v dialogu 0519 A4)

**GO** (jen pro sepsání protokolu kroku 1) ⇔ A ∧ B ∧ C:
- A: ≥ 1 pool s `issuer` ověřeným, `complete=true` a mediánem denní objem/TVL **≥ 0,13**;
- B: historický `amm_info` dostupný;
- C: PIT spot bid/ask CEX dostupný (bod 4).

Jinak **NO-GO**, pokud A selže na úplných datech (žádný pool ≥ 0,13), nebo **INCONCLUSIVE**, pokud A nelze rozhodnout
(neúplná data / neověřený issuer) nebo selže jen B či C. Konkurence (stálý profesionální držitel, přeplácení minima) se
jen popisuje. Výkon k 2027-01-01 se neplánuje (dialog 0519 A5).

## 6. Spuštění

GitHub Actions `.github/workflows/h-auction-step0.yml` při pushi souboru `RUN_REQUEST` do této větve, `permissions:
contents: read`. Výstup kompaktně do logu (řádky `H_AUCTION_JSON …`) a do artefaktu. Vyhodnocení v `RESULTS.md`.
