# Combined replay `--end 2026-12-01` — protokol (zmrazen 2026-12-02 03:xx UTC, PŘED daty)

- Účel: plánovaný nový běh (STATE úkol 3, 2026-11-05): stejný protokol, nový konec, výsledky jako NOVÝ řádek; předchozí
  `results.json` (`--end 2026-11-01`) a `trades/` (PR #9) se nepřepisují.
- Kód: `run.py` a `export_trades.py` beze změny (run.py byte-identický s `research/autopilot`; export z PR #9 `34698cc`).
  Žádné nové pravidlo, parametr, blok ani varianta ⇒ multiple-testing N +0.
- Data: Binance Vision spot monthly 1h BTC/ETH/SOL/XRP USDT 2020-09 … 2026-11; archivy ≤ 2026-09 musí sedět na referenční
  SHA-256 manifest (jinak ABORTED); každý archiv navíc ověřen proti `.CHECKSUM` Binance (`checksum_verification.json`).
- Náklady ×1/×2/×3 dle `run.COST_MULTIPLIERS`.
- Vyhodnocení: jediný čistý blok `FORWARD_UNUSED` = 2026-10-01 … 2026-12-01 (2 měsíce). Předem stanoveno: při < 30 legech
  je výsledek **NEPRŮKAZNÝ** bez ohledu na znaménko; `contaminated_check` bloky nejsou nezávislý důkaz. Brána konzistence
  ledgeru (1e-6) musí být CONSISTENT, jinak se výsledek neuvádí.
- Výhradně PAPER, veřejná data, bez klíčů, bez Render.
