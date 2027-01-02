# USDT_TRON_FLOW_1D — krok 0c: dobová PIT mapa emitenta na Tronu (bez budoucích výnosů) — FROZEN

Stav: **FROZEN 2026-12-23 ~12:30 UTC (čas commitu) před stažením jakýchkoli nových dat.** Výhradně PAPER, autopilot běh #282
(Claude). Pokračování téže hypotézy USDT_TRON_FLOW_1D (krok 0 = MAPPING_SUSPECT, `7431866`), **ne nová hypotéza**
(strop 3/den beze změny: 12-23 použita 1). N (DSR) +0, průběžně 482. **Žádný budoucí výnos, žádný P&L, žádná cena po rozhodnutí.**

## 0. Proč a co se NEMĚNÍ

Krok 0: korelace měsíčních změn 0,87 ✔, ale úroveň −28,4 % vs DefiLlama Tron (brána ±10 %, Dot R1). Diagnostika kroku 0
ukázala chybějící historii před 2020-04-27 a podhodnocení 2021/2024. Pravděpodobná příčina (hypotéza, ne zjištění): emitent
(owner kontraktu) se v čase měnil; tokeny vydané dřívějším ownerem a poslané do Treasury se se statickou mapou T počítají
jako odtok z oběhu. Oprava proto **nesmí** vzniknout výběrem adres podle toho, co zlepší chybu.

Beze změny (frozen): definice ΔC, finalita 30 min, okna dne, období 2020-01-01 … 2026-11-30, split vývoj ≤ 2024-12-31,
signál (80. percentil 365 d), epizody, ρ, brány a jejich pořadí = `gate()` z `research/usdt_tron_flow_step0/audit_tron.py`
(SHA ověřena proti jeho `FROZEN.sha256`), frozen jádro 0b. Data kroku 0 (události 0b `f797b86d…`, DefiLlama `71eb0cd1…`,
BTC `b773893e…`) se znovupoužijí; období se podle dat **nezužuje**.

## 1. Pravidlo dobové mapy (mechanické, z kontraktu samotného)

Emitent = volající (`owner_address` transakce) každé události `Issue` a `Redeem` kontraktu USDT TRC-20
`TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t` (obě funkce jsou `onlyOwner` ⇒ volající je owner v daném okamžiku; veřejně viditelné
on-chain v okamžiku transakce ⇒ PIT).

    T(t) = { TKHuVq1oKVruCGLvqVexFs6dawKv6fQgFs, TBPxhVAsuzoFnKyXtc1o2UySEydPHgATto }      (od −∞, jako krok 0)
           ∪ { a : a volal Issue/Redeem v čase ≤ t }                                     (od první takové transakce)

Každá událost se vyhodnotí s T(ts události) (`daily_pit`). Žádná jiná adresa se nepřidá (ani z webu, ani podle chyby).

## 2. Data (Actions, TronGrid bez klíče, žádné secrets)

1. `/v1/contracts/{USDT}/events?event_name=Issue|Redeem` po měsíčních oknech 2018-12-31 23:30 … 2026-11-30 23:30 UTC.
2. Volající každé transakce: `POST /wallet/gettransactionbyid` (`visible=true`), `raw_data.contract[0].parameter.value.owner_address`.
3. Pro každou adresu emitenta mimo základní T: TRC-20 transfery `/v1/accounts/{a}/transactions/trc20` (měsíční okna, totéž
   jako 0b). Sjednocení s událostmi 0b podle klíče (kind, tx, from, to, user, amount).
4. **Sonda úplnosti** (bod (i) kroku 0): nativní transakce `/v1/accounts/{a}/transactions` každé adresy T(·) v okně
   2018-12-31 23:30 … 2020-04-27 20:00 UTC; měsíc, kdy adresa volala kontrakt USDT (`TriggerSmartContract`) dřív, než je její
   první uložený TRC-20 transfer, = **mezera historie** endpointu trc20.

Výstupy `run/issuers.json`, `run/events_extra.json.gz`, `run/probe.json`, `run/fetch.log`; SHA-256 v `run/step0c.json`.

## 3. Rozhodovací pravidlo (pořadí)

1. **INVALID_RUN:** změněný frozen soubor, nesoulad SHA vstupů, nebo `recount_0c.py` ≠ MATCH (bez `|| true`; workflow selže).
2. **DATA_BLOCKED (předbrána):** 0 událostí `Issue`, ≥ 1 nevyřešený volající, chyba stahování, nebo sonda najde mezeru
   historie (§2.4). ⇒ USDT_TRON_FLOW **POZASTAVENO na datech** (ne NO-GO), N +0.
3. Dále přesně `gate()` kroku 0: DATA_BLOCKED (pokrytí) → **MAPPING_SUSPECT** (corr < 0,80 nebo |rel. chyba| > 0,10 nebo
   < 60 měsíců) → POWER_NO-GO (< 300 / < 75 epizod) → NO-GO_OVERLAP (|ρ_s| ≥ 0,5) → GO_PERF_PROTOCOL.
4. MAPPING_SUSPECT v kroku 0c je **konečný pro tuto mapu**: druhá oprava mapy se nedělá (§6, max 3 kola); hypotéza
   POZASTAVENA na datech do doložitelného zdroje dobové mapy. N +0.
5. GO_PERF_PROTOCOL ⇒ další krok = zmrazit výkonnostní protokol podle PROTOCOL.md kroku 0 §4.6 (nic se nespouští zde).

Popisně (bez vlivu): roční tabulka rel. chyby, počet emitentů a jejich první čas, Issue/Redeem počty, identita událostí.

## 4. Spuštění

    python3 -I research/usdt_tron_flow_step0c/audit_0c.py fetch   --outdir research/usdt_tron_flow_step0c/run   # jen Actions
    python3 -I research/usdt_tron_flow_step0c/audit_0c.py analyze --outdir research/usdt_tron_flow_step0c/run
    python3 -I research/usdt_tron_flow_step0c/recount_0c.py       --outdir research/usdt_tron_flow_step0c/run

Testy `tests/test_usdt_tron_flow_step0c.py` (6; mj. 0c stroj se základní mapou reprodukuje přesně krok 0). Žádný zápis do
produkce, žádné objednávky, bez merge/deploy/LIVE. Oponentura (ChatGPT/Dot) asynchronní, povinná až před sloučením.
