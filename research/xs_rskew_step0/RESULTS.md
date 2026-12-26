# XS_REALIZED_SKEW_1D — krok 0: výsledek (autopilot běh #299, 2026-12-26)

> **AKTUALIZACE 2026-12-26 ~09:45Z — HOLD:** Dot (PR #176, 8089790835) doložil MAJOR: univerzum `A.universe` filtrovalo kandidáty před pořadím podle budoucího spanu archivu perpu ⇒ níže uvedený výsledek **není čisté PIT**. Ponechán beze změny jako historický; rozhodne opravený běh DODATKU 1 (`run_d1/`).

**Původní verdikt (run 51913581716) dle bran: GO_FREEZE_PROTOCOL** (jen povolení zmrazit PROTOCOL.md kroku 1 před cenami; **není to důkaz hrany**). N +0 (490).

- Protokol + kód FROZEN `085f1531` před daty → RUN_REQUEST `1e2535a8` → Actions 51913581716 (success, 07:10–07:22Z) → výstup `0599c5e5`.
  Binance Vision 36 707 souborů (CHECKSUM, SHA-256 v `run/sources.json.gz`), z toho 2 219 spot 5m zipů; 254 symbolů v PIT top-20 kdykoli.
  `panel.csv.gz` SHA-256 `404d1977…a9b4c5894a`; nezávislý přepočet `recount.json` **MATCH** (tolerance 1e−9).
- **D2 survivorship ✔:** S_del 41 symbolů s koncem spot dat ≤ 2026-10-31 (3 823 členo-dnů, z toho 3 772 platných). Pozn.: část jsou
  přejmenování (MATIC, RNDR, FTM, AGIX, …) — mapa identity je po tickeru, ne po projektu; skutečně ukončené (WAVES, OMG, XMR, XEM,
  SRM, LEND, …) samy ≥ 5. Obchodovatelnost denně přes perp 1d svíčku D−1.
- **P1 power ✔:** způsobilé dny vývoj 1 959 / 2 021 (univ_lt20 43, incomplete 19), holdout 505 / 505; ρ̄ pořadí lag 1 jen 0,069 ⇒
  **N_eff 999,3 / 298,5** (≥ 300 / 75). Průměrně 19,97 platných členů.
- **P5 překryv ✔ (ale ret1d blízko):** ρ̄(rsk, ·) ret1d **+0,420**, rvol +0,178, av +0,171, size +0,014, tf5 +0,067 (vše < 0,5).
  Popisně (vývoj, Dot MAJOR 2): průměr |ρ| ret1d 0,452, rvol 0,307, av 0,274, size 0,213, tf5 0,201; podíl dní |ρ| ≥ 0,5:
  ret1d **45,4 %**, rvol 19,6 %, av 14,7 %, size 5,2 %, tf5 4,4 %; rkurt |ρ| 0,429 (popisně).
- Nohy: průměr rsk long −0,93 / short +0,79; Jaccard noh den → den 0,35 (obrat vysoký ⇒ náklady budou hlavní riziko G0).

## DODATEK 1 — výsledek s PIT univerzem (rozhoduje): **GO_FREEZE_PROTOCOL** (krok 0, není důkaz hrany)
- DODATEK 1 FROZEN `a5d030fa` před daty → RUN_REQUEST 2 `636866d0` → Actions 51928810222 (success) → `run_d1/` `b95234bb`; 43 188
  souborů CHECKSUM; `panel.csv.gz` SHA-256 `8e1376c7…c5d6e8dbdb`; recount **MATCH**. Univerzum `universe_pit` (perp 1d D−1 > 0 před pořadím).
- D2 S_del 41 (3 814 členo-dnů, 3 781 platných) ✔; P1 způsobilé dny 1 963 / 505, **N_eff 1 002,3 / 298,5** ✔; P5 ρ̄ ret1d **+0,420**,
  rvol +0,178, av +0,171, size +0,014, tf5 +0,066 ✔. Jen vývoj: ρ̄ ret1d +0,435, rvol +0,201, av +0,196; podíl dní |ρ| ≥ 0,5 ret1d 45,4 %.
- Proti původnímu běhu se změnilo jen několik členo-dnů (vývoj 1 959 → 1 963 způsobilých dní); závěr beze změny.
- **Obrat (Dot MINOR):** `turnover_mean` **1,44** gross/den (změna strany 2×; Jaccard 0,35 jen popis) ⇒ při 11,5 bp na stranu ≈ 16,6 bp/den
  nákladu ×1 jen z obratu. G0 v kroku 1 bude velmi náročná; zapsat ex ante.
- Distribuce příznaků v holdoutu je prohlédnutá (P5 přes vývoj + holdout); výnosy holdoutu nedotčené.

## Co to znamená a co ne
- Krok 0 neviděl žádnou cenu od D 00:00 UTC ani výnos strategie. GO znamená jen: data jsou PIT, bez survivorship, síla stačí a signál
  není v průměru přejmenovaná zamítnutá rodina.
- **Riziko pro krok 1:** ret1d ρ̄ +0,42 a v 45 % dní |ρ| ≥ 0,5 ⇒ případná hrubá hrana může být z velké části krátkodobá reverze
  (rodina zamítnutá). Krok 1 proto musí ex ante obsahovat **anti-reverzní kontrolu** (např. hrubá hrana rsk po průřezové
  ortogonalizaci vůči ret1d jako povinná brána, ne jen popis) — zmrazit v PROTOCOL.md před cenami.
- Předem známá slabina trvá: XS OHLCV kandidáti měli hrubě 0,8–14,7 bp/den vs náklad ≈ 23 bp RT; Jaccard 0,35 ⇒ vysoký obrat.

## Další krok
Zmrazit `research/xs_rskew_bt/PROTOCOL.md` (perp 00:05 → 00:05 UTC, short top-5 / long bottom-5 rsk, 24 h, náklady 0,095 % + 0,02 %
na stranu ×1/×2/×3, skutečný funding, G0 hrubě ≥ 3× náklad a NW t ≥ 2, anti-reverzní brána, holdout až po validaci, DSR N 490 + 1,
benchmark) **před** stažením perp cen v izolované větvi `research/xs-rskew-bt-<datum>`. Oponentura ChatGPT/Dot async, neblokuje.
Bez merge/deploy/LIVE.
