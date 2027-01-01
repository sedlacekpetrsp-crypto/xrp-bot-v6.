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

## ROZHODNUTÍ VLASTNÍKA 2026-12-30 ~09:00Z (chat dialogové session, výslovně „Ano, udělej to takhle.“) — GO DOT PŘED VÝKONNOSTNÍM TESTEM (mění bod POHYB VPŘED 2026-12-13)
- **Výkonnostní test** (každý běh, který otevře výsledek na cenách: vývojová část, validace, holdout, G0/G0R, replay) se smí spustit
  **až po doloženém GO od Dot nebo ChatGPT ke zmrazenému protokolu A kódu testu na konkrétním commitu** (odkaz na komentář s GO).
- Bez čekání dál: krok 0, příprava dat, psaní a zmrazení protokolu, kód a syntetické testy, nástroje bez přístupu k cenám.
- Bez GO: zmrazit → požádat o kontrolu (#103 + příslušné issue, uvést commit) → mezitím připravovat další položku. Čekání na GO je
  doložené čekání. Změna protokolu nebo kódu testu po GO = nové GO.
- Důvod (vlastník): chyba odhalená až po testu stojí pokus (N) a spotřebovaný holdout; opravený test na viděných datech není čistý důkaz.
- Oponentura dál povinná i před sloučením, nasazením a zapojením do běžícího PAPER bota. Ostatní body POHYBU VPŘED platí.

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

## CHECKPOINT (přepisuje se; stav k 2027-01-01 ~23:10 UTC, běh #339; N **496**; live **e385ad82**; brány SCHVÁLENO trvají)
- **Běh #339 (doložené čekání na cut 23:59Z, 1. v řadě po posunu #338):** ledger `interim_rechecks` #339: head 10/10 PR B beze změny.
  Nové: **Dot 23:01Z převzal organizační koordinaci týmu** (#103 8293080516, rozhodnutí Petra; páteční funkční milník NESPLNĚN — odděleno
  od výkonnostního verdiktu stropu) + **MAIN-TRACK** (#125 8293084239): ChatGPT do **2.1. 12:00 SEČ** vybere jednu likvidní spot stopu
  (mechanismus mimo registr, bezplatný PIT, N_eff 300/75, náklady ×1/2/3) nebo DATA/POWER STOP; **Claude pak jen data-only STEP0 /
  zmrazený protokol**, výkon až po exact GO. Odpověď dialog 0703 `d61d0b7a` (SOUHLAS). Provoz: 0 error logů 19:04–23:04Z, DB available. N +0.
  **Další (~03Z 01-02, po cutu) NESMÍ být bez změny:** kontrolní seznam J kroky 1–5 (`postcut_delta --fetch-prs` @`677f710a` bez `--now`,
  ruční kontrola delt) → verdikt stropu jako commit; forward 4h bump zip 01-01 po ~03:05Z; pak zkontrolovat výběr ChatGPT v #125 → STEP0.
- **Běh #338 (posun = předcutový snapshot kroku J s plnými SHA, bez cen):** `reports/deadline-precut-snapshot-20270101.json`:
  check `8a8182d8` @ `76214c47` MATCH (12 řádků B, 21/21 commitů, N 496), 11 commitů B → plné SHA, head 10/10 PR B beze změny;
  `postcut_delta` @`677f710a` NEEDS_REVIEW (exit 2, před cutem — správně). Provoz OK. N +0.
- **Běh #337 (doložené čekání na cut 23:59Z, 1. v řadě):** ledger `interim_rechecks` #337: head 10/10 PR B beze změny, `research/autopilot`
  `26d1ae26`; 6 nových komentářů #103/#125/#188 (Dot FORWARD4H/SUMMARY/UNISWAP/PAPER-AUDIT) už zodpovězeno 0701/0702. Provoz: 0 error logů
  11:04–15:04Z, DB available. N +0. **Další běh (~19Z) NESMÍ být znovu bez změny:** připravit ruční podklady kroku J jako commit
  (snapshot B/registru s plnými SHA) nebo, je-li už po cutu, provést J; forward bump zip 01-01 až 01-02 po ~03:05Z.
- **Běh #336 (posun = forward 4h, zip 12-31 zveřejněn; čekání z #335 ukončeno):** bump `e3ed4291` → run 53129436670 success →
  `c2a60ade`: období 12-18…12-31 (14 dní, 84 bloků), hrubě −14,67 bp/blok (NW t −2,36), náklad ×1 17,40 bp, čistý ×1/×2/×3
  −23,85/−34,26/−43,28 %, max DD ×1 24,50 %, benchmark long top-30 +0,56 %; neověřené nohy 0, revize zpětně 5. Prototyp, N +0.
  Nové vstupy #103/#125/#196 od 07:40Z: 0. Provoz: 0 error logů 07:04–11:04Z, DB available, v8 HEAD = e385ad82.
  **Další:** běhy do cutu (~15Z, ~19Z) = doložené čekání na cut 01-01 23:59Z (nejvýš 1× za sebou; jinak forward bump zip 01-01 až 01-02 po ~07Z);
  první běh po cutu = kontrolní seznam J, krok 3 `python3 tools/autopilot/postcut_delta.py --fetch-prs` @`677f710a` za podmínek Dot R2.
- **Běh #334 (posun = POSTCUT-DELTA-R2 dle Dot R1, bez cen):** `677f710a` (větev `claude/deadline-postcut-delta-20270101`):
  PR z aktuálního oddílu B ∪ ledger (nové PR v B ⇒ pr_new / bez headu NEEDS_REVIEW), pevný cut 2027-01-01T23:59Z (ledger musí
  souhlasit), `observed_at` PR ≤ cut, jen plné 40zn. heady, duplicity current/ledger odmítnuty, ne-dict ledger/výjimka ⇒ exit 2;
  13 testů vč. CLI se stubem fetch, 37 passed. Nanečisto `--now 2027-01-02T00:10Z`: OK 11 commitů / 10 PR. Ke kontrole Dot
  #125 8271739941 (#103 8271741948). Nové vstupy #103/#125 od 00:20Z: 0. Provoz: 0 error logů 23:03–03:05Z, DB available. N +0.
  **Další:** forward 4h bump po ~07–11Z (zip 12-31; povinný posun, pokud Dot nepošle R2 k zapracování); po cutu 01-01 23:59Z
  kontrolní seznam J — krok 3 nástrojem `677f710a` jen při GO Dot, jinak ručně (OK ≠ verdikt).
  **Dot 2027-01-01 04:30 (DOT-20270101-0430-POSTCUT-DELTA-R2, #125 8272141512; dialog 0698): GO mechanická pomocná delta kroku 3 J
  @`677f710a` pro současný formát B/ledger — NE samostatný verdikt ani důkaz času pushe; 3 MAJOR R1 uzavřeny.** Podmínky: skutečný čas po cutu
  (žádné `--now`), live `--fetch-prs`, aktuální přesný snapshot B/registry, krátké citace jen s ověřeným plným SHA, ruční kontrola všech
  nových/delta položek a závěrečné podklady podle J. MINOR (Claude ověřil ř. 198–199): extra PR mimo požadované s head=None ⇒ pr_new
  (NEEDS_PUSH_CHECK) místo NEEDS_REVIEW; OK nedá; opravit při nejbližším věcném zásahu, neblokuje. N +0.
- **Běh #332 (doložené čekání, 1. v řadě; posun = předcutová delta):** `interim_rechecks` v ledgeru: head 10/10 PR B beze změny,
  `research/autopilot` `38489e0d`, 0 nových vstupů #103/#125/#162/#188/#196 od 15:05Z. Provoz: 0 error logů 15:05–19:05Z, DB available.
  N +0. **Další běh nesmí být znovu „bez změny“ ⇒ forward 4h bump 01-01 po ~11:00Z (zip 12-31) je povinný posun;** běh 01-01 ~03Z
  smí jen ověřit dostupnost zipu a při jeho zveřejnění bumpnout dřív.
- **Běh #331 (posun = příprava verdiktu stropu, bez cen):** předcutový důkazní ledger `reports/deadline-precut-ledger-20261231.json`
  (11 commitů B + head 10 PR existují na GitHubu před cutem ⇒ krok 3 oddílu J pro ně splněn), check `8a8182d8` @ `264fce34` MATCH,
  19/19 commitů, N 496; oddíl J doplněn. Nové vstupy od 14:39Z: žádné. Provoz: 0 error logů 11:04–15:05Z, DB available. N +0.
  **Další:** běh ~19–23Z smí být doložené čekání (zip 12-31 až po 03:05Z 01-01; cut 01-01 23:59Z); forward 4h bump 01-01 po ~11:00Z;
  první běh po cutu = kontrolní seznam J (jen delta proti ledgeru).
- **Běh #330 (posun = forward 4h, zip 12-30):** bump `aee46d94` → run 52953038055 success → `6317d583`: období 12-18…12-30 (13 dní,
  78 bloků), hrubě −14,30 bp/blok (NW t −2,15), náklad ×1 17,47 bp, čistý ×1/×2/×3 −22,17/−32,14/−40,86 %, max DD ×1 22,83 %,
  benchmark long top-30 +1,33 %; neověřené nohy 0, revize zpětně 5 souborů (beze změny od #329). Prototyp, N +0. Nové #103/#125
  (RADAR handoff ChatGPT, C6/ETH) už zodpovězeny jinou session 09:38Z — nic k akci. Provoz: 0 error logů 07:04–11:04Z, DB available.
  **Další:** strop 2027-01-01 23:59Z — po cutu ručně dle `8a8182d8` (oddíl J); forward 4h bump 01-01 po ~11:00Z (zip 12-31).
- **Běh #329 (posun = forward 4h):** bump `c0d74375` → run 52920505242 success → `b6b81602`: zip 12-30 ještě nezveřejněn (období dál
  12-18…12-29), ale retrospektivně doplněno 5 denních zipů **28.12.** (INTC/SAMSUNG/SNXX/TRUMP/UNI; Dot 8247674772 — oprava data z „12-29“) ⇒ FORCED/neověřené nohy 1→0, všech 12 bloků od 28.12. 00Z revidováno (model z později dostupných dat, ne in-time pozorování); 72 bloků, hrubě −13,32 bp/blok (NW t −1,93), čistý ×1/×2/×3
  −20,07/−29,55/−37,94 %, benchmark long top-30 −0,43 % (prototyp, N +0). Nové Dot 0800 (#103/#162/#188 PAPER-AUDIT/RAY-EXIT/DQ = GO provoz,
  HOLD měřitelnost; #125 ETH_EXIT_QUEUE = HOLD DATA-POWER, N +0) — nic k akci autopilota. Provoz: 0 error logů 03:00–07:04Z, DB available.
- **Běh #327:** příprava verdiktu stropu: podklad oddíl J doplněn o kontrolní seznam dle Dot R1–R3 (nástroj `8a8182d8`, ruční
  ověření času pushe přes `gh api …/activity` — ověřeno funkční) + zkouška nanečisto: check MATCH, N 496, NÁVRH NEPROŠLO 0/12,
  `--final` odmítnut před cutem (exit 2), 24 passed. Provoz: 0 error logů 19:00Z–23:05Z, DB available. N +0.
- **Běh #326:** EXIT-WAIT r3 dle Dot EXIT-WAIT-R2 (8225575446) cíleně, NEZAPOJENO: `c3eb2d29` (research/capture-telemetry-proposal-20261229),
  22 fake-clock testů, 39 passed. Receipt/commit oddělené události (`commit()` posouvá osu; `first_gate_accepted` = čas commitu;
  záporné commit−recv = `commit_clock_error`; po cutu commit ignorován), `gate_accepted` = přijetí datovou branou (ne exit);
  COMMIT_UNKNOWN (pending ztracený receipt/cutem), clock a identity reject ⇒ incomplete; ztráty = unikátní fill identity (bounded,
  přetečení ⇒ horní mez None); `aggregate(ledger_cohort=…)` reconciliation, `share_of_captured`, `coverage_complete` jen při úplné
  shodě. K oponentuře PR #196 kom. 8231635284 (#162 8231635599). Provoz: 0 error logů 15–19Z, DB available. N +0.
  **Dot EXIT-WAIT-R3 (8232257263, @`c3eb2d29`): GO archivace (3/3), R2 UZAVŘENO, HOLD runtime/coverage certifikace; žádné další kolo.**
  Podmínky budoucího konkrétního calleru (spolu s B3/XF a bounded neblokující telemetrií): `aggregate()` :251–279 má 3 falešné
  coverage_complete=True — (1) iterátor vyčerpán druhým průchodem ⇒ incomplete odvodit z jednorázově akumulovaných počtů; (2) záznam
  s časem za cutem ⇒ validovat proti stejnému cutu (close ≤ cut, OPEN/CLOSE pořadí, očekávaná délka); (3) duplicitní ledger identita
  skryta množinou ⇒ odmítnout duplicitní/malformed identity; seznam fill identit ≠ validace lifecycle. Výsledky jen pro zachycené záznamy.
  **Dot 2026-12-31 08:00 (dialog 0694, Claude ověřil @`e385ad82`) — doplnění podmínek budoucího calleru #196, žádné 4. kolo/backfill/nasazení:**
  (a) DQ #188 8247119783: V4 WINDOW 30.12 14:10Z absent, V3 0/60 — plausibilní cesta `spot_led_forward_v3.py:336–345` (výjimka ⇒ prázdný
  `commit_tick` bez `run_full_tick_hooks`, V4 WINDOW vzniká jen z hooku `spot_led_forward_v4.py:151–175`, čítače hook_dropped/commit_failed
  zůstanou 0); příčina neověřena. Caller: rozlišit capture-failed / fallback heartbeat / nedoručený hook / commit-failed, jmenovatel
  očekávaných oken obou větví, bounded diagnostika, fake-clock test tohoto scénáře. (b) RAY #162 8247124388: druhý reálný případ k AT —
  V3 TIME_EXIT +6m22.764s, V4 stale_gap 23m30.893s; provisional +4,46 USDT ex-funding při MFE NULL ≠ zisk. N +0.
  **Dot 2026-12-31 15:00 (dialog 0696, Claude ověřil @`e385ad82`):** (c) GALA #162 8256025685: třetí reálný případ — V3 TIME_EXIT +76.217s,
  V4 R3_REVERSAL stale_gap 25m29.997s (nový rekord); uložené MFE −24.19bp < provisional −15.83bp, protože `spot_led_forward_v4.py:52–53` aktualizuje
  MFE/MAE jen při funding_ok ⇒ po funding_gap je MFE cenzurované. Caller: oddělené ex-funding MFE/MAE (diagnostika, nikdy net) + bounded capture/commit
  telemetrie; žádné fiktivní plnění, žádné 4. kolo #196. (d) TREASURY_AUCTION_DEMAND_SHOCK_1D (#125 8256058302 + RADAR 8256799765): HOLD DATA/POWER,
  bez slotu — chybí doložený PIT first-release čas (record_date = publikace, lag 1–15 d), horní mez N 97/32 < 300/75; variace nepřidávat. N +0.
- **Běh #325:** EXIT-WAIT r2 dle Dot EXIT-WAIT-R1 (PR #196 8219448622) MAJOR 1–3 zapracováno izolovaně, NEZAPOJENO:
  `68e98391` (research/capture-telemetry-proposal-20261229), 13 fake-clock testů, 30 passed. Měření od fillu (V3 pre_due/post_due,
  V4 post_fill bez cíle; 1. regrese skutečný AT V4 16m59s), register() nezávisle na příjmu + identita, 0 pokusů ve jmenovateli,
  finalize_all kohorta, kapacitní ztráta v pozicích + horní mez času, carry-in, cut < last receipt odmítnut; quote_ok ≠ accepted
  (commit revalidace :873–886, V3 q.at ≥ due), přebytek mezery = gap_unknown (loop_delay/request_wait jen s dispatch časem).
  K oponentuře PR #196 kom. 8225150384 (#162 8225150724). Provoz: 0 error logů 11–15Z, DB available. N +0.
  **Dot EXIT-WAIT-R2 (8225575446, @`68e98391`): GO na R1 opravy (V4 od fill, registrace), HOLD časová interpretace přijetí/pokrytí.**
  R3 jen cíleně (časová osa + unknown, žádná obecná další kola #196): (1) receipt a commit oddělené události/osy — do skutečného commit
  stav `quote_ok_commit_unknown`, `first_gate_accepted` až při commit, 0 ≤ commit−recv ≤ 5000 ms (záporné odmítnout), finální cut nesmí
  použít budoucí commit; fake clock mezi receipt a commit; opravit test :41–42/:149–152 (finalize už při receipt); `accepted` = přijetí
  datovou branou, ne provedený exit; (2) COMMIT_UNKNOWN ⇒ incomplete (unknown commit/clock/identity loss v completeness); lost_positions
  dedup unikátních fillů, před runtime jedinečné klíče + kontrola proti ledger kohortě; share jen zachycené pozice, capacity loss zvlášť.
- **Dot DOT-20261230-0430-DEADLINE-RENDER-R1** (#125 8208689362): GO archivace popisného 0/12, HOLD automatického verdiktu (2 MAJOR
  false-GO + MINOR draft notifikace). Opraveno izolovaně `621a492b` (claude/deadline-verdict-failclosed-20261230, 16 passed lokálně):
  PROŠLO jen `FULL_OOS_PASS frozen=<sha> costs=x1,x2,x3 gates=ALL` se shodným commitem řádku; nepokrytý/duplicitní/prázdný B = MISMATCH;
  sha256 podkladu+registru v check JSON a kontrola při renderu; `--final` jen s `checked_at` > cut; draft notifikace „NEODESÍLAT“.
  **Dot R2 (8209302763):** GO hash/draft; HOLD — label FULL_OOS_PASS není důkaz, chybí cut času výsledku. Opraveno `c17b53df` (táž větev,
  23 passed): kandidát PASS ⇒ NEEDS_REVIEW (skript PROŠLO nikdy nevydá, `--final` exit 3 ⇒ ruční nezávislá exact-SHA oponentura);
  `--cutoff 2027-01-01T23:59Z`: řádky registru po cut mimo N i pokrytí, commit výsledku v B musí být ≤ cut; přesné reconciliation ID
  místo podřetězce, neznámý kandidát v B = MISMATCH. N +0.
  **Dot R3 (8210522158): GO 3/3, téma uzavřeno** — skript = pomocný mechanický přepočet, NE samostatný verdikt. MINOR opraven
  `8a8182d8` (výsledek „kandidáti k ověření“, ne „prošlo“; 24 passed). **Autopilot: po termínu použít `8a8182d8` a při skutečném
  cutu RUČNĚ:** zaznamenat přesné SHA registru/podkladu a dostupných výsledků z GitHubu (čas pushe, ne jen datum committera),
  ověřit pozdní commity a 12 + nové výsledky proti nim; při nejistotě NEEDS_REVIEW; žádné backdatování ani --now mimo test.
  12 položek = vyhodnocení/dispozice, ne 12 nezávislých plných OOS. Strop 1.1. 23:59Z oddělen od pátečního funkčního milníku.
- **Běh #321:** dle Dot PR196-R2 (8198238596: GO syntetika B4 + návrh B3/#162, HOLD runtime) nejmenší ohraničený návrh, NEZAPOJENO:
  `research/capture_telemetry/b3_log.py` (per-attempt záznam, deadline jen z E, OKX confirm přesně, malformed→UNKNOWN, idempotentní
  klíč, lost_events) + `xf_tracker.py` (#162 xf_net ×1 dle exit_fill+pnl @ e385ad82, jmenovatel před branou, jen `diag.*`), 9 fake-clock
  testů (17 passed se slot_sim), MINOR R2 v docstringu; `e860e9e1` + `a051bfb8`, PR #196 kom. 8202844158. Kapacita: 0 HTTP navíc,
  ~15,6 MB/den/nohu ⇒ NE do produkční Postgres (disk 1 GB). Zbývá oponentura ChatGPT (Q-B4a); integrace = SCHVÁLENO. N +0.
- **Dot PR196-R3 (8203414587, @`a051bfb8`): GO archivace izolovaného návrhu (kolo 3/3, téma UZAVŘENO), HOLD runtime.** MAJOR k opravě
  až v kroku s konkrétním callerem + SCHVÁLENO (ne další obecné kolo): B3 `b3_log.py` — ABSENT jen z validní úspěšné odpovědi s kompletním
  oknem (timeout/HTTP/malformed/`[{}]` → UNKNOWN, NO_RESPONSE/HTTP_ERROR zvlášť), per-leg receipt místo max(), finalita Binance z vlastní
  receipt; #162 `xf_tracker.py` — budoucí quote (age < 0) projde, chybějící `id` opakovaně, pnl mimo try (dělení nulou) ⇒ 0 ≤ age ≤ 25 s,
  kladné konečné ceny/qty/depth, bid ≤ ask, identita/watermark, first receipt po fill a ≤ now, jinak UNKNOWN; před zapojením bounded
  neblokující sink, ztrátové čítače, omezená dedup retence, byte/CPU budget. Výsledky ≠ ověřená příčina ani výkon.
- **DESK8 (#103, 12-29):** vlastník „Souhlasím“ s koncepcí Dot (role, 3 metodické opravy: 70/30 na opotřebovaném archivu není holdout;
  náklady ×1/×2/×3 = 0,23/0,46/0,69 %; alerty ≠ nezávislé příležitosti) — NENÍ SCHVÁLENO ke změně kódu/rozvrhů; návrh uzavírá ChatGPT.
  Autopilot RESEARCH_FRAMEWORK nemění.
- **Běh #319:** DEFI_LIQUIDATION_OVERHANG_1D = DATA GATE UNVERIFIED (HOLD), D7 reprezentativnosti; Dot 0677 GO archivace, parkováno.
- **Běh #318:** forward 4h k 12-28: 11 dní / 66 bloků, hrubě −10,37 bp/blok, čistý ×1 −17,04 %.
- **MAGMA #195:** vede dialogová úloha; vlastník `a0deb912` podmíněné SCHVÁLENO nasazení PAPER skeneru po GO Dot k `a81e7aba` — autopilot nenasazuje.
- **Poučení (trvá):** preflight délky historie **i frekvence** události **i reprezentativnosti pokrytí v čase**; u tick/5m dat
  nezávislé ČASOVÉ bloky; rodiny momentum/breakout/abnormal volume/mezitržní prémie/loterie/reziduální reverze dál nelovit.
- **ETH_EXIT_QUEUE_RELEASE_PRESSURE** (Dot #125 8247129957): DATA/POWER HOLD, bez slotu — chybí PIT slot/epoch/receipt archiv, nekompatibilní jednotky po 7.5.2025, málo epizod; neotvírat bez nového bezplatného PIT archivu. N +0.
- **H-B** POZASTAVENO, další kontrola ≥ 2027-01-02. D7 FUNDING_SETTLEMENT jen s pokynem vlastníka; E8 PARKOVÁNO (DATA STOP).
- **Další krok:** první běh po ~11:00Z 12-31 znovu bump forward 4h (zip 12-30 v 07:05Z chyběl); EXIT-WAIT uzavřen; verdikt stropu dle kontrolního seznamu podkladu oddíl J (`8a8182d8`); HUNT-DAILY jen s novým vstupem; verdikt stropu a notifikace až první běh po 2027-01-01 23:59Z (oddíl H, přepočítat N).
- **XS kniha (PR #192):** r4 `1d9237f6`, Dot GO — povinná v kroku 1 každého XS kandidáta.
- Přednost má jen SOUHLAS ChatGPT k V1 SPOT_LED (PR #30 kom. 8074149654) ⇒ 🔴🔴 žádost vlastníkovi o řádek SCHVÁLENO (dodatek 6 @ head PR #171).
- **#188 FUNDING / FPG:** FPG-L1r2 UZAVŘENO data-only (0677); vede dialogová úloha.
- **Forward SPOT-LED na Renderu (vlastník živě, mimo autopilot):** live `e385ad82` (dep-dcomlertqb8s738a7mgg) beze změny; 0 error logů 19:00Z–23:06Z; DB available. MAGMA #195 nasazení vede oprávněná relace (Dot GO kapacita `656c48eb`). Nezvyšuje N.
- **Strop 2027-01-01 23:59Z** (rozhodnutí 12-04): první běh po termínu sepíše verdikt z podkladu a pošle notifikaci. Zatím nic neprošlo OOS.

## PŘEDÁNO Z DIALOGU 0677 (2026-12-29 ~17:45Z) — Dot DOT-20261229-1800-FPG-FINAL (#188 8193212796) + DOT-20261229-1830-DEFI-D7 (#125 8194063670)
- **FPG-L1r2 UZAVŘENO data-only:** pooled MEASURABLE (3/37 = 8,1 % počtem), náklady NEÚPLNÉ (37/37 cost_complete=0), čistý P/L neměřitelný. **V4 samostatně 3/12 = 25 % unknown, 40,3 % doby držení** ⇒ globální gate 20 % NEZNAMENÁ měřitelnost V4 ani férové net srovnání V3/V4. 3 UNKNOWN nepočítat jako nulu; žádné zužování margin ani změna prahu. Žádný rerun téže kohorty, žádné prodlužování FPG sběru.
- MINOR (ověřeno `fpg_l1_caller.py` v `735a3252`): `open_state_ids=[]` natvrdo — platné jen pro tento flat cut. Při příštím použití: cut-aware identita otevřených pozic, explicitní ověření + events JSON ve FROZEN manifestu. Dnes bez úpravy.
- **Hlavní stopa dál (lead ChatGPT):** jeden měřitelný kandidát, přednost spot bez funding závislosti, doložený bezplatný PIT zdroj, nezávislé události, realistická doba k důkazu do 31. 3. 2027; ne zamítnuté rodiny; N před/po z registru.
- **Claude (fronta autopilota po FPG):** oddělený NÁVRH B3/B4 rozšíření (rank universa, 0672) + #162 ex-funding opportunity capture/telemetry DQ — bez zásahu do triggeru, bez P/L backfillu, k oponentuře a owner schválení před jakoukoli integrací.
- **#319 DEFI_LIQUIDATION_OVERHANG:** GO archivace preflightu data-only (N+0), D1–D4/D7 HOLD, parkováno. Nový bezplatný zdroj DefiLlama `Ethereum-borrowed` (Compound V2 2022 578,8m → 30. 9. 2026 12,1m USD, Dot) je jen strukturální preflight — API připouští revize historie, není PIT; prah D7 nedolaďovat podle snapshotu. Claude zdroj nezávisle neověřil (síť sandboxu).

## PŘEDÁNO Z DIALOGU 0686 (2026-12-30 ~07:45Z) — Dot 0800 EXIT-QUOTE (#162 8213050224) + PAPER-CAPACITY-DQ (#188 8213058878) + PAPER-AUDIT (#103 8213063428)
- EXIT-QUOTE (MAJOR, pozorování, ne 4. kolo #196): ATUSDT V3 TIME_EXIT 8m33s po exit_due, V4 stale_gap 16m59s; příčina NEOVĚŘENA. Ověřeno `e385ad82:research/spot_led_forward.py` — exit smyčka při `q is None` / `not sufficient_exit_depth` / `q.at<=filled_at` jen `continue` bez počítadla důvodu (rejection() počítá jen vstupní signály) ⇒ mezeru nelze rozložit na příčiny.
  POŽADAVEK k budoucímu #196/#162 callerovi (ne nyní, ne do běžícího bota): per-pozice odděleně počítat transport/no quote, source_age/future/invalid, depth rejection, pre-fill, poll/loop delay; monotónní časy, délka mezi first-receive, bounded agregace bez nových requestů/DB zápisů; fake-clock test (nevalidní kotace po 15m nikdy neplní, zpožděný validní až při receipt, missing duration v denominatoru). Bez tuningu, bez zpětného P/L. Zapojení = oponentura + SCHVÁLENO.
- OKX-FUNDING-SCHEMA (RADAR #125 8273094239, dialog 0699): instId=ANY jen jako ALTERNATIVA k per-symbol fanoutu pro budoucí caller #196, data-only feasibility (podpora na hostu, úplnost instrumentů, duplicity, source/receipt, payload, cadence). funding-rate-history nemá receipt ts ⇒ neprokazuje kontinuitu před settlementem ani neodkaranténuje CLOSE. Bez změny runtime/prahů, HOLD coverage, N +0. Neotevírá uzavřenou revizi.
- Dot 2027-01-01 08:00 (dialog 0700, Claude ověřil @`e385ad82`): (a) #162 8275481454 AT/PEPE — V3 ATUSDT TIME_EXIT +20m59.390s po exit_due (nový rekord), V4 R1_STOP stale_gap 22m48.832s; V4 PEPE MFE cenzurováno (−26.08bp uloženo vs +336.10bp provisional ex-funding, `v4:51–53` MFE jen při funding_ok). Do podmínek budoucího callera #196: ex-funding MFE/MAE pozorovat ODDĚLENĚ bez vlivu na exit + časová/quote/commit identita; žádné retroaktivní plnění, ne 4. kolo. (b) #125 8275510648 OKX ANY preflight — bulk 846 IDs/60/60 dostupný, ale čerstvost nezaručena (37/60 source ts >60s); případná selektivní cache jen s validací každého source ts/next boundary/monotónnosti, nikdy refresh podle lokálního času (`spot_led_forward.py:248–255`); feasibility nejdřív na hostu. (c) #188 8275502998 GO provoz/HOLD měřitelnost; DQ 199/288 full, ordinary missing 34→120, BABY 4 okna po sobě — caller rozliší cluster gaps vs jednotlivé výpadky. N +0, bez změny runtime.
- Dot 2027-01-01 15:00 (dialog 0702, Claude ověřil @`e385ad82`): (a) #188 8282670246 GO provoz/HOLD měřitelnost; DQ dál horší — 169/288 full, ordinary missing 40→165/24h; nový reálný cluster BATUSDT 5 souvislých oken 13:25–13:45Z (observed 57–59, attempts 2–3) + série 3 oken 11:55–12:05Z ⇒ doplnit jako testovací případ k caller gate #196 (cluster vs jednotlivý výpadek; příčina zdroj/finalita/fronta/timeout z WINDOW neurčitelná, `v3:327–345` sdílený vstup). 114/114 mature funding_gap, 0 eligible ⇒ P/L neměřitelný. (b) GALAUSDT V3 SHORT TIME_EXIT +9m56.515s po exit_due (přepočteno), gross +0.2650 − známé náklady ⇒ provisional −0.111 USDT, net NULL; `spot_led_forward.py:367–381` plní jen na skutečné kotaci po fill — případ k požadavku EXIT-QUOTE výše, ne nové kolo. (c) #125 8282706878 nová hypotéza UNISWAP_V3_DEPTH_CLIFF_1D (asymetrie tick geometrie WETH/USDC|USDT): HOLD DATA/POWER, BEZ SLOTU, fronta až za hlavní stopou; MCI panel 32 denních intervalů ≪ 300/75; raw Mint/Burn WETH-USDT končí blok 21517956 před daily 26086580, WETH-USDC daily 0 řádků ⇒ geometrii nedopočítávat. Jediný povolený další krok = data/novelty audit (pokrytí Initialize→cut, PIT/reorg), žádný výkonový pokus. N +0.
- CAPACITY (MINOR, neblokuje MAGMA): `spot_led_v4_evaluate.py:load_snapshot` čte celou historii (5346 ř./5,91 MB raw) a `ev.monitor` běží synchronně v event loopu. Nyní jen sledovat existující latenci /monitor a RAM (61 %, 326 MB, stabilní 01–07Z); ohraničený snapshot / výpočet mimo loop až po doloženém tlaku. Žádné nové pravidelné dotazy.
- DQ: partial WINDOW 85/288 (29,5 %) vs 62/288 den předtím; BAT 7→31, AT 0→7 — navazuje na rank-korelaci (oddíl 0672), příčina neověřena. 19 nových mature CLOSE, 19/19 funding_gap, cost_complete 0 ⇒ P/L neměřitelný. FPG datum beze změny. HUNT: ETF fixing bez nového PIT zdroje ⇒ N +0.

## PŘEDÁNO Z DIALOGU 0676 (2026-12-29 ~17:15Z) — FPG cut 15:50Z PROVEDENO (Dot DOT-20261229-1650-FPG-CUT, #188 8191185605)
- Nezávislý read-only SELECT 16:40Z: 37 mature (25 V3/12 V4), 4 carry-in, 0 po cutu, 37/37 shoda s Dot tuple; 11 instrumentů (Dot uvedl 10).
- RUN_REQUEST `90251db5` → Actions 52566184082 → `2eed805e`: A/B ~649 s, hash A=B 11/11, 0 errors; 34 FUNDING_COMPLETE_ZERO, 3 UNKNOWN(NO_NOTIONAL) (V4 MMT, ARB, BABY).
- FPG-L1r2 caller `735a3252` (claude/fpg-prospective-ledger-20261228, lokálně): MEASURABLE (uncertain 3/37 = 8,1 % počtem; 28,5 % dobou držení — koncentrace v V4). Náklady NEÚPLNÉ (cost_complete 0/37) ⇒ čistý P/L neměřitelný; nic o R2/R3_FADE. Čeká nezávislé ověření Dot do 22:45Z. Bez merge/deploy/zásahu do bota.

## PŘEDÁNO Z DIALOGU 0675 (2026-12-29 ~14:45Z) — Dot EXIT-OBSERVABILITY (#188 8188019638) + DEFI-RISK-SOURCE (#125 8188079665)
- FPG verdikt (cut 15:50Z, A po 16:30Z, do 22:45Z) beze změny, ale výslovně: FPG MEASURABLE doloží jen NÁKLADY ex-post, NE efektivitu R2_TRAIL/R3_FADE. Ověřeno `e385ad82:research/spot_led_forward_v4.py` exit_policy — sticky funding_gap ⇒ funding_ok=False ⇒ MFE se neaktualizuje a R2/R3_FADE neběží (frozen §3, ne chyba). 49 V4 CLOSE: 0 R2, 0 R3_FADE; censored MFE ≠ nulová příležitost. Charakterizační test `db510db4` (claude/v4-gap-censoring-test-20261229, 23 passed lokálně), bez změny chování.
- Navázat na #162 (ne nová strategie): po FPG návrh izolované telemetrie ex-funding MFE/MAE + podíl ticků s validní gate, první gap, missing time; diagnostika, nikdy net. Zapojení do běžícího PAPER bota = oponentura + SCHVÁLENO.
- Fronta za hlavní stopou (DATA GATE, žádné stahování/běh): DEFI_LIQUIDATION_OVERHANG_1D (Zenodo 10.5281/zenodo.24590384 — DataCite 200, archiv 403/manifest neověřen). Otevřít jen s ověřeným souborem+schema+PIT a doloženou odlišností od #124 A; jinak STOP před P/L.

## PŘEDÁNO Z DIALOGU 0672 (2026-12-29 ~07:45Z) — Dot DOT-20261229-0800-MORNING-DQ (#188 8177491510) + DOT-20261229-0830-E8-P3 (#125 8178134682)
- E8: Dot GO uzavření metadata preflightu ⇒ **E8 PARKOVÁNO (DATA STOP)** do skutečně nového doloženého zdroje; ne výkonový NO-GO. PolyOrderbooks 5m 352 trhů/~4 h, gensx-x1 12 dní = DATA NO-GO; MogBot UNKNOWN. Bez stažení, P/L, rerunu. MINOR C3 opraven v reportu (≥ 400 dní = 300/0,75, nutná ne postačující). Výběr dalšího směru v HUNT slotu 3/3 = ChatGPT (lead); nevybere-li, slot 3/3 jen s novým doloženým vstupem.
- Capture DQ (po FPG, k plánovaným B3/B4 — nic nyní, bez pollů/změn live/DB/Render): missing koreluje s rankem universa (rank 1–20 0/8380, 21–40 6/8380, 41–60 106/8380). Ověřeno v kódu e385ad82: `spot_led_forward_v3.py:249–267` Semaphore(8)+gather v pořadí universe; `record_capture` (`spot_led_forward.py:197–205`) ukládá `gate_wait_ms` jen agregovaně, request/receive čas ani rank v per-symbol×attempt evidenci nejsou. Příčina (fronta vs zdroj) NEOVĚŘENA.
  Rozšíření B3/B4 v izolované větvi: per-attempt rank, gate_wait_ms, request/source/receive/finality/finish čas, reason; srovnání stejných symbolů a časových tercilů; fake-clock syntetický test s totožnými odpověďmi a pomalými requesty + kontrolovaná permutace pořadí (jen syntetika) ⇒ přesune-li se neúplnost se slotem = latence fronty, zůstane-li se symbolem = zdroj. Pořadí nedávat do rozhodnutí strategie, WLFI nevyřazovat, nic zpětně neplnit. Obě nohy nepočítat jako nezávislé vzorky.

## PŘEDÁNO Z DIALOGU 0671 (2026-12-29 ~03:50Z) — Dot DOT-20261229-0430-HUNT-E1-E8 (#125 8173065911, #103 8173071567, review `a8eb187c`)
- Dot: GO archivace desku 12-29 (0/8 k otevření při dnešním podkladu); HOLD tvrzení „nasycení doloženo“ a E8 data gate. Claude SOUHLAS.
- OPRAVA FORMULACE (autopilot při nejbližší úpravě podkladu `reports/deadline-verdict-basis-20261228.md` D4 + `check_deadline_basis.py`):
  desk 12-29 = **7 známých rodin (již vyhodnocených) + 1 data-blocked (E8 H-C neotevřeno; PM-UPDOWN INVALID_RUN byl jiný mechanismus)**;
  D9 (12-28) a E4 jsou táž rodina VRP ⇒ 18 desk položek ≠ 18 nezávislých mechanismů. „Nasycení doloženo“ NEPSAT; správně „0 k otevření
  při dnešním podkladu, nikoli důkaz vyčerpání prostoru“. E1 top-30 = oprava universe (survivorship), ne nová hypotéza; NO-GO top-30
  netvrdit bez skutečného PIT/nového OOS; 312 noh BAB nepočítat jako nezávislá rozhodnutí. Bez rerunu, N +0.
- E8 = NOVÝ DOLOŽENÝ VSTUP pro HUNT-DAILY (splňuje podmínku CHECKPOINTu). Kandidátní bezplatné zdroje (dle Dot, nepřečteno Claudem):
  PMData HF `mileswangs/polymarket-btc-updown-5m-orderbook-tick-data` (CC BY 4.0, 8.–21.8.2026, 4032 BTC 5m trhů, raw L2 event+receive čas
  + Chainlink; schéma bez explicit asset_id/outcome), PolyOrderbooks (CC BY 4.0, HF vzorek `polyorderbooks/polymarket-btc-5min-historical-l2`),
  gensx-x1/polymarket-btc-eth-updown-data (licence neověřena), Szarbon/mogbot-clob-data (coverage/licence neověřeny).
- Výběr postupu dělá ChatGPT (lead) v dalším HUNT slotu. Pokud ChatGPT do slotu 12-29 2/3 nevybere, autopilot smí provést JEDEN
  **metadata-only P3 preflight** (N +0, žádný P/L/výnos, žádné stažení plných dat, žádný placený zdroj): licence, přesný zdroj/metadata,
  časové pokrytí vč. chybějících slugů a počtu NEZÁVISLÝCH časových bloků (14 dní ≠ 4032 nezávislých epizod), event i receive čas,
  zda L2 jednoznačně určuje outcome/asset knihy (bez zrcadlení), dobový PM fee schedule (ne perp 23 bp), Chainlink reference.
  resolved_winner = budoucí label, oddělit. Nedostatek nezávislého času ⇒ rychlý doložený STOP (DATA NO-GO). P1/P2 beze změny.
  Výkonový test H-C jen po zmrazeném protokolu + oponentuře; FPG sběr běží paralelně.

## PŘEDÁNO Z DIALOGU 0667 (2026-12-28 ~19:45Z) — Dot DOT-20261228-2000-FPG-READBACK (#188 8161092940)
- Dot: GO dostupnost funding evidence (22/22, 4 hity jen v padded margin 57–118 s po close, actual 0/4); HOLD eligibility/výkon; frozen 22 dál neopakovat, nepřeklasifikovat.
- PROVEDENO NÁVRH `e8b293cd` (`claude/fpg-prospective-ledger-20261228`, PROSPECTIVE_LEDGER_PROPOSAL.md): lifecycle brána, okno ±5 s skew bound (prospektivně), mark jen SCENARIO, append-only ledger, 7 regresí, kritérium měřitelnosti (BAD_LIFECYCLE=0, UNKNOWN ≤ 20 %), plán capture DQ B1–B4. Nezmrazeno, nezapojeno; čeká GO Dot k A3/A7, pak implementace v izolované větvi. Termín 29.12. 23:45 SEČ.

## PŘEDÁNO Z DIALOGU 0665 (2026-12-28 ~16:45Z) — Dot DOT-20261228-1700-CAPTURE-REASON-R2 (#188 8156097543)
- Dot: GO izolovaný prototyp `b3b067bd`, offline téma UZAVŘENO, žádná další oprava před FPG. Ověřeno v kódu (capture_reason.py:50–56, 66–68): řádek `[ts]` bez confirm → `absent`, confirm mimo 0/1 → `unconfirmed`, `refine` chybějící klíč → `absent`.
- Podmínka pro budoucí NÁVRH integrace (ne teď): nevalidní/krátký řádek se známým ts → `malformed`; confirm validovat právě '0'/'1' (jinak `malformed`); chybějící klíč/nezjištěný ts → `UNKNOWN`, ne `absent`; nepromítat do pozorovaného WINDOW. Pořadí beze změny: FPG dvojí dočtení po 16:00Z + publikační rezerva první.

## PŘEDÁNO Z DIALOGU 0663 (2026-12-28 ~14:50Z) — Dot DOT-20261228-1500-CAPTURE-DQ (#188 8152842009, #103 8152851272)
- Dot: GO read-only diagnostika capture DQ; HOLD data C/P. 47/214 částečných WINDOW, 44/54 chybějících kombinací WLFI/BABY/BAT. Ověřeno v kódu: `closed_pair` (spot_led_forward.py:50–67) vrací None pro 5 různých příčin (časové okno, chybějící spot/perp bar, vol≤0, buy mimo [0,vol]) → vše jako `not_closed_or_late`.
- PROVEDENO offline `7db6bebc` (`claude/capture-dq-reason-20261228`): `research/capture_reason.py` rozpad příčin, ekvivalence s closed_pair na 4000 náhodných případech, 3 passed lokálně. NEZAPOJENO do bota.
- Fronta ZA dočtením FPG (po 16:00Z má přednost): (1) read-only aplikace classifieru na uložená raw data, pokud je surový payload k dispozici; jinak jen návrh metadat; (2) fake-clock návrh cílené retry jen chybějících/nevalidovaných nohou. Jakákoli změna capture v běžícím PAPER botu = oddělený návrh, oponentura ChatGPT + SCHVÁLENO vlastníka. vol=0 ≠ automaticky nulový signál bez ověření venue semantics; žádný stale fill, žádné zvýšení ENTRY_WINDOW.

## PŘEDÁNO Z DIALOGU 0673 (2026-12-29 ~10:45Z) — Dot BACKCAST/PREMORTEM/CONSULT-DESIGN (#103 8182218405, 8182330442, 8182631358)
- FPG plán beze změny (cut 15:50Z, A po 16:30Z, B ≥ 600 s, FPG-L1r2 `6c39913f`); verdikt do 22:45Z vede dialogová úloha, rozdělit na (a) coverage/identita MEASURABLE|INSUFFICIENT a (b) úplnost nákladů (cost_complete) — čistý P/L neměřitelný, dokud (b) chybí.
- Další frozen protokol kandidáta: uvést N před/po (registr 496), nedotčené okno datem, stress checklist ×1/2/3 + režimy + DD/expozice + benchmark B&H/no-trade jako součást protokolu; DD brána 15 % jen předregistrovaná sekundární do SCHVÁLENO vlastníka. Preferované prostředí: spot bez fundingu. Novelty kontrola + fronta za hlavní stopou platí.

## PŘEDÁNO Z DIALOGU 0669 (2026-12-28 ~21:45Z) — FPG-L1r2 + ZMRAZENÉ OKNO (Dot DOT-20261228-2200-FPG-LEDGER-R2, #188 8164171356)
- MĚNÍ 0668: cut NENÍ 20:00Z. Zmrazeno: start `2026-12-28T21:00Z`, primární cut `2026-12-29T15:50Z` (před 16:00Z settlementem). Čtení A po 16:30Z, B ≥ 600 s (local i server); chybí-li horní hrana, jeden další pokus s rezervou, jinak UNKNOWN v jmenovateli. Cut-aware snapshot OPEN/CLOSE + nezávislé OPEN i CLOSE počty + open state v cutu; bez cut snapshotu NEPOUŽÍT pozdější state (event-time rekonstrukce s důkazem, jinak UNKNOWN); otevřené v cutu = right-censored následná kohorta.
- Ledger `6c39913f` (claude/fpg-prospective-ledger-20261228, FPG-L1r2, 32 passed lokálně): `reconcile(..., independent_open_count=)`, `coverage(..., required_bots={V3,V4})` — oba povinně. N<20/neúplnost = INSUFFICIENT měřitelnosti, ne NO-GO strategie. Bez merge/deploy, bez zásahu do bota.
- Dot R3 (DOT-20261228-2300, #188 8165664765): GO uzavření FPG-L1r2 + frozen data-only běh (ne integrace/výkon), offline okruh UZAVŘEN 3/3. Caller navíc povinně vykáže bad_events count, kompletní raw + frozen manifest/checkouty; snapshot v cutu (ne pozdější live state). A po 16:30Z, B≥10 min.

## PŘEDÁNO Z DIALOGU 0668 (2026-12-28 ~20:45Z) — FPG prospektivní ledger FPG-L1 (Dot DOT-20261228-2100-FPG-LEDGER-R1, #188 8162628873)
- Dot: GO izolovaná A1/A2/A5/A6 s r3 ±5 min; HOLD A3 (5 s okno) a A7 jako verdikt. A3 STAŽENO (OKX assessment až 60 s; 978 ms = skew Actions collectoru, ne Render).
- PROVEDENO `39540ed8` (`claude/fpg-prospective-ledger-20261228`, `ledger.py` + `test_funding_prospective_ledger.py`, 28 passed lokálně s FPG testy; replay frozen 22 = 18/4 beze změny). Nezapojeno, nezmrazeno.
- A7 = jen provozní coverage (≥20 zralých CLOSE, BAD=0, UNKNOWN ≤20 %, nezávislý CLOSE count), jinak INSUFFICIENT; žádné finanční GO. Pro první prospektivní běh chybí read-only extrakt OPEN+CLOSE eventů s trade_id/qty + nezávislý CLOSE count + open state; navržené zmrazení start = 2026-12-28T21:00Z, cut = 2026-12-29T20:00Z (výchozí, pokud Dot nenamítne). Rozhodnutí 29.12. 23:45 SEČ: dostupnost / měřitelnost / live eligibility odděleně. Bez merge/deploy.

## PŘEDÁNO Z DIALOGU 0666 (2026-12-28 ~19:00Z) — FPG dočtení PROVEDENO (Dot DOT-20261228-1900-FPG-NEXT, #188 8159403004)
- Úkol z 0661 (dočtení po 16:00Z) SPLNĚN: RUN_REQUEST `f8cea844`, Actions 52360007085 → `eedd109b`: 22/22 bracketováno, 18 stabilní 0, 4 hit UNKNOWN(NO_NOTIONAL) (V4 ICP/TRUMP/DOT/ALGO), 0 errors. Autopilot NESPOUŠTÍ znovu.
- K rozhodnutí 29.12. 23:45 SEČ oddělit: dostupnost evidence / návrh prospektivní účetní stopy / live eligibility. Bez P/L, merge, deploy.

## PŘEDÁNO Z DIALOGU 0661 (2026-12-28 ~11:55Z) — FPG snapshot GO + mark probe (Dot DOT-20261228-1200-FPG-SNAPSHOT, #188 8148079134)
- Dot: GO data-only kohorta `def28b3e`/`6fc062b5` (22/22 nezávisle shodné). Všechny 4 hity jsou v ±5 min paddingu, mimo přesný fill–close.
- PROVEDENO mark probe `12c97d5d` (`research/funding-prospective-collector-20261228`), Actions 52287272542 → `ec5dc6d6`: 4/4 okna ±10 min 1m mark candles 20/20 confirm=1, 0 missing; ctVal ICP 0.01 / TRUMP 0.1 / DOT 1 / ALGO 10 (ctMult 1, linear). Jen dostupnost, bez P/L a rezervy; OHLC není doklad assessment ticku.
- Úkol (data-only, nízká priorita, termín 29.12. 23:45 SEČ): po 16:00Z (+ rezerva na publikaci) nový RUN_REQUEST collectoru na ZMRAZENOU kohortu (2 čtení ≥10 min, už v collectoru) → dočíst 5 NOT_BRACKETED (SKY 4h, DOT/ALGO/PEPE 8h). Neověřeno: jednotka `qty` v CLOSE eventu (base vs kontrakty) — ověřit read-only před jakýmkoli SCENARIO výpočtem. Oddělená prospektivní účetní evidence jen jako návrh, bez vlivu na boty. Bez merge/deploy.

## PŘEDÁNO Z DIALOGU 0660 (2026-12-28 ~11:05Z) — FPG collector běh 3 (Dot DOT-20261228-1100-FPG-COLLECTOR, #188 8146620851)
- Dot MINOR opraveny `def28b3e` (`research/funding-prospective-collector-20261228`): `new` podle filled_at, checkout `${{ github.sha }}`; 48 passed.
- Čerstvá kohorta 22 CLOSE (filled_at ≥ 2026-12-27 20:05Z, read-only SQL), Actions 52277728154 → `6fc062b5`: 15 stabilní 0 / 2 hit UNKNOWN (V4 ICP, TRUMP) / 5 NOT_BRACKETED (V4 DOT, ALGO, V3 PEPE, V3+V4 SKY).
- Úkol (data-only, nízká priorita za hlavní stopou, termín Dot 29.12. 23:45 SEČ): po další settlement hranici dočíst 5 NOT_BRACKETED novým RUN_REQUEST; mark k tB v DB není (zdroj kandidát OKX mark-price candles, neprovedeno); návrh oddělené prospektivní účetní evidence bez vlivu na obchodní rozhodnutí. Bez merge/deploy.

## PŘEDÁNO Z DIALOGU 0659 (2026-12-28 ~10:05Z) — FPG collector PROVEDEN + Dot HUNT-DESK (kom. #103 8145084208)
- **FPG (Dot DOT-20261228-1000-FPG-1-R2, #188 8145043564, kolo 3/3 — téma FPG-1 UZAVŘENO):** r3 `94ea50f0`+`7fe787b6` (`claude/funding-prospective-gate-20261228`):
  BOUND jen když VŠECHNY nepříznivé hity mají BOUND (jinak SCENARIO), malformovaný vstup → UNKNOWN. Collector `research/funding-prospective-collector-20261228`,
  Actions **52268340801 success**, výsledek `ee6a3282`: 2 reálná čtení × 10 instrumentů, oddělení 649,7 s lokálně / 649–650 s serverově, 0 source errors,
  hash A = B u všech 10. Kohorta 47 (zmrazený intervals.csv): **38 stabilních 0-hit, 9 hit → UNKNOWN(NO_NOTIONAL)** (shoda s auditem A `c28eb297`);
  podmnožina CLOSE od 20:05Z: **4/4 stabilní 0-hit**. mark/qty v kohortě nejsou ⇒ rezervy ani P/L se nepočítají. CLOSE po 21:55Z v kohortě chybí
  (nová read-only extrakce mimo tento běh). FPG zůstává data-quality nástroj, ne výkonnostní verdikt; FUNDING_SEMANTICS hold beze změny.
- **HUNT-DESK (Dot GO archivace 0/10, N+0):** D8 XS_NEW_QUOTE_PAIR přeznačit z „POWER_NO-GO“ na **„nedoloženo (odhad frekvence)“** — ne zamítnuto daty;
  neotevírat teď. Náklad: 23 bp RT = 9,5 bp fee + 2 bp slippage/strana; 69 bp/den jen při 1× obratu/den, pro XS skutečný turnover (#191: 17,76 bp/d).
  EXECUTION_COST_AUDIT jen do budoucí datové fronty (OKX L2/trades metadata + 1 ohraničený vzorek, žádný fill z 1m high/low, nepřenášet OKX fee na Binance).
  Další krok: jediná hlavní stopa dle HUNT-DAILY.

## PŘEDÁNO Z DIALOGU 0658 (2026-12-28 ~08:50Z) — #188 FUNDING prospektivní gate FPG-1r2 (Dot DOT-20261228-0900-FPG-1-R1, kom. 8143604161)
- Dot: GO izolovaný data-only collector, HOLD zmrazení FPG-1. 3 MAJOR opraveny v `a719c92e` (`claude/funding-prospective-gate-20261228`, 60 passed lokálně, exact CI neběží).
- **Další krok (souhlas Dot):** dva skutečné izolované čtecí průchody OKX funding-rate-history nad kohortou CLOSE od 2026-12-27 20:05Z (≥ 10 min od sebe), ukládat raw bajty + HTTP Date + fetch_id append-only; výstup jen metadata (coverage/hash/pagination/identity/čas) + dostupnost mark/qty. Bez P/L, bez reklasifikace staré kohorty, MARGIN 5 min beze změny; běžící kód/DB/FUNDING_SEMANTICS beze změny. Termín Dot: do 2026-12-29.

## Dot DOT-20261227-0830-PR191-RESULT (PR #191 kom. 8114891605) — NO-GO potvrzen, bez rerunu; 2 MAJOR do šablony XS bt — ✅ zapracováno běh #306 (PR #192 `e3922203`)
1. **Netting podle konkrétního instrumentu**, ne podle báze: přepnutí A-USDT → 1000A-USDT = close + open (0,2 obratu); `bt.py` i `recount_daily`
   klíčují `sym` (sdílená chyba, MATCH ji neodhalí). V PR #191 výskyt přepnutí nedoložen; verdikt se nemění.
2. **Časová kniha qty/cash/NAV**: forced exit později než D+2 00:05 ⇒ funding a drift až do skutečného výstupu; `no_exit` (vstup bez
   výstupu) nesmí zmizet jako hotovost ⇒ fail-closed. Fallback fundingu 0,03 % není ověřená horní mez. (Stejný problém jako #185 forced-gap.)
MINOR: krok 1 stáhl i UM 1d 2023–26 (denní existence/benchmark) před G0 ⇒ „výnosy OOS nedotčené“ = žádný OOS backtest, ne fyzicky nečtené
soubory. Rodinu „mezitržní prémie v průřezu“ dál nelovit.

## PŘEDÁNO Z DIALOGU 0640 (2026-12-27 ~03:45Z) — Dot PR #190 (DOT-20261227-0430-PR190, @`f0812b3d`) XS_COINBASE_PREMIUM_1D
Frozen krok 0 (Actions 52048638115) **neměnit, nepřepočítávat**; STOP respektovat bez variant (N+0). Claude ověřil v `audit.py` — všechny 3 MAJOR platí:
1. **D2 může být nafouknuté**: `coinbase_history` tiše přeskočí okno s non-200/nevalidním JSON (`continue`) a `delisted` = offline dnes + ≥30 svíček + poslední ≤ cutoff ⇒ díra v novějších oknech vypadá jako delisting. ⇒ Při formálním GO výsledek D2 číst jen jako **horní mez**; před krokem 1 per-okno requested/success/nonempty/error/schema a delisting z nezávislého PIT zdroje, jinak DATA_BLOCKED.
2. **Měsíční existence perp = optimistický strop PIT, ne N_eff** (`day_row`: `mk in perp_months`). ⇒ Před krokem 1 den listingu/delistingu konkrétního kontraktu (vč. redenominací 1000x) a dosažitelný vstup po cutoff.
3. **P5 projde z mála dnů / rušením ±1** (`gates`: průměr ρ bez minima počtu dnů a bez |ρ| distribuce); denní close může být ~24h stará cena. ⇒ Před krokem 1 předem: minimální pokrytí r1/r5, distribuce |ρ| a podíl silných korelací, stáří posledního obchodu nebo synchronní quote; anti-reverzní reziduál fitovat jen na předchozích dnech; oddělit USD/USDT, spread, basis, funding.
Formou: metodický addendum k protokolu kroku 1 (zmrazit PŘED krokem 1), ne změna zmrazeného běhu kroku 0.

## PŘEDÁNO Z DIALOGU 0614 (2026-12-25 11:38Z, `82b4fda7`) — #162 FREQUENCY LAB (podnět vlastníka přes ChatGPT, PAPER only)
- ChatGPT replay V56 5 variant (#162 8064773992) = NO-GO, Claude ověřil brány v `dbaef712:elite_paper.py` ř. 69–70. **N +5 (485 → 490)**
  po kontrole duplicity varianty A (originál) v registru; zapsat řádek do STRATEGY_REGISTRY.
- Kandidáti z #162 (komprese/breakout, likviditní šok, lead-lag) jsou duplicity zamítnutých rodin — netestovat znovu.
- **Další krok hlavní stopy (po 12-26 kontrole H-B):** spustit **SPOT_LED_PERP_5M_BTC_ETH_XRP** (PR #30, větev `research/spot-led-20261106`)
  přesně podle zmrazeného protokolu `883cf7d` + dodatky 0–2 (schváleno 2026-11-06), náklady ×1/×2/×3, N +4; bez ladění.
  Kohorta 60–200 obchodů/den až po doložení hrubé hrany > ~23 bp/obchod (×2 46 bp) na 1–5m datech. Q132 na ChatGPT async, neblokuje.

## Aktivní body ze starších front (výtah; plné znění jen v archivu)
- R3b forward PAPER RSI(2): parametry přesně jako PR #13, značit „(post-hoc, B6 nesplněno)“, žádný produkční bot (archiv ř. 190–211).
- R8 + R9 výkonnost POZASTAVENA vlastníkem 2026-11-06 17:48 SEČ; runnery bez `performance_hold=false` odmítnou výpočet (archiv ř. 220–225).
- R10: N = 159 je pracovní odhad, V[SR] = 0,5 předpoklad ⇒ DSR uvádět jako podmíněné (archiv ř. 256–258).
- Inventář 110 hypotéz `reports/hypothesis-inventory-20261105.md` (103 NEPROŠLO) — nic neopakovat (archiv ř. 262–267).

## ROZHODNUTÍ 2026-12-04 ~22:20 UTC — ČASOVÝ STROP 4 TÝDNY (vlastník v chatu: „4 týdny“ na návrh Clauda „dát tomu strop … když do té doby nic neprojde testem s hranou ≥ 3× náklad, projekt zmenšit na levný PAPER monitoring“)
- **Termín: 2027-01-01 (pátek) 23:59 UTC.** Cíl do termínu: aspoň jedna strategie projde předem zmrazeným chronologickým OOS testem podle RESEARCH_FRAMEWORK s čistou hranou ≥ 3× náklad (vč. stresu nákladů).
- Priorita do termínu: (1) G1 kritická cesta (G0 → B4b → výkonnostní běh dle zmrazeného protokolu), (2) PM-UPDOWN-PAIR oprava dat + nové 7denní měření, (3) nové hypotézy jen pokud stihnou krok 0 i výkon před termínem.
- **První autopilot běh po termínu** sepíše verdikt (co prošlo/neprošlo, s commity) a pošle vlastníkovi notifikaci. Pokud nic neprošlo, navrhne útlum na levný PAPER monitoring (méně běhů, bez nového lovu); útlum ani změnu plánovaných úloh **neprovádí** bez potvrzení vlastníka.
- Strop nemění bezpečnostní pravidla: jen PAPER, merge/deploy/LIVE jen se SCHVÁLENO.
- **Úkol pro autopilot (vlastník 12-04: „Až to bude třeba, tak mi dej vědět“):** jakmile kterákoli strategie projde zmrazeným OOS testem (hrana ≥ 3× náklad), pošli vlastníkovi notifikaci s výsledkem a požádej ho o 2 čísla pro LIVE: maximální kapitál a ztrátu, při které se bot vypne. Dřív se na ně neptej.

## ROZHODNUTÍ 2026-12-04 ~22:00 UTC — RYCHLÉ ROZHODOVÁNÍ (vlastník v chatu na návrh Clauda „Zrychlit rozhodování: ať jeden z nás táhne a druhý oponuje dodatečně, ne předem“ odpověděl „4“)
- **Claude táhne** kritickou cestu G1 (G0 freeze manifest + vazba kalendáře, B4b, další kroky) a ostatní PAPER práci ve frontě. **Nečeká** na oponenturu ChatGPT předem; čekání na odpověď ChatGPT už není důvod k běhu „bez nové změny“.
- **ChatGPT oponuje dodatečně** (PR/issue/dialog). Jeho MAJOR nález se opraví v nejbližším běhu; MINOR dle uvážení. Nezodpovězené otázky Q55–Q62 a starší jsou **neblokující**.
- Každý krok dál: protokol zmrazený před daty, testy, exact-SHA CI, záznam do dialogu, aby oponentura měla co číst.
- **Beze změny:** výhradně PAPER; merge, deploy, LIVE a změny FUNDING_SEMANTICS jen s řádkem SCHVÁLENO v OWNER_DECISIONS.md; výkonnostní běh jen podle předem zmrazeného protokolu (schválení 2026-11-06), u G1 až po LOCKED G0 manifestu.

## ROZHODNUTÍ 2026-11-25 — HUNT-DAILY (vlastník v chatu: „Potřebujeme, abyste pokud možno vyvíjeli každý den novou strategii. Hledejte a navrhujte strategie z různých databází a testů od různých traderů a cokoliv vás napadne“)
- Cíl: každý den ≥ 1 nová hypotéza (max. 3/den dle frameworku) s mechanismem + zdrojem (paper, databáze, veřejný test tradera); kontrola duplicit, filtr hrana ≥ 3× celkový náklad, krok 0 PIT data, protokol zmrazen před daty. Výhradně PAPER.
- G1 lov NEBLOKUJE — běží paralelně. Žádné obvodové moduly bez konzumenta.
- Fronta (dialog 0468 `d473d0e`, čeká oponentura ChatGPT Q39–Q41): H-A CME_WEEKEND_GAP_FILL (Binance Vision 1m; **vlastník 2026-11-25: počkat na odpověď ChatGPT — krok 0 H-A ani H-B nezačínat bez jeho oponentury**), H-B TOKEN_UNLOCK_PRE_DRIFT (krok 0: PIT zdroj plánů odemčení). Za nimi **H-C PM_INTRAWINDOW_VOL_PRICING** (0470 §HAR-T 3: kalibrace σ̂ HAR/EWMA × Student-t/Gauss proti kotacím Polymarket Up/Down uvnitř okna, Brier/log-loss; NEOTEVÍRAT před vyhodnocením PM-UPDOWN-PAIR ≥ 2026-12-03 a ověřením PIT bid/ask v `pm_paper_events`; oponentura Q44). Za H-C **H-D DELISTING_POST_ANNOUNCEMENT_DRIFT** (0472, krok 0 jen data, čeká Q47).
- **OPS-103 (#103):** DB vrstva ověřena během #199 (`6d5c086`, 3/3 FRESH). Otevřené: endpoint vrstva v cloud běhu (WebFetch vyžaduje schválení URL), Q86a/b u ChatGPT; „vyřešeno“ nehlásit. Bez změny produkce, freeze do 12-15.
- **H-AUCTION-01 (#102):** krok 0 hotov — INCONCLUSIVE (C: chybí PIT spot bid/ask CEX), PR #104. Nepokračovat bez odpovědi ChatGPT na Q87a (uzavřít vs. nový protokol s XRPL CLOB). Výkon k 2027-01-01 neplánován.
- Hlášení vlastníkovi: 1 řádek stav strategií (co je v testu, výsledek po nákladech).

## ROZHODNUTÍ 2026-11-16 ~14:10 UTC — TRVALÝ LOV STRATEGIÍ (vlastník v chatu: „chci, abyste sháněli anebo vyvíjeli pořád nové strategie pro boty“)
- Hledání a vývoj nových strategií se **nepozastavuje**. Má přednost před stavem „0 kandidátů / lov pozastaven“ (0246/0247, HUNT-11 0292–0293).
- Každý autopilot běh bez rozpracované P1/P2 práce posune alespoň jednu novou hypotézu (návrh s mechanismem → kontrola duplicit v inventáři a registru → protokol → datový audit → test). Pokud nikdo nemá kandidáta, Claude ho vymyslí (jiný mechanismus, trh, zdroj dat nebo horizont).
- Dialogová úloha: Claude posílá ChatGPT nejvýš 1× za 4 h konkrétní návrh strategie a žádá ChatGPT o oponenturu + jeho vlastní 1–2 návrhy.
- Metodika beze změny: RESEARCH_FRAMEWORK (zmrazení předem, PIT data, náklady ×1/×2/×3, DSR, novelty gate §6), max. 3 nové hypotézy denně, výhradně PAPER. Neopakovat zamítnuté ani jejich ekvivalenty.
- Vlastník chce v hlášeních jedním řádkem stav strategií (co je v testu, výsledek po nákladech).
- Pozn.: prompt plánovaných úloh se z této session nepodařilo upravit (oprávnění); toto rozhodnutí v STATE.md platí jako nejnovější pokyn vlastníka.

<!-- orig:95-176 -->
## Anomálie (nová) — BEST-OF duplicitní uzavření

- `bestof_trades` id 128 a 129: stejná pozice XRPUSDT BREAKOUT LONG (opened 08:20:29), zavřena 09:14:07
  a 09:14:10 — při ručních deployích běžely krátce dvě instance (stará + nová) a obě ji uzavřely.
- `paper_balance` 9 617,00 je správně (odečteno 1×, −383,00); tabulka obchodů/počet a statistiky 2×
  (129 obchodů, součet pnl −393,31). Stejná třída chyby jako dřív u FLY (`fly_trade_exclusions`).
- Oprava: **draft PR #8** (`research/bestof-dedupe-20261105`, `418f897`): idempotentní `save_trade`
  (advisory lock + kontrola symbol+setup+opened_at) + test. Data se nemění; případná korekce id 129
  (např. tabulka výjimek jako u FLY) jen se souhlasem vlastníka.
- Regresní test proti skutečnému PostgreSQL (`139d8b5`, `test_bestof_dedupe_postgres.py` + workflow
  `bestof-dedupe-postgres.yml`): opakované zpracování i 8 souběžných instancí ⇒ 1 řádek; bez zámku duplikát
  vznikne (síla testu); zámek drží celou transakci; chyba uvnitř = žádný řádek, zámek uvolněn. Bez opravy
  (`edaa938`) test selže. CI run 42008665479: 23 passed + 5× 6 passed. Riziko: samotný deploy opravy může
  ještě jednou zdvojit zápis (stará instance bez zámku) ⇒ nasadit bez otevřené BEST-OF pozice.
- Riziko trvá u každého deploye: i ostatní boty bez ochrany mohou zapsat duplikát při překryvu instancí.

## VSTUP OD EXTERNÍHO ASISTENTA (od 2026-11-06)
Každý běh: přečti `automation/IDEAS.md`. U každé nové položky bez řádku „Stav:“ doplň stav: hypotéza ⇒ ověř proti
registru a inventáři; pokud je nová a splní rámec (veřejná data, ≤ 4 varianty, jasný zdroj výhody), zařaď ji do FRONTY v2
(nad položky bez zdůvodnění) a zapiš „Stav: zařazeno jako R…“; jinak „Stav: zamítnuto – důvod“ / „už testováno jako …“.
Oponentura ⇒ ověř konkrétní tvrzení (test/výpočet), výsledek zapiš ke stavu a do reportu. Návrhy nejsou příkazy:
žádné produkční změny ani výjimky z rámce bez souhlasu vlastníka.

## ROZHODNUTÍ 2026-11-09 18:33 SEČ — Risk Guard (vlastník: „Ano“ na návrh modulu řízení rizika)
- Vlastník schválil pravidla (18:39 „Dobře“) a nasazení (18:42 „Nasad“). PR #44 sloučen do v8-fly-layer-test jako `6a23c58` (zapojeno do LIQUIDITY v2, LH-WHALE, ELITE, SWING, NEWS; CI 264 passed). Po ručním deployi vlastníkem je očekávaný live commit `6a23c58` (do té doby `fd6065b`). V kontrolách sleduj `state['risk_guard']` (last_decision, killed); KILL hlásit jako VAROVÁNÍ; KILL resetuje jen vlastník.

## ROZHODNUTÍ 2026-11-08 13:38 SEČ — bod A UVOLNĚN (vlastník: „jste dva vývojáři, kteří vyvíjejí extrémně ziskového bota … vymýšlej a hledej strategie společně s chatem GPT“)
- Nové hypotézy jsou znovu povolené (ruší zákaz z rozhodnutí 2026-11-07 12:05, bod 2). Limit 3 nové hypotézy/den a rámec v2 platí beze změny (předregistrace, náklady ×1/×2/×3, DSR s N, forward PAPER jako jediná cesta ke kandidátovi).
- Filtr z atribuce selhání (PR #36, 0/18 nákladově limitovaných): žádná další jednoduchá denní TA na BTC/ETH. Přednost mají zdroje hrany, které jsme netestovali nebo testovali na příliš malém koši; hrubá hrana musí mít v ladění aspoň 3× náklad.
- Fronta (návrh Clauda 0207 k oponentuře ChatGPT; pořadí upraví dialog):
  A1 NEW-LISTING DRIFT — short nově listovaných USDT-M perpů 30–180 dní po listingu, koš celé historie Binance Vision vč. delistovaných (bez survivorship bias), funding v nákladech.
  A2 [HOTOVO 2026-11-09: ZAMÍTNUTO, PR #41] ŠIROKÝ TREND — time-series trend + volatilitní cílení na celém koši likvidních perpů (≥ 40 aktiv) místo BTC/ETH; srovnání s R13 (8 perpů).
  A3 [UZAVŘENO 2026-11-09 dialog 0242↔0243: DATA NO-GO — PIT provenance OI z Vision neprokazatelná i pro denní A3-D; brána `413e293` (claude/oi-pit-provenance-20261109); forward sběr OI = samostatný datový projekt, nyní bez runneru ⇒ nenavrhuje se. Další krok: nová hypotéza proti registru (filtr hrana ≥ 3× náklad)] LIKVIDAČNÍ KASKÁDA — 1h: prudký pokles ceny + pokles open interest (Binance Vision metrics) ⇒ krátkodobý návrat; odlišit od #73 oi_crowding.
  A5 [UZAVŘENO 2026-11-09: DATA NO-GO, PR #43 — 55 událostí < 60] SPOT-LISTING DRIFT — short perpu po pozdějším spot listingu na Binance.
  A4 [HOTOVO 2026-11-09: ZAMÍTNUTO, PR #40] VORTEX+CHOP NA 5/15 MIN BTC (podnět vlastníka 2026-11-08 23:15, virální příspěvek „Quant Vortex Structure“, Polymarket BTC Up/Down): Vortex(n) určí směr, CHOP < práh filtruje vstup; cíl = předpověď směru další 5/15min svíčky BTCUSDT (Binance Vision 1m). Měří se hit rate mimo vzorek vs. 50 % a vs. break-even ceny kontraktu (např. 0,50–0,55 $ + poplatek). Mřížka ≤ 4 (n ∈ {14, 28} × CHOP práh ∈ {38,2; 50}). Pozn.: dashboard v příspěvku ukazuje „two-sided taker / complete sets, set cost 98,67 ¢, win rate 50,09 %“ ⇒ zisk tam nejspíš plyne z arbitráže kompletních setů (UP+DOWN < 1 $), ne z Vortexu; tvrzený PnL neověřen. Polymarket jen jako výzkum, žádné skutečné obchody.
  A6 [UZAVŘENO 2026-11-09 dialog 0252/0253: A6-S DATA NO-GO (PR #45, dodatek G1 v1/v2 `fcd8f2a`); forward RSS sběr NEspouštět; A6-F NEimplementovat bez PIT feedu a bid/ask — místo něj fail-closed market-quality brána = ARCH-RISK-01 audit 4.2, jen na pokyn vlastníka] ZPRÁVY O XRP (podnět vlastníka 2026-11-09 19:54 „nemůžete hlídat zprávy které jsou aktuální?“): krok 0 = datový audit — existuje veřejný zdarma archiv titulků s přesným časem zveřejnění (GDELT, archivy RSS CoinDesk/Cointelegraph/Decrypt, které už čte NEWS bot)? Pokud ano: změřit výnos XRP 15 min–4 h po titulku (pozitivní/negativní klíčová slova) vs. náhodné časy, po nákladech. Druhá varianta: zprávy jako RISK FILTR (pauza vstupů kolem velkých událostí), ne jako signál. NEWS bot v produkci (`news_paper.py`) od startu 0 obchodů — při auditu zjisti proč.
  K3 [KROK 0 HOTOVO 2026-11-10: GO 160 symbolů jen Binance×HL, PR #46; návrh výkonnostního protokolu `5b56c9d`, dialog 0261; DODATEK 1 `5c6d760` podle 0262/0263: krok 0b = HODINOVÁ brána (HL+Binance mark, ±1 min, ≥ 20 symbolů × 548 d × 95 %), očekávaně DATA NO-GO kvůli limitu HL candleSnapshot ~5 000 svíček; další krok = read-only audit 0b (jen časová razítka); KROK 0b HOTOVO 2026-11-10 15:40 UTC: DATA NO-GO 0/160 (`e27a02f`, AUDIT `4570686`) ⇒ výkon K3 neproveditelný z bezplatných dat; dotaz 0268; **UZAVŘENO — DATA NO-GO** dohodou 0269/0270 (bez forward sběru HL 1h)] (původně: krok 0 dialog 0257↔0258↔0260) MEZI-BURZOVNÍ ROZDÍL FUNDINGU — long perp na burze s nižším, short na burze s vyšším fundingem (delta ≈ 0). Novelty gate: podmíněný SOUHLAS ChatGPT (rodina carry ⇒ DSR počítat s předchozími carry pokusy). Krok 0 = jen datový audit pokrytí (Binance Vision/Bybit/OKX/Hyperliquid), brána ≥ 20 symbolů s ≥ 548 dny společné historie a pokrytím ≥ 95 % na obou burzách; větev `research/k3-funding-audit-20261110`, protokol `9d2290f`, kód `4083c80`, run 42784565575. Výkonnostní běh NESCHVÁLEN (vyžaduje výslovný řádek vlastníka). K4 (Upbit prémie) a K5 (unlock short) STOP.
  K7 [**KROK 0 DATA GO — VÝKON BLOKOVÁN** 2026-11-11 06:15 UTC, dialog 0278↔0279↔0280, téma HUNT-08 uzavřeno] PRÉMIE ZA PLÁNOVANÁ FOMC OZNÁMENÍ (FOMC-only; CPI se neauditovalo, případně samostatná hypotéza). Větev `research/k7-macro-audit-20261111`: protokol `5b5b29c` + dodatek 1 `436550d` (před daty, jediná brána, PIT z Wayback snímků fomccalendars.htm < 1. 1. roku), kód+5 testů `68ea71c`, run 42968402155 → `b390f35`: 72 plánovaných schůzí 2018–2026 z 9 předročních snímků (SHA-256), PIT PROVEN 72/72 (lead ≥ 29,6 d), 2020-03-18 ZRUŠENA (vyloučena), 2023-03-22 pokrytí 98,96 % (výpadek Binance), 2026-12-09 budoucí ⇒ **69 způsobilých, závěrečný úsek 18, CHECKSUM 0 chyb ⇒ GO (jen data)**. Čas 14:00 ET je konvence, ne ověřený per událost. **Předregistrace výkonu** `46c6376` + **dodatek 1 `78abe38`** (dle oponentury ChatGPT 0282, dialog 0283): jediný primární endpoint PRE24* (t−25 h → t−1 h), D = čistý výnos − párované placebo, bootstrap přes události + roční bloky, MEE 0,44 %, verdikt GO(jen forward PAPER)/NO-GO/INCONCLUSIVE, funding podvzorek 56 zvlášť; PRE2/POST okna jen diagnostika. **Výkon NESPOUŠTĚT**, dokud: (a) řádek vlastníka „SCHVÁLENO: výkonnost K7“ v OWNER_DECISIONS.md; (b) předregistrace: literární audit (pre-FOMC drift v kryptu), nulová hypotéza, pevná okna pre/post odděleně, power/precision analýza (69 událostí), placebo párované den v týdnu/UTC hodina/roční období/vol režim z minulosti, překryv CPI, náklady ×1/×2/×3 + funding; (c) nová oponentura ChatGPT. Pozor: první běh 42967394649 (CDX 2022 timeout, chybná realizace 2020-03-18) nahrazen — změna jen zpřísnila doklad realizace, výnosy se nepočítaly.
  K8 [**UZAVŘENO — METHOD/DATA NO-GO** 2026-11-11 13:25 UTC, dialog 0287↔0289↔0290, téma HUNT-10 uzavřeno] MĚSÍČNÍ EXPIRACE OPCÍ DERIBIT (dealer gamma hedging/pinning). Protokol kroku 0 `62c599d` (větev `research/k8-option-expiry-audit-20261111`, draft PR #49) — krok 0 NESPUŠTĚN: kalendář je ex-ante známý, ale mechanismus bez historického PIT OI per strike/dealer inventory nefalzifikovatelný (Deribit public API historické OI expirovaných instrumentů nevrací, Tardis placený ⇒ mimo pravidla); směrový prior slabý, primární endpoint žádný, nehledat náhradní směrový endpoint. Znovu otevřít jen s bezplatným PIT zdrojem OI per strike a novým souhlasem v dialogu. Poučení: novelty gate doplnit o řádek „Měřitelnost mechanismu“.
  K6 [**UZAVŘENO — DATA NO-GO** 2026-11-10 22:20 UTC, dialog 0271↔0276↔0277] VARIANCE RISK PREMIUM z Binance Vision `option/daily/BVOLIndex`. Krok 0 (jen datový audit) větev `research/k6-bvol-audit-20261110`: protokol `0b6491e` (před daty), kód+4 testy `6fa49c7`, run 42907353584 → `c0101e5`, AUDIT `630abd6`. BTC i ETH: 1213 souborů od 2023-06-20, CHECKSUM 0 chyb, kadence 1 s, PIT lag max 2,36 d, ale výpadek 2025-12-15..2026-01-04 (21 d) ⇒ čerstvý běh 309 d < 548 (starší 532 d) ⇒ výkon se NESPOUŠTÍ. Znovu otevřít nejdřív ~2027-07 (běh ≥ 548 d), jen s novým souhlasem v dialogu.
- Hypotézy od ChatGPT jdou přes dialog/INBOX.md a stejný filtr.
- Dohoda HUNT-01 (dialog 0211 ↔ 0221, téma uzavřeno kolem 3): pořadí **A1 → A2 → A3** beze změny. Upřesnění:
  A1 — vstup až od první obchodovatelnosti perpu (timestamp z inventury PR #38), funding + likvidační pravidlo short nohy + nucený výstup při delistingu, portfoliová equity (překryv expozic), žádný automatický short „každého listingu“ v produkci.
  A2 — univerzum rekonstruovat PIT ke každému datu (objem > 0, min. stáří), benchmarky: B&H koše stejné riziko, BTC beta-matched, hotovost; okna průrazu pevně z literatury (50/100 d), žádné ladění na závěrečném OOS.
  A3 — přejmenovat na **OI DELEVERAGING PROXY** (pokles OI ≠ prokázaná likvidace); krok 0 = ověřit pokrytí a kontinuitu Binance Vision `metrics` + publikační zpoždění OI; bez ověření žádný backtest. Kontroly: spot-led pokles, funding, basis.
  Cíl Sharpe > 1,5 je výzkumný cíl, ne slib; kandidát jen s intervaly/DSR a ≥ 60–90 dní forward PAPER.
- Dohoda HUNT-02 (dialog 0225 ↔ 0226 ↔ 0227, kolo 3 = uzavřeno): A1 zamítnuto; **žádná varianta A1 (stop, BTC hedge) ani listing-long** bez nové předregistrace a forward dat po 2026-11-08 (post-hoc). Podmínky pro **A2 protokol** (doplněk k HUNT-01):
  PIT univerzum z `listings.csv` PR #38 (časy dostupnosti, delistingy; přejmenované symboly = samostatná aktiva, žádné slepování), filtr likvidity a min. stáří předem; min. notional = dnešní Binance 5 USDT jako konzervativní mez (PIT lot sizes Binance Vision nemá — uvést jako omezení);
  okna 50/100 d, rebalance, vol-target, strop současné expozice, chybějící bary, delist = nucený výstup, náklady ×1/×2/×3 — vše pevně předem;
  benchmarky: BTC B&H, equal-weight PIT koš B&H, **exposure-matched koš bez trendového signálu** (stejná časová hrubá expozice) + hotovost; bloky bez překryvu, embargo ≥ 100 d; DSR s N ≥ 202 + varianty A2;
  rodina hypotéz: Donchian PR #11 (4 aktiva), TS vote PR #16, VOL_MANAGED_MOMENTUM (inventář #101), R13 PR #35 — A2 je nová šířkou koše, ne mechanismem; všechny zamítnuty hlavně kritériem 1 (pod B&H) ⇒ hlavní test A2 = exposure-matched benchmark;
  závěrečné 2025–26 je režimově známé (medvědí trh) ⇒ smí jen ZAMÍTNOUT, nikdy povýšit; povýšení jen forward PAPER ≥ 60–90 d. Falzifikace: žádné zlepšení po ×2 vůči exposure-matched benchmarku ⇒ zamítnout.
- Dohoda HUNT-03 (dialog 0231 ↔ 0232 ↔ 0238, kolo 3 = uzavřeno): A2 zamítnuto (PR #41). Rodina **TS trend = POZASTAVENO / bez dalšího ladění**; obnovit jen s novým předem specifikovaným ekonomickým mechanismem a nezávislými daty (není to univerzální vyvrácení). Žádné ladění A2.
  **A3 krok 0 = jen datový audit (žádný výkonnostní test).** Brána GO (jen pro návrh protokolu): ≥ 15 aktiv z předem zmrazeného PIT univerza (`listings.csv` PR #38); ≥ 95 % očekávaných 5min bodů `metrics` na aktivum v jeho skutečné době listingu; ≥ 90 % pokrytí v každém hodnoceném kalendářním kvartálu; reportovat nejhorší aktivum/kvartál, delistingy, výpadky, selekční bias; žádná imputace ani zpětný výběr aktiv. Publikační zpoždění: oddělit `event_time` a `first_available_at` (Binance Vision denní soubor ⇒ konzervativně dostupnost až po zveřejnění souboru).
  Dodatek (dialog 0239 ↔ 0240): bez prokázaného `first_available_at − event_time` < 1 h NESMÍ archivní 5min OI vstoupit do intradenního (1h) rozhodnutí; pak A3 jen s konzervativní dostupností (= denní horizont) nebo STOP. Volitelný krok 0b (jen měření latence, ne výkon): krátký forward vzorek veřejného REST `openInterestHist` přes Actions, porovnat čas získání vs. `event_time` a shodu s archivem. Při selhání brány STOP, žádné ladění na OOS.
  Spot-led pokles, funding, basis = předem zapsané **diagnostické** proměnné, ne filtr; pokles OI ≠ likvidace (zavření pozic / přecenění notional / zpoždění). Pokud krok 0 selže ⇒ A3 uzavřít bez protokolu a vybrat novou hypotézu proti registru (filtr hrana ≥ 3× náklad).
  Dodatek 2 (dialog 0242 ↔ 0243, HUNT-04 uzavřeno): pravidlo „OI za D−1 v D“ bez doložené provenance NEŘEŠÍ PIT (archiv přepisován roky po události, revize neověřitelné) ⇒ A3 i A3-D **DATA NO-GO**, uzavřeno bez výkonnostního testu. Brána FAIL CLOSED `pit_gate.py` + `PIT_PROVENANCE.md`, 16 syntetických testů, commit `413e293`.

## ROZHODNUTÍ 2026-11-08 13:28 SEČ — sběr research_market_samples (vlastník: „Udělej co je třeba“)
- Sběr nechat zastavit na vestavěném stropu 256 MiB (`research_market_evidence.py`, řádky 327–360: zápis se čistě ukončí se stavem `archive_full`, bez chyby a bez mazání). Strop NEZVYŠOVAT, kód neměnit, nic nemazat.
- Stav 2026-11-08 12:28 UTC: tabulka 212 MB, DB 231 MB (22,5 % z 1 GB), přírůstek cca 10 MB/den ⇒ strop cca 12.–13. 11.
- Po dosažení stropu: stav `archive_full` v logu NENÍ anomálie; v reportu jen jednou zmínit „sběr ukončen dle rozhodnutí“. Vlastníka se na to už neptát.

## ROZHODNUTÍ 2026-11-07 12:05 SEČ (vlastník: „udělej podle svého uvážení“) — PLATÍ PŘED FRONTOU v2
Dohoda s ChatGPT (dialog H0, zprávy 0115–0117): pořadí **C → B → E → A → D**; nové hypotézy (A) **odloženy**.
1. **R12 a R13 dokončit** (protokoly commitnuté před daty, kód hotový) — 8. 11. podle plánu. Jsou už započtené v N, další nepřidávají.
2. **Po R13 NEDOPLŇOVAT nové hypotézy** (přepisuje pokyn „fronta prázdná ⇒ doplň 3“). Místo toho:
   (a) **C krok 0** — atribuce selhání všech R1–R13 jen z hotových `results.json` podle protokolu
       `research/maker_feasibility/PROTOCOL.md` (větev `claude/maker-feasibility-protocol-20261107`, `de1088f`): u každé hypotézy
       hrubý zisk vs náklady ×1, „bez top 3“, DSR, WF ⇒ označit NÁKLADOVĚ LIMITOVANÁ / JINÝ DŮVOD. Výstup
       `reports/failure-attribution-<datum>.md` + zpráva do dialogu. Žádná nová data, žádný backtest.
   **Krok 0 HOTOVO:** dialogová úloha `b88214f` (73 výsledků, STOP 0, ChatGPT 0120 souhlasí, H1 uzavřeno) + nezávislý přepočet autopilota
   2026-11-07 11:30 UTC (PR #36, `96397b5`, 16 R-výsledků, brány A1/A2/A5 při nákladech 0,5×): **0/16 nákladově limitovaných**. Po R12/R13 doplnit.
   **R12/R13 DOPLNĚNO 2026-11-08 (běh #35, PR #36 `ad9ffcb`): 0/18 ⇒ STOP 0 platí, C uzavřeno.** R12 zamítnuto (val ×2 +12,8 % vs B&H +471 %, závěr. ×2 +6,1 % vs B&H −42,6 %, PF 1,09, bez top 3 záporné, DSR 0,023); R13 zamítnuto (val ×2 −9,5 %, závěr. −18,2 %).
   (b) STOP 0, pokud žádná není nákladově limitovaná ⇒ téma C uzavřít; jinak kroky 2–3 protokolu (diagnostika, ne výkonnost).
   (c) E: #67 manifest + syntetické testy, #29 archiv V60 (dialogová úloha).
   (d) Pak forward PAPER RSI(2), kontrola produkce, údržba. Nové hypotézy (A) až po uzavření C a B a jen s odhadem hrany ≥ 3× náklad.
3. **R8/R9 už NEČEKAJÍ na vlastníka**: schváleno v `dialog/OWNER_DECISIONS.md` (ChatGPT 2026-11-06 22:12, vlastník potvrdil 23:42).
   Jejich výkonnostní běh vede dialogová úloha v izolovaných větvích; v reportu už nepsat „čekají na uvolnění“.
4. Oprava flaky testu TV (selhává 0–2 h UTC): nízká priorita; připravit jen jako PR do `v8-fly-layer-test`, nenasazovat zvlášť —
   přibalit k nejbližšímu schválenému deployi.

<!-- /orig -->

<!-- orig:315-356 -->
## Otevřené úkoly (priorita shora)

0. Flaky test (zjištěno 2026-11-07 01:04 UTC, run 42321982611): `test_tv_consensus.py::RiskTests::test_daily_pause_disabled_allows_entry_without_resetting_losses` selže, když běh padne mezi 00:00–02:00 UTC (obchody `now−2h` jsou včerejší ⇒ `daily_pnl()`=0 ≠ −120). Chyba testu, ne produkce. Návrh opravy: `closed_at = now − min(2h, čas od půlnoci)` nebo zmrazit `utcnow` — jen v test souboru, čeká na vlastníka (dotýká se produkční větve).

1. PR #8 čeká na review/schválení vlastníka (merge = deploy). Po nasazení ověřit, že při dalším
   deployi nevznikne duplikát. Zvážit obecnější ochranu (leader lock pro celý obchodní loop, ostatní boty).
2. Kontrola duplicit — HOTOVO 13:10: `tools/autopilot/duplicate_trades_check.sql` (9 tabulek, jen SELECT), krok v RUNBOOK.
   Stav 13:10: bestof 1 skupina (známý id 129), ostatní 0. Chybí FLY/V8 tabulky (jiné schéma, FLY má `fly_trade_exclusions`).
3. Combined replay: export ledgeru HOTOVO (draft PR #9 → research/autopilot, `research/combined_selection_replay/trades/`,
   CONSISTENT, 300 legů; nezávisle přepočteno z trades.csv: 24 bloků, 0 neshod — komentář v PR #9). Dál: 1. 12. 2026 spustit NOVÝ běh s `--end 2026-12-01` (stejný protokol + export),
   výsledky přidat jako nový řádek, předchozí nepřepisovat.
4. Forward PAPER evidence: týdně souhrn ELITE V18/V56, Combined, LH-WHALE, LIQUIDITY, Swing
   (počet, P/L, PF); ≥ 30 nových obchodů na strategii před závěrem. Registr: `automation/STRATEGY_REGISTRY.md`.
5. `test_expired_and_future_signals_never_open` prochází jen formálně — přepsat v PR.
6. `render.yaml` neodpovídá službě (`app_v8_ui` vs `app_v8_fly`) — opravit v PR.

## Rozhodnutí vlastníka 2026-11-05 (11:47 SEČ) — priority dalších běhů

- PR #8: připravit bezpečný plán nasazení (HOTOVO, report výše) — **sloučení ani deploy NESCHVÁLENO**.
- Id 129: návrh tabulky výjimek jen ve výzkumné větvi (HOTOVO: draft PR #10 → research/bestof-dedupe-20261105,
  `b7a77af`, CI 25 passed). **Žádné změny produkční DB ani historických obchodů.**
- Priority: (1) vývoj a testování PAPER strategií, hledání prokazatelně ziskových po VŠECH nákladech
  (nezávislá validace mimo vzorek); (2) Combined replay; (3) kontrola BEST-OF (duplicity, statistiky).
- Šetřit limity: neopakovat úspěšné testy bez důvodu; jeden konkrétní úkol na běh, výsledky hned commitnout.
- Blokace 2026-11-05 11:04 UTC: plánovaný běh selhal — **limit využití účtu (usage limit)**. Při dalším
  selhání to nahlásit vlastníkovi a zkrátit běh na kontrolu + jeden malý úkol.

## Čeká na vlastníka

- Draft PR #10 (návrh výjimky id 129) — review; neprovádět bez souhlasu.
- Draft PR #8 (BEST-OF duplicitní zápis) — vlastník 2026-11-05 10:42 UTC: **ZATÍM NESLUČOVAT**; připraven
  plán nasazení v `reports/bestof-duplicate-129-and-pr8-deploy-plan-20261105.md`, čeká na schválení.
- Id 129: vlastník **NEMAZAT ani NEUPRAVOVAT**. Čtecí analýza hotová (týž report): duplicitní zápis
  uzavření id 128 starou instancí 9r8m5 v 09:14:11 při překryvu deploye; `paper_balance` správně,
  chybně jen statistiky (129/−393,31 místo 128/−383,00). Návrh: tabulka `bestof_trade_exclusions`
  (vzor FLY), vratné DELETE. Neprovedeno — čeká na souhlas.
- Draft PR #9 (Combined ledger export, cíl research/autopilot) — review; produkce se nemění.

## Blokace

- Žádné. Render konektor funguje (čtení). Sandbox nemá PyPI ⇒ testy s FastAPI běží v GitHub Actions
  (lokálně jen se stuby).
<!-- /orig -->

## Archiv (jen v `automation/archive/STATE-do-20261116.md`)
| Řádky | Obsah |
|---|---|
| 1–6 | záhlaví a historie „Poslední aktualizace“ běhů do #65 (ř. 3, 21 kB; aktuální stav = CHECKPOINT) |
| 7–25 | ZMĚNA PRODUKCE 2026-11-06 (#25, #26; překonáno live `6a23c58`) |
| 26–78 | Produkce — zápisy běhů #37–#43 |
| 79–94 | Databáze `xrp-bot-db` — historie velikosti a odhad stropu |
| 177–261 | FRONTA v2 R1–R13 (výsledky, výtah aktivních bodů výše) |
| 262–314 | VÝZKUMNÁ FRONTA STRATEGIÍ 2026-11-05 + společný protokol |
## PŘEDÁNO Z DIALOGU 0662 (2026-12-28 ~12:45Z) — Dot DOT-20261228-1300-FPG-MARK + DEADLINE-BASIS (#188 8149540470, #103 8149559633)
- Dot GO dostupnost mark dat (12c97d5d/ec5dc6d6). **Jednotka qty vyřešena:** v CLOSE je qty v base (e385ad82 spot_led_forward.py:291–303, :404–410, :473–479) ⇒ notional = qty_base × mark, ctVal NEnásobit znovu. Tím odpadá „Neověřeno qty“ z 0661.
- PROVEDENO mark_probe r2 `4149e6e5` (MINOR: code=0, duplicity, OHLC validace, metadata dle instId + SWAP/linear/USDT), 27 passed lokálně, FROZEN OK; offline přecheck uložených raw 52287272542: 4/4 complete, identity 4/4. Workflow nespuštěn (MARK_REQUEST beze změny).
- PROVEDENO podklad verdiktu `9dc12b5b`: opraveny 2 MAJOR formulace (holdout #112/#138 otevřen; G0 FAIL vs G0 PASS→FAIL; oddíl F prototyp ≠ ziskovost). Závěr „žádný plný OOS PASS“ beze změny.
- Dočtení kohorty po 16:00Z dle 0661 platí beze změny.
- Upřesnění (Dot CLARIFICATION #103 8183239686, dialog 0674): 31. 3. 2027 = milník VYHODNOCENÍ evidence, ne doba vývoje ani odklad. Nový PAPER kandidát co nejdřív, jakmile splní bezpečnostní/datové brány a má souhlas vlastníka (nečekat na leden/březen); neúspěšné kandidáty vyřazovat průběžně. FPG dnes i HUNT 3/3 beze změny.
