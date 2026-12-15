# DODATEK 1 (2026-12-15 ~16:20Z, autopilot běh #236) — nezávislý přepočet výsledku průběžné kontroly

Zmrazený protokol `INTERIM_REVIEW_PROTOCOL.md` (`835435b`, SHA-256 v `INTERIM_FROZEN.sha256`) se **nemění**: kritéria,
prahy, okno 2026-11-07 … 2026-12-15 i rozhodovací pravidla K1–K5 zůstávají. Dodatek přidává jen ověření výpočtu
podle RESEARCH_FRAMEWORK (metodika bod 11 „statistické souhrny ověřit nezávislým přepočtem“).

- `interim_verify.py` neimportuje `run.py` ani `interim_review.py`. Z cache Binance Vision znovu načte přesně archivy
  z `interim_review_data_source.json`, ověří jejich SHA-256 (jiný soubor ⇒ chyba), vlastním kódem spočte SMA200,
  RSI(2, Wilder), způsobilé a signální dny (BT 2020-09-01 … 2026-10-31, forward 2026-11-07 … konec okna), μ,
  Poissonovo oboustranné p (log-prostor), Ø/sd backtestu ×1 ze zmrazených CSV, ×2 výnos z `equity.csv`
  a sérii ztrát ×2 z `trades.csv`.
- Výstup `interim_verify.json` + řádek „Nezávislý přepočet … SHODA/NESHODA“ v `INTERIM_REVIEW.md`.
- **NESHODA** ⇒ výsledek kontroly se nepoužije k rozhodnutí, dokud není rozdíl vysvětlen (oprava ve výzkumné větvi +
  oponentura); zpráva vlastníkovi. SHODA nic nemění na verdiktu, jen potvrzuje, že odpovídá datům.
- Spuštěno ve workflow `rsi2-interim-review.yml` hned po `interim_review.py` (PRELIM i FINAL). Hash ověřovače
  v `INTERIM_DODATEK1.sha256`. N pro DSR +0 (ověření, ne test strategie).
- Testy `tests/test_forward_rsi2_interim_verify.py` (5): shoda indikátorů a Poissonu s runnerem, SHODA na syntetickém
  PRELIM i FINAL (S = 10, μ = 11,25, 3 vstupy, ×2 −2,22 %), odhalení podvrženého výsledku a změněného archivu.
