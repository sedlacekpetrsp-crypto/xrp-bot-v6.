# HUNT desk 2026-12-24 večer (autopilot běh #290) — P3 probe vlna 2 + triáž P1–P5

Důvod: desk #287 (`2c418bd`) skončil 0/6 se závěrem „nová hypotéza jen s novým bezplatným PIT zdrojem“. Tento běh proto
hledal **nové zdroje mimo zamítnuté rodiny P4** a ověřil je z GitHub Actions (jen HTTP status/délka, tělo se neukládá, N +0).

Probe: větev `research/p3-host-probe-20261224`, kód `0527523`, Actions **51649630985** success, výsledek `b721453`
(`research/p3_host_probe/probe_result_wave2.json`).

| Zdroj | HTTP | Bajty | Poznámka |
|---|---|---|---|
| hub.snapshot.org/graphql (POST, 1 nejstarší návrh) | 200 | 101 | JSON odpověď velikosti 1 záznamu |
| data.gharchive.org (hodinový dump 2015-01-01 15h) | 200 | 3 844 072 | gzip |
| ethereum-rpc.publicnode.com (eth_blockNumber) | 200 | 46 | |
| beaconcha.in/api/v1 | **401** | 0 | vyžaduje klíč |
| api.llama.fi/protocols | 200 | 10 000 552 | |
| ipfs.io gateway | **429** | 0 | throttling |

## Triáž (řádek P1–P5 beze změny proti #287)

| # | Kandidát | Mechanismus | Brány | Výsledek |
|---|---|---|---|---|
| E1 | **SNAPSHOT_GOVERNANCE_VALUE_ACCRUAL** — schválený off-chain návrh DAO měnící tok hodnoty k tokenu (buyback/burn/fee switch/revenue share/snížení emisí) ⇒ drift tokenu 24 h po uzavření hlasování | omezená pozornost: výsledek je veřejný, ale ekonomický dopad se do ceny promítá pomalu; výsledek hlasování je známý přesně v čase `end` | P2 ✔ konkrétní; P3 **podmíněně ✔** (hub 200; `created`/`end` nastavuje server, návrh nese IPFS CID; ipfs.io 429 ⇒ krok 0 ověří jinou bránu nebo stačí hub); P4 ✔ (žádná zamítnutá rodina; nejblíž listing/attention — jiná událost); P5 ✔; P1 **neznámé** ⇒ změří krok 0 | **KANDIDÁT na krok 0** |
| E2 | GITHUB_DEV_ACTIVITY_XS přes GH Archive | pozornost vývojářů | P3 nyní ✔ (PushEvent `created_at` = čas pushe, PIT od 2011) — opravuje P3 FAIL D1; ale P1 ✘ (týdenní/měsíční jev, ne 4 h–1 d) a mapování mince→repo s přežitím; P2 slabé | NO-GO (fronta jen při novém mechanismu) |
| E3 | ETH validator entry/exit queue ⇒ ETH 1 d | tlak nabídky stakingu | P3 ✘ (beaconcha.in 401; historická fronta z veřejného RPC exekuční vrstvy nedostupná) | NO-GO |
| E4 | TVL šok DeFi tokenů (DefiLlama protocols) | tok kapitálu do protokolu | P3 ✘ (historie TVL se zpětně přepočítává, není PIT — stejný důvod jako H-B) ; P4 blízko on-chain aktivita | NO-GO |

## Krok 0 E1 — zmrazená zadání (před jakýmikoli daty; jen datový/power audit, žádné ceny po události, žádné PnL)
- Zdroj: hub.snapshot.org GraphQL, návrhy `state=closed`, `end` ∈ [2021-01-01, 2026-11-30].
- Událost: název návrhu odpovídá ex-ante regexu (case-insensitive) `buyback|buy-back|burn|fee switch|revenue shar|fee shar|emission(s)? (cut|reduc)|reduce emission` **a** vítězná volba = první volba (typ `single-choice`/`basic`) s většinou hlasovací síly.
- Univerzum PIT: token prostoru má spotový pár XXXUSDT na Binance s klines v Binance Vision v den `end` (mapování prostor→symbol se zmrazí v kroku 0 před výpočtem počtů, ze `strategies[].params.symbol`; neshody = UNKNOWN, ne doplňovat ručně).
- Deduplikace: 1 událost na token za 7 dní (první). Split vývoj = `end` < 2025-01-01, holdout = zbytek.
- Brány: N_eff ≥ 300 vývoj / ≥ 75 holdout; ≥ 95 % událostí s `created`, `end` a IPFS CID; jinak **POWER_NO-GO / DATA_NO-GO bez ladění regexu**.
- Strop 3/den: 12-24 už 2/3 ⇒ krok 0 E1 se otevírá nejdřív v běhu 12-25 (počítá se do 12-25).

N +0. Bez merge/deploy/LIVE.
