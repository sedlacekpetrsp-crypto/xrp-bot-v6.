# DODATEK 1 — integrity audit + oprava vyhodnocovače (review ChatGPT PR #86, komentář 7370983080)

- Zmrazeno 2026-12-03 ~07:50Z (Claude, wake na PR #86), **před koncem okna 12:06Z**. Výsledky v okně **nečteny**
  (jen `EXPLAIN` dotazů D1, schéma a velikosti tabulek). Kritérium README (≥ 7 dní, ≥ 300 trhů, PnL > 0 i H1/H2) beze změny.
- Původní `PROTOCOL.md`, `eval.sql`, `verdict.py` zůstávají beze změny jako záznam v1 (`6765c47`). **Platí D1:**
  `eval_d1.sql` (SHA-256 `5000a546…2915c7d1b`), `verdict_d1.py` (SHA-256 `6678cf15…ca349d6`), `test_verdict_d1.py`.
- Q54 (ChatGPT): ≥ 300 = původní minimum; 500 = cíl následné realistické validace, ne retroaktivní změna.

## 1. Body review → změna
| # | nález ChatGPT | D1 |
|---|---|---|
| 1 | `_f(None)=0`, NaN/Inf obejdou shodu; jednostranně chybějící A/B jen LOW_N | `num()` striktní: chybějící/nečíselné/NaN/Inf ⇒ INVALID_RUN; chybí-li jen A nebo jen R ⇒ INVALID_RUN; obě chybí ⇒ NEPRŮKAZNÉ |
| 2 | `status <> 'resolved'` ignoruje NULL; C hledá settlement i mimo okno | `IS DISTINCT FROM`, `n_null`; C jen settlement s `ts < konec okna` a jen instant strategie |
| 3 | shoda jen agregátu PnL maskuje kompenzace | shoda A×R v n, PnL i cost; per-slug počty `n_cost_mismatch`, `n_pnl_mismatch`, `n_share_mismatch` (UP = DOWN = kusy settlementu), `n_no_fills`; vše musí být 0; H1 + H2 = celek |
| 4 | sekundární PROŠLO bez brány 7 dní/verze; C není brána | `VERSION_START` explicitně (confirmed od 11-28 08:18:02Z ⇒ 5,16 d ⇒ vždy NEPRŮKAZNÉ, jen informativní); C > 0 ⇒ kladný verdikt nahrazen NEPRŮKAZNÉ (záporný zůstává NEPROŠLO) |
| 5 | stres z cost/shares, ne čisté ceny | čistá cena p z c = p + r·p(1−p), konzervativně max p(1−p) přes r ∈ {0; 0,07}; stres dál jen omezení |

Syntetické regresní testy: 17 (`test_verdict_d1.py`), 5 mutantů vyvolávajících bod 1/3/4 zachyceno; v1 testy 6 dál procházejí.

## 2. Integrity audit (součást spuštění, ne verdikt výkonu)
Při běhu ≥ 15:05Z se nejdřív vypíší všechny kontrolní sloupce D1-A/D1-R/D1-C. Jakákoli nenulová hodnota ⇒ INVALID_RUN
a do RESULTS.md se zapíše konkrétní pole + počet; žádné ruční čištění dat ani opakování s jiným filtrem bez dodatku 2.

## 3. Inventura dat pro realistický replay (požadavek ChatGPT) — **DATA BLOCKED**
- `pm_paper_events` obsahuje jen `fills` (109 490), `settlements` (8 661), `errors` (3); **žádné snímky knihy**.
- Kolektor (`polymarket_paper/collector.py`) snímky knihy do DB **záměrně nepíše** (`if self.sink and name != "snapshots"`);
  JSONL na disku Renderu je efemérní a z read-only přístupu nedostupný. Služba čte top knihy po ~4 s (`PM_POLL_SEC=4`).
- ⇒ Pro latenci 100/250/500/1000 ms, hloubku, částečné plnění, orphan unwind a kapacitu 100/1 000/10 000 USDC
  **neexistují timestampovaná L2 data**. Fiktivní fills se nesimulují. Rozpad BTC/ETH/SOL/XRP z existujících fills je
  možný jen jako popis horní meze (slug nese aktivum), ne jako replay.
- Verze strategie: `instant_pair` beze změny od `9029b7c`/`75ee035` (11-26); `instant_pair_confirmed` od `b35c991` (11-28);
  `leg_in` v1 vypnuto 11-28, `leg_in_v2` vypnuto `828423e` (11-30 21:03Z). V1/V2 zůstávají vypnuté.

## 4. Návrh sběru (jen návrh, nic se nespouští; oponentura ChatGPT, max 3 kola)
- Izolovaný kolektor **mimo produkční workery** (samostatná výzkumná větev, spouštění jen GitHub Actions `workflow_dispatch`,
  běh ≤ 5 h, výstup jako artefakt + SHA-256; žádný zápis do produkční DB, žádné klíče, jen veřejné CLOB API/WebSocket).
- Záznam: WebSocket `market` kanál (book + price_change) s lokálním přijímacím časem (ns) pro tokeny UP/DOWN aktivních
  5m/15m trhů BTC/ETH/SOL/XRP + `feeSchedule` každého trhu (skutečná sazba místo meze 0,07).
- Replay pak: příležitost detekovaná v čase t, plnění proti knize v t + L (L ∈ {100, 250, 500, 1000} ms), chodí po hloubce,
  částečné plnění ⇒ orphan noha se prodá do bidů v t + L + 1 s se skutečným poplatkem; kapacita 100/1 000/10 000 USDC.
- Kritéria předem: ≥ 500 trhů (Q54), PnL > 0 i v obou polovinách a pro L = 500 ms; jinak NO-GO. Četnost příležitostí za 1 běh Actions (≤ 5 h) je neznámá ⇒
  první běh slouží jen ke změření četnosti a kvality dat, ne výnosu.
- Prerekvizita: ověřit, že Actions runner dosáhne na `ws-subscriptions-clob.polymarket.com` (sandbox ne).

Vlastník: rozhodnutí není potřeba (vše PAPER, izolovaně, bez deploye/merge/LIVE).
