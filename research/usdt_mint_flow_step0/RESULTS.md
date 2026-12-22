# USDT_MINT_FLOW_1D — krok 0: výsledek

Protokol FROZEN `7e378c4` (před daty) → RUN_REQUEST `6e303a2` → Actions **51041980369** success → výstup `b92564a`.
Výhradně PAPER; žádné budoucí výnosy ani P&L se nepočítaly. N (DSR) +0 → 482.

| Brána (§6) | Hodnota | Práh | Stav |
|---|---|---|---|
| Pokrytí | 1,000 (2 526/2 526 dní) | ≥ 0,90 | ✔ |
| Podíl ΔS = 0 | 0,164 | < 0,20 | ✔ (blízko prahu — viz výhrady) |
| N_eff (TRUE dny, p80) | **519** (vývoj 410 / holdout **109**) | ≥ 300 / ≥ 75 | ✔ |
| ρ_s(g(D−1), r1 BTC) | **+0,029** | \|ρ\| < 0,5 | ✔ |
| ρ_s(g(D−1), r7 BTC) | **+0,197** | \|ρ\| < 0,5 | ✔ |
| Nezávislý přepočet (bez numpy) | MATCH | — | ✔ |

**Verdikt: GO_STEP0B** (síla i nezávislost na minulém výnosu BTC dostatečné na orientačních datech).

Popisně (nerozhoduje): epizody 312, Ø délka TRUE úseku 1,66 d; p70 776 (holdout 163), p90 225 (holdout 49); záporný růst
734 dní; medián |g| 0,043 %/den.

Data: DefiLlama `stablecoincharts/all?stablecoin=1` SHA-256 `d594b1d420e3d010…` (2017-11-29 … 2026-12-22); Binance Vision BTCUSDT 1d,
soubory/všechny CHECKSUM OK: 96 True.

## Výhrady
- DefiLlama není PIT (čas snímku v rámci dne a zpětné opravy nedoložené) ⇒ jen odhad síly; **výkon se z těchto dat nesmí počítat**.
- 16,4 % dní s ΔS přesně 0 (pod prahem 20 %) ukazuje na občas přenášenou hodnotu ⇒ další důvod pro on-chain PIT.
- ρ r7 +0,20: emise mírně následuje týdenní rally (očekávaný obrácený kanál), pod bránou.

## Další krok (0b, nic nespuštěno)
PIT vrstva z on-chain emisí USDT (Ethereum `Issue`/Tron mint přes veřejné RPC, čas bloku) — ověřit, že TRUE dny z on-chain
emise dávají N_eff ≥ 300/75; teprve pak zmrazit výkonnostní protokol (long BTCUSDT perp 24 h v TRUE dny vs. všechny platné
dny; náklady ×1/×2/×3, skutečný funding, DSR s N 482 + varianty, holdout 2025-01-01…2026-11-30). Oponentura ChatGPT/Dot
asynchronně (neblokuje 0b, blokuje merge/nasazení).
