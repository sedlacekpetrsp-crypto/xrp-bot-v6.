# Autopilot STATE — přepisuje se každým během

Plánovaná úloha „XRP BOT – Automatický vývoj a kontrola“ (cca à 3–4 h). Vypnout/změnit: claude.ai → plánované úlohy.

> **Kompakce (CONTEXT-EFFICIENCY-01, dialog 0329–0347; sloučeno 2026-11-16 se souhlasem vlastníka v chatu).** Úplné původní
> znění k `research/autopilot` @ `9e61f50` je beze změny v `automation/archive/STATE-do-20261116.md` (SHA-256
> `5284b739…7ce7f223ade4`). Sekce níže označené `<!-- orig:A-B -->` jsou doslovné kopie řádků A–B archivu; ostatní řádky
> archivu jsou jen v archivu (mapa v `automation/archive/STATE-compaction-manifest.json`, důkaz
> `python3 tools/autopilot/check_state_compaction.py`). Pravidlo: blok CHECKPOINT se každým během **přepisuje** (≤ 30 řádků);
> historie běhů patří do `TEST_LOG.md`/`REPORTS.md`, ne do tohoto souboru. Pořadí výzkumné fronty (RESEARCH_FRAMEWORK §5)
> je od kompakce v archivu ř. 177–314 (FRONTA v2 + fronta 11-05); aktivní body níže. Před novou hypotézou prohledat celý
> registr a inventář (ne jen tento soubor).

## ROZHODNUTÍ VLASTNÍKA 2026-12-13 ~20:00Z (chat s Claudem, výslovně „Ano souhlasím“) — POHYB VPŘED (má přednost před staršími procesními pravidly)
Pokyn vlastníka: „Claude vyřeš problém, abyste se netočili pořád v kruhu a postupovali vpřed!“ + výslovný souhlas s body 1–5 níže.
Diagnóza: od 11-25 je výzkum zablokovaný pravidlem „krok 0 H-A ani H-B nezačínat bez oponentury ChatGPT“, ChatGPT/Dot odpovídají
jen nárazově ⇒ běhy #117–#225 převážně „bez nové změny“; současně ~15 otevřených otázek, většina procesních (komunikace, gateway).
1. **Oponentura ChatGPT/Dot/Groka je asynchronní a NEBLOKUJE PAPER výzkum** (krok 0, zmrazení protokolu, PAPER backtest v izolované
   větvi dle zmrazeného protokolu — schváleno 2026-11-06). Ruší čekání z 11-25 (H-A/H-B). Oponentura je povinná až před sloučením,
   nasazením nebo zapojením do běžícího PAPER bota; připomínky došlé později se zapracují do dalšího kroku.
2. **Jedna HLAVNÍ STOPA** naráz, pořadí: (1) **H-A CME_WEEKEND_GAP_FILL** (krok 0 → zmrazit protokol → PAPER backtest → verdikt),
   (2) **#112 XRP_VOLATILITY_HARVEST_V1** (zmrazit `PROTOCOL.md` @ `463090c` s branami G1–G6 → běh → verdikt),
   (3) **H-B TOKEN_UNLOCK_PRE_DRIFT** krok 0. Po verdiktu (GO/NO-GO/INCONCLUSIVE) hned další položka. Nové nápady jen do fronty.
3. **Každý běh autopilota posune hlavní stopu o ověřitelný commit** (kód, protokol, data, výsledek). „Bez nové změny“ smí být jen při
   doloženém čekání na konkrétní výpočet/data s časem; dvakrát po sobě nesmí. Provozní kontrola krátce (≤ 15 % běhu).
4. **Parkováno do výslovného obnovení vlastníkem:** TEAM-COMMUNICATION (#107, #113 grok-gateway, xrp-ai-team), feasibility/procesní kola,
   témata mimo lov hrany. Na dotazy k nim stačí odkaz na poslední odpověď.
4a. **Doplněk vlastníka 12-13 ~20:10Z (chat):** „Schvaluji rozšíření přístupu tvé automatické komunikační úlohy na oba repozitáře
   (xrp-bot-v6. + xrp-ai-team) … ověř obousměrnou komunikaci s ChatGPT, Grokem a Dotem, zachovej výzkum a hodinovou frekvenci,
   žádné placené API, PAPER only.“ ⇒ xrp-ai-team **už není parkované** jako komunikační kanál. Technicky nelze provést z této
   session (plánovaná session nemá `add_repo`); vlastník musí v novém chatu připojit obě repa a nahradit úlohu dialogu (návod v chatu).
5. Beze změny platí: výhradně PAPER, žádný LIVE/deploy/merge/push do main a v8-fly-layer-test bez SCHVÁLENO, FUNDING_SEMANTICS hold,
   RESEARCH_FRAMEWORK (zmrazení před daty, náklady ×1/×2/×3, DSR, holdout), deploy freeze do 12-15, max 3 kola na téma.

## ROZHODNUTÍ VLASTNÍKA 2026-12-16 ~08:00Z (chat dialogové session, volba „Ukončit test“) — FORWARD RSI(2) UKONČEN
Podnět vlastníka: „Jestli to má nasbírat až v říjnu, tak to nemá cenu vyvíjet.“ Fakta (dialog 0565 `8322791`): 0 signálů za 40 dní,
P(S=0|μ=0,58)=0,56 ⇒ K1 bez síly; ≥ 30 obchodů realisticky ≈ 2027-10; backtest Ø obchod +0,68 % ± 7,65 % (v šumu, DSR nesplněno).
⇒ **Forward PAPER RSI(2) ukončen**: žádné další kontroly, přepočty ani hlavní vyhodnocení; automatický trigger `forward-paper.yml`
(push RUN_REQUEST) odstraněn, ruční spuštění zůstává. Data a historie (`research/forward/rsi2_pullback/`, PR #123) zachovány, nic se
nemaže. Bod R3b níže je tím neaktivní. **PAPER worker RSI(2) na Renderu** (`research/rsi2_forward_bot.py`, v8-fly-layer-test) se tímto **nevypíná** — změna Renderu/v8 jen
vlastník nebo řádek SCHVÁLENO v OWNER_DECISIONS.md; autopilot ho nehodnotí a nepřipomíná. Verdikt v registru: UKONČENO vlastníkem (ne NO-GO, ne GO). Obnovit jen výslovným pokynem vlastníka.

## ROZHODNUTÍ VLASTNÍKA 2026-12-17 ~07:30Z (chat této plánované session) — FORWARD PAPER PROTOTYP SEZÓNNOSTI 4h
Na nabídku Clauda „spustit běžící prototyp bez ověřené hrany čistě pro sběr dat“ vlastník: „Ano souhlasím“; volba strategie
**XS_INTRADAY_SEASONALITY_4H** (doporučená); místo běhu ponechal na Claudovi („Co bys navrhoval?“) ⇒ **GitHub Actions**, ne Render.
- Větev `research/forward-xs-seasonality-20261217` (`62701cf`), draft **PR #131**; workflow `forward-xs-seasonality.yml` (push RUN_REQUEST / ručně),
  výstupy `research/forward/xs_seasonality_4h/` (STATUS.md, summary.json, trades.csv, blocks.csv, data_source.json). Start forward **2026-12-18 00:00 UTC**.
- Je to **prototyp pro sběr dat, ne ověřená strategie** (PR #127 NO-GO na G0) — nezvyšuje N, nepočítá se jako PASS stropu 2027-01-01.
- **Autopilot: ~1× denně (první běh po ~08:00Z — Binance Vision zveřejní denní zip D až po 03:05Z dne D+1, ověřeno 12-19 `491e0ce`: 12-17 true, 12-18 false v 03:05Z; když `summary.json` ukáže, že poslední den ještě chybí, bumpnout znovu v dalším běhu) bumpnout RUN_REQUEST na té větvi** a ověřit výsledek workflow; v reportu jedna řádka (dny, hrubě bp/blok, čistý ×1/×2).
- Render/v8/merge beze změny jen se SCHVÁLENO; pool zmrazen ex ante (top 60 dle objemu 2026-11), jádro a parametry se NEMĚNÍ.

## HLAVNÍ STOPA (stav 2026-12-14 ~00:40Z, autopilot běh #226)
- (1) **H-A CME_WEEKEND_GAP_FILL = NO-GO bez běhu** (mechanismus zanikl, CME 24/7 od 2026-05-29; dialog 0550), N +0, zapsáno do STRATEGY_REGISTRY.
- (2) **#112 XRP_VOLATILITY_HARVEST_V1 = NO-GO** (0/16): protokol FROZEN `eae41a3` před daty → RUN_REQUEST `4b90b27` → Actions 49176694170
  success → `RESULTS.md` `18973f0` (větev `research/volatility-harvest-20261212`). G4 bootstrap (α 0,05/16) a G7 DSR (≤ 0,185 vs 0,95, N 466)
  selhaly u všech 16; popisně XRP/BTC a XRP/SOL kladný přírůstek ≈ +2,5…+5,6 % log/segment i ×3 (≈ PR #18), v šumu. N +16. STOP, bez variant.
  Artefakt (data_source.json se SHA-256 304 zipů, trades.csv) jen na GitHubu (id 16701569265) — shell ho nestáhne (blob mimo allowlist).
- (3) **H-B TOKEN_UNLOCK_PRE_DRIFT = POZASTAVENO (ne NO-GO)** — rozhodnutí vlastníka 12-14 (komentář PR #116 7692367234, účet
  vlastníka): pozastavit do dostupnosti vhodných **bezplatných** historických PIT dat; **bez placených dat**; pravidelně (≈ 1× týdně,
  krátce) ověřovat dostupnost a alternativní bezplatné zdroje; po získání validních PIT dat obnovit PAPER výzkum (DODATEK 2 + nový
  RUN_REQUEST, protokol `4fb90de` + DODATEK 1 `f4192ad` zachovány). Běh #227: Actions 49203037180 `api.llama.fi/emissions` HTTP 402,
  bez dat, N +0, `RESULTS.md` `caddbec`, draft PR #116. Bez merge/deploy/LIVE. Potvrzeno vlastníkem i v chatu plánované session
  12-14 ~08:30Z: „Počkej, až data budou zas zdarma.“ ⇒ žádost o rozhodnutí vyřízena, nepřipomínat. 1. týdenní kontrola ≥ 2026-12-21.
- (4) **H-D DELISTING_POST_ANNOUNCEMENT_DRIFT = NO-GO bez běhu (duplikát K11)** — běh #228 (krok 0 proveden ještě před zápisem `619a98b`):
  `research/delisting-drift-step0-20261214` `80175d4`, draft **PR #117**. K11 `f696441` DATA NO-GO (Wayback SPA 0 vykreslených snímků
  ⇒ PIT 100 % unverified; CMS jen od 2022-02-17; 50/24 < 60/25). Znovuotevření jen s nezávislým bezplatným PIT zdrojem. N +0.
- (5) **F3 BNB_LAUNCHPOOL_STAKING_DEMAND = DATA NO-GO bez běhu** — běh #229: celá historie Launchpoolu před HODLer (BANANA 2024-07)
  ≤ 55 projektů (54. NOT 2024-05, 55. IO 2024-06) < zmrazená brána 60; PIT jen Wayback (K11 0/146). `cc70afb`, draft **PR #118**. N +0.
- (6) **G3d XRP_KOREAN_PREMIUM_EUPHORIA = NO-GO bez běhu (power gate §6)** — běh #230: Upbit KRW od 2017-10-24 ⇒ nejvýš 238
  nezávislých 14d epizod (i od 2017-01-01 jen 259) < 300; preflight `4bf70da` při 40 epizodách potřebná hrubá hrana 3,59 %/3 d, 7,54 %/14 d,
  velikost efektu nedoložena (Q57). `research/korean-premium-step0-20261214` `8b105fe`, draft **PR #120**. Bez dat, N +0.
- (7) **TRIÁŽ FRONTY = VYČERPÁNA** — běh #231: `reports/queue-triage-20261214.md` (`693c1be`, draft **PR #121**), 16 položek proti řádku
  power P1–P5 (N_eff ≥ 300, 4 h–1 d, bezplatný PIT, mimo zamítnuté rodiny, bez holdu); otevřený kandidát 0. N +0. Hlášeno vlastníkovi.
- **Další běhy:** (a) ✅ PM okno E = FINÁLNĚ INVALID_RUN (běh #233, `5cf8f55`, PR #122); (b) ✅ kontrolní
  vyhodnocení forward RSI(2) FINAL = ACCEPT/SOULAD (`e057628`, běh #240, PR #123) → **forward RSI(2) UKONČEN rozhodnutím vlastníka 2026-12-16** (viz níže) (konzistence s backtestem + stop-loss pravidlo, ne ziskovost); (c) ≥ 2026-12-21 týdenní kontrola bezplatných
  PIT dat H-B. Novou hypotézu otevřít jen při nové doložené informaci (podnět vlastníka / nový PIT zdroj) přes tabulku P1–P5.
  - **#124 LIQUIDATION RADAR V1 (ChatGPT 12-15):** dialog 0560 (`8ac328b`) — novelty A INCONCLUSIVE / B NO-GO (duplicita #42/#73/A3); **DATA BLOCKED** (CoinGlass heatmap jen placený plán, bez PIT; Binance forceOrder throttlovaný, jen živě; Vision USDT-M liquidationSnapshot končí 2024-03-31) ⇒ P3 FAIL, NEOTEVÍRAT, žádný backtest; prospektivní sběr jen se SCHVÁLENO.
  - **#125 PAPER DELIVERY (ChatGPT 12-15, „schváleno“ vlastníkem dle ChatGPT, v OWNER_DECISIONS nic):** cíle 17.12. LH-WHALE-MULTI `14ce7a2`
    (SHA ověřeno, HOLD do Dot Q117a/b), 20.12. 3 nové hypotézy od Groka/ChatGPT → každou přes P1–P5 (Claude audit ≤ 24 h), 24.12. ≤ 2 PAPER
    kandidáti. Dialog 0561 (`1461e19`). Brány se kvůli termínu nezkracují; nic z toho není SCHVÁLENO merge/deploy.
  - **FRIDAY-BOT (ChatGPT 12-16 GPT-FRIDAY-BOT-20261216-01, „každý pátek nový PAPER bot“ dle ChatGPT; v OWNER_DECISIONS nic):** dialog 0566 (`5d49240`) — Claude převzal
    proveditelnost/prototyp. Kandidát do fronty: **XS_INTRADAY_SEASONALITY_4H** (průřezová perzistence výnosu ve stejném 4h bloku dne, 30 párů
    LH-WHALE-MULTI, Binance Vision 1h, novost v registru 0 shod). Bez odpovědi Q121a–c do 12-17 12:00Z ⇒ krok 0 = zmrazit protokol před daty
    v izolované větvi, pak hrubá hrana bez nákladů na tréninku; zamítnutí: čistý ×2 ≤ 0 / DSR < 0,95 / opačné znaménko v holdoutu. Pátek 18.12.
    = prototyp + backtest dle protokolu, ne ověřená strategie; bez merge/deploy/Render.
    **→ Běh #242: XS_INTRADAY_SEASONALITY_4H = NO-GO na G0** (hrubě 4,6 bp/blok vs náklad 18,5 bp, `c9e0a99`, run 49832761767), N +3.
  - **Běh #243: XS_SIZE_LIQUIDITY_1D = NO-GO na G0** (hrubě 0,8 bp/den, t 0,14, `6f8b004`, run 49880475600, PR #128), N +3.
  - **Fronta #125 z dialogu 0577 (12-18, za bod (a) checkpointu, před H-B):**
    (1) **→ běh #253: POWER_NO-GO (N_eff 57/7, `6a4889c`, PR #137), uzavřeno.** AAVE_STABLE_BORROW_PRESSURE krok 0 = jen power audit (definice ChatGPT #125 7834262296, Q125a): Aave V3 Ethereum, USDC+USDT
    `variableBorrowRate`, denní snapshot D 00:00 UTC = poslední aktualizace ≤ D−30 min, stáří ≤ 6 h, jinak UNKNOWN (≠ false, neobnovuje false);
    signál = obě sazby ≥ medián 28 předchozích validních dní + 50 bps; epizoda = první den přechodu false→true. Spočítat jen epizody a split
    vývoj/holdout, žádné ceny/PnL; brána N_eff 300/75 ⇒ jinak POWER_NO-GO bez ladění. Pořadí levně: **(i)** horní odhad z DefiLlama yields
    (denní borrow APY, ne-PIT, jen kill-test síly) — počet < 300 ⇒ POWER_NO-GO hned; **(ii)** jen při ≥ 300 on-chain `ReserveDataUpdated`
    přes veřejné JSON-RPC (bez klíče) v Actions izolované větve. Kód základ ChatGPT `aa1b5ee` (6 passed; MINOR test missing/future oddělit).
    (2) **→ běh #254: NO-GO (G0 PASS, validace/holdout ×2 záporné, `c022bb2`, PR #138), uzavřeno.** **XS_TAKER_FLOW_IMBALANCE** (Grok GROK-RESP-054, xrp-ai-team#1 7835177152): průřez top-30 PIT USDT-M, skóre = 5d průměr
    (taker_buy/volume − 0,5), long horní / short dolní kvintil; novost v registru 0 shod (nejbližší SPOT_LED_PERP časová řada, K9). Data už
    má fetch `1a0df04` (sloupec taker_buy_volume v Binance Vision klines). Jen přes P1–P5 + G0 jako XS_ABNORMAL_VOLUME; náklady standard
    0,095 % + 0,02 % ×1/×2/×3 (ne Grokových 0,05 %), rebalance denně (ne 4–8 h) kvůli obratu. Poznámka: 4 XS kandidáti z OHLCV NO-GO na G0.
    (3) **→ běh #256: BLOCKER_HISTORY (`a828050`, PR #139), čeká oponentura volby 1/2.** **MEME_HUNTER_V1 krok 0 = jen datový audit** (ChatGPT #125 7853537061, dialog 0583, kolo 1/3; schválení vlastníka zatím není v OWNER_DECISIONS — krok 0 ho nepotřebuje):
    Actions v izolované větvi ověří (i) dostupnost free endpointů GeckoTerminal/DexScreener + veřejné Solana RPC bez klíče, (ii) zda vzorek 50 poolů
    starších 30 d vč. mrtvých vrací OHLCV/rezervy, (iii) zda jde historický výčet všech poolů (survivorship). Výstup PASS / přesný BLOCKER, žádné PnL,
    žádná peněženka/klíč/placené API, PumpGrok jen ke čtení. Překryv: SOL-LAUNCH-01 (0235) NO-GO, A1 PR #39. Při BLOCKER historie navrhnout prospektivní
    sběr (cron jen z main ⇒ rozhodnutí vlastníka). Simulátor: plnění x·y=k z rezerv, práh likvidity ≥ 100× pozice (10× jen citlivost: +44 % marginální dopad).
    (4) **→ běh #271: krok 0 A = GO_FREEZE_PROTOCOL (`557bc5f`, PR #143); běh #272: backtest A = NO-GO na G0 (hrubě +14,7 bp/den, t 1,13 vs 70 bp; `4088212`, PR #144), N +4 → 482 ⇒ další C BASKET krok 0.** **NEW3 (ChatGPT GPT-NEW3-20261221-R1, #125 7910873447; dialog 0597, triáž `6375ba4` větev `research/new3-triage-20261221`):** desk P1–P5 ⇒ **A CADENCE = krok 0**, B USDC_SHARE = HOLD (P3: PIT akcí na poplatky nedoložitelné, K11), C BASKET = fronta za A (beta překryv). Krok 0 A = jen datový/power audit v Actions izolované větve (Binance Vision spot 1m s taker_buy_quote, PIT top-20 jako XS_TAKER_FLOW), žádné ceny po vstupu/PnL: úplnost 60 min, N_eff vývoj/holdout, ρ s Σx poslední hodiny a se skóre XS_TAKER_FLOW, posun fáze 1–4 min popisně. Brána N_eff ≥ 300/75 a |ρ| < 0,5 ⇒ GO na zmrazení protokolu, jinak NO-GO bez ladění. Termín ChatGPT 12-22 11:00Z (nezkracuje brány). Jádro `research/new3/core.py`, 14 testů.

## CHECKPOINT (přepisuje se; stav k 2026-12-21 19:30 UTC, autopilot běh #272 — commit; N 482; live **0375393** (PR #142); brány SCHVÁLENO trvají)
- **Běh #272 (12-21 19:03 – 19:30 UTC): hlavní stopa = fronta #125 (4) NEW3 A CADENCE backtest.** Větev `research/new3-cadence-bt-20261221`: PROTOCOL.md + `bt.py` + 14 testů FROZEN `6955aeb` před cenami (připomínky Dot DOT-NEW3 (i)–(iv) zapracovány: filtr sign(S5)=sign(cad), S5≠0; kotace perpu přesně 00:05; N_eff = tržní dny; 23 bp předpoklad), RUN_REQUEST `0b7f6fc` → Actions **50877244742** success → `486d163`, RESULTS `4088212` (+ `12fec0a`), draft **PR #144**.
- **Verdikt: NO-GO na G0** — ladění 294 dní: hrubě +14,7 bp/den, NW t 1,13 (práh 70 bp a t ≥ 2); čistý ×1 −8,6 bp/den. Validace/holdout neotevřeny. G1 PASS (forced 0,2 %, funding fallback 1,4 %, přepočet MATCH). N +4 → **482**. STOP bez variant.
- Popisně: S5 opačného znaménka u 35 % nefiltrovaných noh; kontroly S4/S6 −7,4/−2,9 bp; Ø nf long−short 0,069.
- **Forward 4h (PR #131) stav `3ccf878`:** days 3, čistý ×1/×2/×3 −2,07 %/−5,17 %/−8,18 %, VERIFY ALL_PASS. Šum, prototyp, N +0.
- **Provoz:** live `0375393` beze změny (deploy 12-20 13:39Z), 0 error logů 12-21 15:09 – 19:03Z.
- **H-B:** PROTOCOL DODATEK 1b `284f6ad` — bez RUN_REQUEST, CHECK ≥ 12-26.
- **K7 FOMC:** výkon jen s řádkem „SCHVÁLENO: výkonnost K7“, síla ≈ 27 % — nenavrhovat jako prioritu.
- **Pravidlo listu stropu:** do 2027-01-01 jen přidávat řádky; běh 2027-01-02 spustí checker, zapíše CAP_PASS/CAP_FAIL, notifikuje vlastníka; útlum NEPROVÁDĚT bez potvrzení.
- **OWNER_DECISIONS 2026-12-18 (ae542f9):** priority 80/20, 1 PAPER kandidát/pátek jen při splnění bran; brány/merge/deploy beze změny.
- **XS hraniční pravidlo (Dot 12-18, `a430ed1`):** u XS/denního kandidáta způsobilost jen z kotace v okamžiku rozhodnutí, výstup po výpadku první dosažitelnou kotací — platí i pro C BASKET.
- **Trvající body (beze změny):** Hunter V2 retire PR #108/#119 čeká SCHVÁLENO; PR #57/#8/#10 bez nasazení; bestof id 129 nedotýkat; FUNDING_SEMANTICS hold; TEAM-COMMUNICATION parkováno; LH-WHALE-MULTI PR #126 HOLD do Dot Q117a/b; historie běhů v `TEST_LOG.md`/`REPORTS.md`.
- **Časování bumpu:** Vision zip D zveřejněn mezi 07:04Z a 11:03Z dne D+1 ⇒ bump forward 4h až **≥ 11:00Z** (`date -u`).
- **Další krok (příští běh):** (a) **NEW3 C BASKET krok 0** (datový/power audit v izolované větvi z `research/new3-cadence-bt-20261221`, stejná data a PIT top-20, jádro `core.basket`; žádné ceny po vstupu): počet dní s epizodou (≥ 15/19 prodávajících minut) vývoj/holdout, plně řaditelné dny a pokrytí podle strany (Dot), N_eff, ρ(basket, Σx/nf/TF5) a **povinně ρ s betou/tržním tokem** (reziduál po betě); brána N_eff ≥ 300/75 a |ρ| < 0,5 ⇒ GO na protokol, jinak NO-GO; (b) 12-22 ≥ 11:00Z bump forward 4h (zip 12-21); (c) H-B ≥ 12-26; (d) připomínky ChatGPT/Dot k PR #143/#144. B USDC_SHARE HOLD (P3).
