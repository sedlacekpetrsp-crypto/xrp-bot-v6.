# USDT_PEG_PRESSURE_1D — krok 0: PIT datový/power/překryvový audit (bez budoucích výnosů) — FROZEN

Stav: **FROZEN 2026-12-25 (čas commitu tohoto souboru) před jakýmkoli stažením nebo výpočtem nad daty stablecoinových párů.**
Výhradně PAPER výzkum, autopilot běh #294 (Claude), HUNT-DAILY 1. nová hypotéza dne 2026-12-25. N (DSR) +0, průběžně 485.
**Žádný budoucí výnos, žádný P&L, žádná cena BTC po okamžiku rozhodnutí.**

## 0. Hypotéza a novost

**Mechanismus.** Cena USDT vůči jiným USD stablecoinům na Binance spot (USDC, BUSD, TUSD, USDP/PAX, FDUSD) je tržní cena
okamžité poptávky po USDT jako burzovním kolaterálu. Emise USDT (mint) i arbitráž mají zpoždění (KYC, bankovní převody,
dávková emise), takže náhlý **nárůst prémie USDT** nad jeho vlastní nedávnou úroveň = neuspokojená poptávka po kolaterálu
k nákupu kryptoaktiv, která se do cen promítne s odstupem ≤ 1 den. Opačně náhlý pokles = odliv/odkupy. Kandidát na
výkonnostní test: long BTCUSDT perp 24 h po dni s nárůstem prémie (krok 0 nic z toho nepočítá).

**Novost (prohledán registr, inventář 110, IDEAS, dialog):** 0 shod pro USDC/BUSD/TUSD/FDUSD/USDT peg/prémie stablecoinu.
Nejbližší rodina **„poptávka po USDT“** = USDT_MINT_FLOW_1D (uzavřeno, holdout 71 < 75) a USDT_TRON_FLOW_1D (výkon NO-GO na
G0, N +3). Liší se zdrojem informace (tržní cena poptávky na burze, ne on-chain emise; cena předbíhá emisi). Není to
„prémie mezi burzami“ (P4): obě nohy jsou na téže burze, měří se cena jednoho aktiva (USDT) vůči jiným USD aktivům.
**Multiple testing (předem):** pokud se kandidát dostane k výkonu, DSR počítá celou rodinu (MINT, TRON = 3 pokusy, tento + jeho
varianty) navíc k N 485.

## 1. Data (pevně předem; stahuje jen GitHub Actions)

- Binance Vision spot **1m klines**, měsíční zipy `data/spot/monthly/klines/{PAIR}/1m/{PAIR}-1m-{YYYY-MM}.zip` + `.CHECKSUM`,
  měsíce 2018-12 … 2026-11, páry **P = {USDCUSDT, BUSDUSDT, TUSDUSDT, USDPUSDT, PAXUSDT, FDUSDUSDT}** (pevný seznam, nic se
  nepřidává podle výsledku). HTTP 404 = pár v daném měsíci neexistuje (není chyba). Jiná chyba po 3 pokusech ⇒ DATA_BLOCKED
  (mechanika, opakovatelné bez změny definic). Nesoulad SHA-256 s CHECKSUM ⇒ DATA_BLOCKED. SHA-256 všech zipů do `sources.json`.
- BTCUSDT spot 1d (jen pro bránu překryvu, minulé výnosy): `research/usdt_mint_flow_step0/run/btc_1d.csv.gz` zkopírováno beze
  změny, SHA-256 `b773893ed64f1da53d6c782252343725bbd51a21041992d59e9c6b9867cf8eaf` (Vision, krok 0 USDT_MINT; 2018-12-01 … 2026-11-30).

## 2. Denní hodnota (PIT, exaktní aritmetika)

Pro pár p a den x (UTC): řádky 1m s `open_time` v x. **Platný den páru:** ≥ 1296 řádků (90 % z 1440).
c_med(p,x) = **dolní medián** zavíracích cen (prvek s indexem ⌊(n−1)/2⌋ po vzestupném seřazení; vždy skutečně kótovaná cena).
Y(p,x) = 10⁸ · (1 − c_med) jako celé číslo (c_med má ≤ 8 desetinných míst) = prémie USDT v jednotkách 10⁻⁸ (≈ 1 − c ≈ 1/c − 1,
chyba 2. řádu < 10⁻⁶ relativně; stejná definice pro všechny páry, cena páru = USDT za 1 jednotku stablecoinu).
**Odchylka páru:** z(p,x) = Y(p,x) − průměr Y(p, x−7 … x−1) přes platné dny (nutné ≥ 5 platných ze 7), jinak z(p,x) neexistuje.
**Signál:** s(x) = medián z(p,x) přes páry s existujícím z (≥ 1 pár; při sudém počtu průměr dvou prostředních). Vše jako
`fractions.Fraction` (žádná chyba zaokrouhlení; poučení z USDT_MINT 0b pokus 3).

## 3. Stav a epizody

Rozhodnutí v den D 00:00 UTC používá jen s(D−1) (den D−1 je ukončen). TRUE(D): s(D−1) > 0 **a** s(D−1) ≥ 80. percentil
(lineární interpolace) hodnot s(D−366 … D−2) s ≥ 300 platnými; jinak FALSE; bez s(D−1) nebo historie = UNKNOWN.
Epizoda = přechod FALSE → TRUE (UNKNOWN neresetuje předchozí stav); přiřazení vývoj/holdout podle dne začátku.
Období D ∈ [2020-01-01, 2026-11-30], **vývoj D ≤ 2024-12-31, holdout 2025-01-01 … 2026-11-30** (shodně s rodinou).
Popisně: TRUE dny, průměrná délka TRUE úseku, počty pro percentil 70 a 90, počet párů přispívajících k s po rocích,
podíl dní s jediným párem, podíl s = 0, platné dny po párech.

## 4. Rozhodovací pravidlo (pořadí, zmrazeno)

1. **INVALID_RUN:** `FROZEN.sha256` nesouhlasí, nebo nezávislý přepočet `recount.py` (jiná implementace z uloženého
   `daily_pairs.csv.gz`) ≠ MATCH: epizody celkem/vývoj/holdout, TRUE dny a platné dny přesně; n_rho přesně; ρ s tolerancí 1e-9
   (exaktní Fraction ⇒ shodná pořadí). Workflow končí chybou, žádné `|| true`.
2. **DATA_BLOCKED:** platné stavy < 90 % dní období, nebo n_rho < 0,9 × platných stavů, nebo podíl s(D−1) = 0 mezi platnými
   ≥ 0,20 (degenerovaný tick), nebo chyba stažení/CHECKSUM.
3. **POWER_NO-GO:** epizody < 300 celkem **nebo** < 75 v holdoutu ⇒ uzavřít, N +0, bez ladění percentilu/okna/párů.
4. **NO-GO_OVERLAP:** max(|ρ_s(s, r1)|, |ρ_s(s, r7)|) ≥ 0,5 (Spearman přes platné stavy; r1 = ln C(D−1)/C(D−2),
   r7 = ln C(D−1)/C(D−8) BTCUSDT) ⇒ uzavřít, N +0.
5. **GO_PERF_PROTOCOL:** jinak ⇒ další krok = zmrazit výkonnostní protokol (long BTCUSDT perp D 00:00 → D+1 00:00 v TRUE dny
   vs všechny platné dny; náklady standard 0,095 % + 0,02 % ×1/×2/×3; skutečný funding; HAC/blokový bootstrap; DSR s N 485 +
   rodina §0; holdout jen jednou). Tento krok nic z toho nespouští.

Žádné secrets, žádné placené API, žádné objednávky, žádný zápis do produkce. Spuštění (Actions):

    python3 -I research/stable_peg_step0/audit.py run --outdir research/stable_peg_step0/run
    python3 -I research/stable_peg_step0/recount.py --outdir research/stable_peg_step0/run
