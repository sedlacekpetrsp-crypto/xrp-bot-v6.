# AAVE_STABLE_BORROW_PRESSURE — krok 0 (i) VÝSLEDEK: **POWER_NO-GO** (N +0)

Protokol FROZEN `af28410` (před daty) → runner + 7 testů `d0a1818` → RUN_REQUEST `4d28d8d` (run 50282296202 spadl na
`gzip.open(mtime=)` **před výpočtem, bez výsledku**) → oprava `9e66de1` → RUN_REQUEST 2 `a4cf77f` → Actions **50282476312**
success → výsledek `a5ffb5e`. Protokol ani práh se neměnily. Výhradně PAPER, bez cen, bez výnosů.

## Data
- DefiLlama yields, pooly vybrané pravidlem §3 (jediný kandidát na symbol, `poolMeta` null): USDC `aa70268e-…-608b370f9501`
  (TVL 534 M USD), USDT `f981a304-…-fd2f515ad23a` (670 M USD). Surové odpovědi v `run/raw_chart_*.json.gz`, SHA-256 USDC `a7605340…a6342c`, USDT `1501772f…dcff7b` (`run/sources.json`).
- Společná řada od 2023-02-14, první signální den 2023-03-14, do 2026-11-30: 1 358 platných dní, **pokrytí 100 %**, 0 UNKNOWN.

## Počty (zmrazený práh 50 bps, obě aktiva)
| | celkem | vývoj ≤ 2024-12-31 | holdout 2025-01 … 2026-11 |
|---|---|---|---|
| epizody (N_eff) | **57** | 50 | **7** |
| TRUE dní | 141 (Ø úsek 2,5 d) | | |

Brána: N_eff ≥ 300 a holdout ≥ 75; pásmo NO-GO < 200 / < 50 ⇒ **POWER_NO-GO** (57/7 hluboko pod oběma).
Popisně (nerozhoduje): 25 bps → 71 / 15 v holdoutu; 100 bps → 45 / 3. Ani nejvolnější práh se nepřibližuje bráně ⇒ nejde
o hraniční případ, krok (ii) on-chain PIT ani backtest se **nespouštějí**. Od 2025 sazby výrazně klidnější (7 epizod za 23 měsíců).
Nezávislý přepočet z uložených surových dat s kontrolou SHA-256 (`run/recount.json`) = shodný verdikt i počty.

## Výhrady
DefiLlama není PIT (≈ 1 snapshot denně, možné zpětné opravy); s rezervou 300→200 je ale rozdíl ~5× příliš velký na to,
aby ho změnil PIT snapshot D 00:00. Jediná časová řada (DeFi úvěrový trh), nelze rozšířit průřezem bez nové hypotézy.

## Rozhodnutí
**NO-GO (power), N +0 (475).** Kandidát #125 (1) uzavřen bez ladění a bez variant. Kód ChatGPT `aa1b5ee` (PIT vrstva) zůstává
jen jako referenční; prospektivní sběr nedává smysl při ~4 epizodách/rok.
