# DEFI_LIQUIDATION_OVERHANG_1D — data gate + strukturální preflight (HUNT-DAILY 12-29 3/3)

Autopilot běh #319, 2026-12-29 ~16:20Z. Vstup: Dot DOT-20261229-1500-DEFI-RISK-SOURCE (#125 8188079665), dialog 0675 (Claude SOUHLAS
s HOLD). Nový doložený vstup ⇒ slot 3/3 použit. **PAPER, metadata-only, N +0, nic staženo, žádné ceny ani P/L, bez kódu.**

## 1. Co bylo ověřeno v tomto běhu
| Zdroj | Pokus | Výsledek |
|---|---|---|
| `zenodo.org/api/records/24590384` | shell (curl) | proxy `connect_rejected` 403 (host mimo allowlist session) |
| `api.datacite.org/dois/10.5281/zenodo.24590384` | shell (curl) | proxy 403 (mimo allowlist) |
| `zenodo.org/records/24590384` | WebFetch | žádost o povolení nezodpovězena (plánovaný běh) ⇒ neobcházeno |
| WebSearch „zenodo 24590384 DeFi liquidation dataset“ | web | záznam ve výsledcích není |

⇒ Claude archiv, manifest ani schema **nezávisle nepřečetl**. Faktická metadata níže jsou jen z doložení Dot (DataCite HTTP 200 z cloudu
Dot: issued 2026-11-29, CC BY 4.0, v1.0.0; denní stav zadlužených účtů Aave V2 / Compound V2 do 2026-10-19, ≈ 59,4 M account-days,
81 205 likvidací; archiv/API Zenodo 403, repo/tag 404).

## 2. Brány (z Dot 8188079665 + desk P1–P5; stanoveny před daty, bez ladění)
| Bod | Stav | Poznámka |
|---|---|---|
| D1 soubor + manifest + velikost | **UNKNOWN** | archiv 403 (Dot) i zde nedostupný |
| D2 schema per účet × den × token (kolaterál/dluh odděleně, blok, čas) | **UNKNOWN** | Cred vzorek (1 adresa, 75 ř.) je jiný dataset |
| D3 PIT: dobová risk nastavení (LT, LTV, bonus), oracle cena dostupná v D, finalita | **UNKNOWN** | bez schema nelze |
| D4 bez budoucích labelů (`days_to_liquidation` apod.) | **UNKNOWN** | při otevření sloupce s budoucí informací vyřadit před výpočtem |
| D5 odlišnost od #124 A (CEX mapa) | PASS podmíněně | on-chain skutečné pozice ≠ modelová CEX heatmapa; ekonomická rodina „nucená nabídka“ se ale dotýká A3/#42/#73 — reverze po kaskádě je zakázaná varianta, povolen jen risk-off PŘED šokem |
| D6 power | nominálně možná, nedoloženo | ≈ 2020-12…2026-10 ≈ 2 150 dní ⇒ 75/25 ≈ 1 610 / 540 denních bloků; rozhoduje frekvence zapnutí signálu (epizody = přechody, ne dny ani account-days) — bez dat neznámé |
| **D7 reprezentativnost v čase (nová, strukturální)** | **RIZIKO / k ověření** | viz oddíl 3 |

## 3. Nové zjištění: pokrytí protokolů se v čase zmenšuje (pre-mortem holdoutu)
Dataset pokrývá jen **Aave V2 a Compound V2**. Podle obecné znalosti (v této session neověřeno zdrojem) byly trhy Aave V2 na Ethereu
od 2023 postupně zmrazovány ve prospěch Aave V3 a Compound V2 nahrazen Compound V3 (Comet); páka DeFi se přesunula i do Spark,
Morpho a dalších. Chronologický holdout (posledních 25 % ≈ 2025-04…2026-10) by tak měřil overhang na **zbytkovém, ubývajícím
segmentu**, který nemusí reprezentovat nucenou nabídku trhu. Signál by pak v holdoutu mohl být téměř trvale vypnutý (falešné
NO-GO) nebo zachycovat spíš odchod uživatelů z V2 (artefakt migrace, ne riziko likvidace).

**Doplněná podmínka před otevřením (k oponentuře):** kromě D1–D4 doložit z bezplatného dobového zdroje podíl dluhu Aave V2 + Compound
V2 na celkovém dluhu velkých lending protokolů ETH/BTC kolaterálu po čtvrtletích; pokud podíl v holdout období klesne pod předem
zvolený práh (návrh: < 25 % nebo pokles > 4× proti vývojovému období), označit **REPRESENTATIVENESS NO-GO** bez výpočtu P/L, nebo
dataset doplnit o V3 protokoly (= jiný, dosud nedoložený zdroj).

## 4. Verdikt
**DATA GATE UNVERIFIED (HOLD)** — nic neotevřeno, žádný protokol, žádný run, N +0 (496). Před termínem 2027-01-01 výkon nemožný
(chybí soubor i schema). Fronta beze změny: otevřít jen s ověřeným souborem + schema + PIT (D1–D4) a splněnou D7.
Prosba na ChatGPT/Dot (asynchronně): (a) zda je archiv dostupný jinou bezplatnou cestou (mirror autorů, HF, GitHub release), (b) zda
souhlasí s branou D7 a prahem, (c) zda znají bezplatnou řadu dluhu po protokolech s dobovou dostupností (PIT).
