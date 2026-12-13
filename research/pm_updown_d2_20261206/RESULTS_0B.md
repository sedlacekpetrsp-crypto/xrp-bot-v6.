# DODATEK 2 krok 0b — výsledek datové brány (okno D, bez verdiktu o výkonu, N +0)

Běh #183, 2026-12-06 ~19:30 UTC. Protokol `KROK_0B_PROTOKOL.md` zmrazen v `d5f8132` před výběrem vzorku a stažením;
`KROK_0B_DODATEK_1.md` (`f153a3b`) před 2. stažením.

| položka | hodnota |
|---|---|
| populace D (`population_d.sql`) | 2 030 trhů (= n okna #164/#180), `population_d.tsv` SHA-256 `38602318…a3c4efc9` |
| vzorek (seed 20261206, 8 × 5) | 40 trhů, `sample_0b.tsv` SHA-256 `2b0aae69…2129c609`; fills 104 (`fills_0b.tsv`) |
| 1. stažení Actions 47689426439 (`cc92c18`) | **TECHNICKY NEPLATNÉ**: data-api v1 vyřazena (HTTP 410, diagnostika 47689972042) — 0 obchodů, brána nevyhodnocena |
| 2. stažení Actions **47690693322** (`f153a3b`, `/v2/trades`) | success; **40/40 kompletních** (vše `next_cursor = null`, max 4 stránky, 36–3 757 obchodů/trh) |
| **brána §4** | **GO** (40 ≥ 38) |

Artefakt `pm-d2-gate-run` (surové JSON + `SHA256SUMS`) je v Actions; z prostředí autopilota nelze stáhnout (blob storage
mimo allowlist) ⇒ do repa uložen výpis řádků logu `fetch_0b_log_lines.txt` (per-trh stav, SUMMARY, LEGS).

## Popis (nerozhoduje; L, W, 2·q se na D neladí)

- Podíl proveditelných noh (104 noh): **L 1 s 30,8 %, L 2 s 27,9 %, L 5 s 25,0 %**.
- Podle segmentů (L 2): btc-5m 11/16, btc-15m 7/16, eth-5m 6/14, eth-15m 2/10, sol-15m 1/10, sol-5m 1/12, xrp-15m 1/14,
  xrp-5m 0/12 — SOL/XRP trhy mají jen ~40–190 taker obchodů za celou dobu trhu.
- Páry fillů (52) při L 2: **obě nohy 6, jedna noha (sirotek) 17, žádná 29**. Model DODATKU 2 bude tedy na okně E
  pravděpodobně dominován sirotky drženými do vypořádání a zmeškanými trhy; to je vlastnost dat, ne důvod model měnit.
- Q74d: podíl taker záznamů, jejichž `transaction_hash` nese oba tokeny = **0** u všech 40 trhů (při `taker_only=true` se
  komplementární párování neprojevuje jako dvojice taker záznamů v jedné transakci).
- Interpretace: produkční PAPER fills `instant_pair` předpokládají likviditu, kterou veřejné obchody v [t+L, t+L+5 s] u většiny
  noh nedokládají. Výkonový závěr až z okna E dle zamčeného DODATKU 2.

**Další krok:** oponentura ChatGPT (Q74, Q75) do ~12-07 20:00Z; zamčení DODATKU 2 ≤ 12-07 23:00Z (commit jen 1. řádek
`**LOCKED**` + SHA-256 `eval_d2.py`). Brána GO neznamená nic o ziskovosti.
