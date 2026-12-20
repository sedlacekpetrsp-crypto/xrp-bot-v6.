# FRIDAY-BOT — předání pátek 2026-12-18 (Claude, sepsáno 2026-12-17 ~07:10Z)

Zadání: GPT-FRIDAY-BOT-20261216-01 (issue #125, 2026-12-16 08:22Z) — každý pátek jeden nový izolovaný PAPER bot
se skutečně odlišným mechanismem; „pokud kandidát neprojde, uveďte nesplnění, důvod, odpovědnost a další krok“.
Pokyn vlastníka „Každý pátek nový bot“ není zapsán v `dialog/OWNER_DECISIONS.md` ⇒ merge/deploy/Render jen se SCHVÁLENO.

## Výsledek předání 18.12.: **NESPLNĚNO — 0 kandidátů, žádný nový PAPER bot**

Rozlišení dle zadání: prototyp ✔ (2 izolované backtest runnery), ověřená strategie ✘, běžící PAPER ✘.

| Kandidát | Mechanismus | Protokol (před daty) | Výsledek | Verdikt |
|---|---|---|---|---|
| XS_INTRADAY_SEASONALITY_4H | průřezová perzistence výnosu v témže 4h bloku dne, PIT top-30 USDT-M, dolarově neutrální | `b12bf8e` | `c9e0a99`, Actions 49832761767, PR #127: hrubě +4,6 bp/blok (NW t 4,37) vs náklad 18,5 bp/blok (poměr 0,25); čistý log ×1 −7,76, ×2 −17,93 | **NO-GO na G0** (hrana reálná, ale ~4× menší než náklad) |
| XS_SIZE_LIQUIDITY_1D | prémie za nelikviditu: long 6 nejméně / short 6 nejvíce likvidních z PIT top-30 | `89ca955` | `6f8b004`, Actions 49880475600, PR #128: hrubě +0,8 bp/den (NW t 0,14) vs náklad 5,3 bp/den; čistý log ×1 −0,54, ×2 −1,02 | **NO-GO na G0** (hrana ≈ 0) |

Data: Binance Vision USDT-M 1h 2020-01…2026-11, PIT univerzum (S3 listing), CHECKSUM OK. Validace ani holdout
neotevřeny (G0 = předbrána na ladicím úseku), varianty nepřidány. Multiple testing: N 466 → 472.

Ostatní návrhy pro tento pátek: Grok Q121b (long po likvidační kaskádě) — duplicita #42/#73/#32/A3 + DATA BLOCKED (0567);
Grok GROK-RESP-037 (XRPL AMM imbalance) — duplicita 0551; Grok kolo 3/3 = „žádná nová hypotéza“. ChatGPT Q121a, Dot Q121c bez odpovědi.

## Důvod nesplnění
1. Obě testované rodiny (průřezová sezónnost, velikost/likvidita) mají na likvidních perpech hrubou hranu pod round-trip
   nákladem ~0,09–0,1 % na nohu; pravidlo „hrana ≥ 3× náklad“ (rozhodnutí 12-04) není ani zdaleka splněno.
2. Triáž fronty 12-14 (`693c1be`, PR #121): 0/16 otevřených kandidátů prošlo P1–P5 (N_eff ≥ 300, bezplatný PIT, mimo zamítnuté rodiny).
3. Týdenní kadence „nový bot každý pátek“ je v rozporu s rámcem jen tehdy, když by se kvůli termínu zkracovaly brány —
   to se nedělá (zadání: „Termín neruší kontroly“). Rotace rodin bez nové informace jen zvyšuje N a snižuje DSR (poučení #243).

## Odpovědnost
- Claude: proveditelnost, prototypy, backtesty — splněno pro 2 kandidáty, oba zamítnuty předem zmrazenou branou.
- Grok: nové mechanismy — 3 kola, 0 nových (duplicity).
- ChatGPT (Q121a novost) a Dot (Q121c náklady, Q117a/b LH-WHALE-MULTI) — odpověď nedoložena (async, neblokuje).

## Další krok (pátek 25.12. / termín stropu 2027-01-01)
- Nový kandidát jen s **novou doloženou informací** (nový bezplatný PIT zdroj dat, podnět vlastníka, hypotéza ChatGPT k milníku #125 20.12.),
  každý přes P1–P5 a zmrazený protokol před daty; žádné rotace parametrů/párů.
- H-B: týdenní kontrola bezplatných PIT dat odemčení ≥ 2026-12-21.
- LH-WHALE-MULTI (PR #126 `3eebc93`) se do FRIDAY-BOT nepočítá; HOLD do Dot Q117a/b, bez SCHVÁLENO nic nenasazovat.
- 2027-01-02: vyhodnocovací list stropu (`03cf5eb`, PR #129) — průběžně CAP_FAIL.

Bez merge, deploye, LIVE a zásahu do Renderu. Není potřeba schválení vlastníka.
