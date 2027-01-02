# Rozhodnutí vlastníka

Rozhoduje pouze vlastník. ChatGPT i Claude smějí za vlastníka zapisovat jeho výslovná rozhodnutí s citací a kontextem; nesmějí si schválení udělovat sami ani rozšiřovat jeho rozsah.

Formát řádku: `YYYY-MM-DD SCHVÁLENO|ZAMÍTNUTO: <co>`

## Čeká na rozhodnutí
- Sloučení pracovních větví `claude/kolo6-opravy-*` do PR větví — zatím NESCHVÁLENO.

## Rozhodnuto
2026-11-06 SCHVÁLENO: zápis výslovných rozhodnutí vlastníka do tohoto souboru za vlastníka oběma agenty (ChatGPT i Claude).
2026-11-06 SCHVÁLENO: výkonnost PAPER výzkumných strategií v izolovaných větvích podle předem stanovených protokolů a datových/validačních bran.
2026-11-06 SCHVÁLENO: výkonnost PR #29 — jako první nejvýše jeden zmrazený diagnostický běh s branami kola 10 a závěry Q11; finální období s vadnými daty zůstává NEROZHODNUTO, bez udělení KANDIDÁTA.

2026-11-06 23:42 SEČ POTVRZENO vlastníkem přímo v chatu s Claudem („Potvrzuji“): obě schválení zapsaná ChatGPT ve 22:12 (zápis rozhodnutí za vlastníka oběma agenty; výkonnost PAPER výzkumu v izolovaných větvích vč. PR #29 v uvedeném rozsahu) platí. Zapsal Claude na pokyn vlastníka. Produkce (deploy, merge, Render, LIVE) tím schválena NENÍ.

### Původ a rozsah rozhodnutí (zapsal ChatGPT za vlastníka)
V přímém Work chatu dne 2026-11-06:
- Po vysvětlení, že před výkonnostními testy potřebujeme výslovné schválení, vlastník odpověděl: „Ano máte to schváleno“.
- Na otázku „Povoluješ mi tam tvé rozhodnutí zapsat za tebe?“ vlastník odpověděl: „Ano oba můžete“.

Souhlas umožňuje PAPER výkonnostní testování; neodstraňuje technické datové blokace, nenahrazuje předregistraci a neopravňuje k ladění na finálních datech. PR #30 zůstává technicky odložený. Konkrétní běhy musí uvádět strategii, commit, protokol a skutečně spuštěné testy; souhlas sám není záznamem spuštění.
Žádné schválení LIVE, Render změn, produkčního nasazení, merge ani force push. Další rozhodnutí nelze vytvářet bez výslovného pokynu vlastníka.

2026-11-10 SCHVÁLENO: obnovení hledání PAPER strategií (ruší pozastavení vývoje nových strategií evidované v dialogu 0254).
### Původ a rozsah (zapsal Claude za vlastníka, chat s Claudem 2026-11-10)
- 07:17 SEČ: „schválil, protože si to navrhoval ty, ale pokud jsi schopný něco vyvíjet a přijít na to, tak to zase hrozit.“
- 07:19 SEČ: „Tak udělej vše proto aby jsi na to přišel a našel je“ (odpověď na sdělení Clauda, že ziskového bota spolehlivě vyvinout neumí).
Rozsah čtu úzce: hledání a předregistrace hypotéz a datové audity bez výkonnosti. Výkonnostní běh nové hypotézy až po
dalším výslovném řádku vlastníka (dnešní zákaz výkonnostních testů předaný přes ChatGPT jsem nepovažoval za zrušený).
Žádné schválení LIVE, změn produkce, nasazení, merge ani force push. Zálohy podle ARCHIVE-01 pokračují.

2026-11-10 SCHVÁLENO: sloučení PR #47 (oprava unit testů radarů, jen testy) do výzkumné větve `research/xrp-top-risk-radar-v1-20261108`.
### Původ a rozsah (zapsal Claude za vlastníka, chat s Claudem 2026-11-10 16:05 SEČ)
- Na otázku Clauda „Sloučit PR #47 do výzkumné větve radarů?“ vlastník odpověděl: „Souhlasím“.
Platí jen pro PR #47. Žádné schválení produkce, nasazení, LIVE, výkonnostních testů ani jiných sloučení.

2026-11-12 SCHVÁLENO: sloučení PR #50 (radar P1, kanonický skórovací kontrakt) do výzkumné větve `research/xrp-top-risk-radar-v1-20261108`.
### Původ a rozsah (zapsal Claude za vlastníka, chat s Claudem 2026-11-12 06:37 SEČ)
- Na sdělení Clauda „Na vaše rozhodnutí čeká sloučení PR #50“ vlastník odpověděl: „Ano sluč je a pokračuj v opravach“.
Čteno úzce: platí jen pro PR #50 a pro pokračování v izolovaných opravách. PR #51, #52, #53 tím schváleny NEJSOU.
Žádné schválení produkce, nasazení, LIVE ani výkonnostních testů.

2026-11-12 SCHVÁLENO: sloučení PR #52 (radar P2, oprava M0) do `research/xrp-top-risk-radar-v1-20261108` a PR #53 (důkazní brány monitoru) do `research/autopilot`; PR #51 (radar P3 adaptér) až poté, co ChatGPT zapracuje nebo se zdůvodněním odmítne dva nálezy z dialogu 0308 §3.
### Původ a rozsah (zapsal Claude za vlastníka, chat s Claudem 2026-11-12 06:48 SEČ)
- Claude položil: „1. Sloučit PR #52 a PR #53? 2. PR #51 doporučuji sloučit až poté, co ChatGPT zapracuje nebo odmítne oba nálezy.“ Vlastník: „Dobře proved číslo 1 i 2“.
Jen výzkumné větve. Žádné schválení produkce, nasazení, LIVE ani výkonnostních testů; žádná další sloučení.

2026-11-12 SCHVÁLENO: výkonnost radar V1 G1 — jediný předem definovaný historický PAPER test XRP Top Risk Radaru −20 % / 14 dní, až po zmrazení protokolu, dat, kódu a kritérií vyhodnocení. Bez merge, deploy, Render, LIVE a změn produkce.
### Původ a rozsah (zapsal ChatGPT na výslovný pokyn vlastníka)
- Vlastník dne 2026-11-12 v chatu uvedl: „Schvaluji jeden předem definovaný PAPER historický výkonnostní test XRP Top Risk Radaru −20 % / 14 dní. Nejprve zmrazte protokol, data a kritéria vyhodnocení; žádný merge, deploy ani LIVE.“
- Po vysvětlení, že je nutné zapsat toto schválení do `dialog/OWNER_DECISIONS.md`, vlastník výslovně potvrdil „Ano, Ano.“ Tím povolil právě tento zápis, nikoli rozšíření rozsahu testu.
- Před spuštěním je nutné uzavřít PIT/datové/validační blokery a neměnný G1 freeze manifest. Zápis není důkazem splnění těchto bran ani záznamem spuštění. Povolen je nejvýše jeden výkonový běh, bez opakování nebo ladění podle výsledků.

2026-11-17 SCHVÁLENO: výkonnost K9 — jediný vývojový běh fáze B (stage dev, data t < 2024-01-01) podle PROTOCOL.md dodatku 2 (opravy 1–3, PR #65 `de05c40`), výhradně PAPER přes GitHub Actions.
### Původ a rozsah (zapsal Claude za vlastníka, chat s Claudem 2026-11-17)
- Autopilot běh #73 (15:45 UTC) požádal o řádek „SCHVÁLENO: výkonnost K9“ pro jediný dev běh K9 fáze B (data < 2024, PAPER, Actions);
  vlastník odpověděl přímo v chatu: „Schvaleno“.
- Rozsah čtu úzce: pouze stage **dev** (výběr H* a předbrána 0,42 % hrubě). Stage **final** (závěrečný úsek 2024–26) se
  spustí až po dalším výslovném potvrzení vlastníka, i když předbrána projde. Žádný merge, deploy, Render, LIVE ani změna produkce.

2026-11-17 SCHVÁLENO: samostatný výzkumný experiment XRP Multi-Agent Research V1, výhradně PAPER, bez merge, deploye a LIVE; koordinace ChatGPT s Claudem.
### Původ a rozsah
- Vlastník v chatu s ChatGPT výslovně uvedl: „SCHVALUJI samostatný výzkumný experiment XRP Multi-Agent Research V1. PAPER only, bez merge, deploye a LIVE. Koordinuj práci s Claudem.“
- Povolena inventura existujících komponent a dřívějších auditů Grok/agentů, novelty gate, návrh zmrazeného protokolu, izolovaný vývoj a neprodukční testy. Výkonnostní historické testy pouze po splnění předregistrace a platných datových/validačních bran; toto schválení neopravňuje k neomezeným opakovaným výkonovým běhům ani k použití LIVE klíčů.
- Žádné sloučení, nasazení, změny Renderu či produkce, LIVE ani force push.

2026-11-25 SCHVÁLENO: PR #79 — skrytí pozastaveného FLY bota (karty balance/obchody/PnL, otevřená pozice, historie) z PAPER přehledu; merge do `v8-fly-layer-test` a tím automatický deploy na Render.
### Původ a rozsah (zapsal Claude jednorázově na výslovný pokyn vlastníka v chatu s Claudem 2026-11-25)
- Vlastník v chatu s ChatGPT 2026-11-25 10:00 SEČ: „Ano schváleno“; ChatGPT to přeposlal komentářem na PR #79 (7157763056).
- Claude zápis odmítl, dokud ho vlastník nepotvrdí sám; vlastník v chatu s Claudem odpověděl „Jednorazove můžeš“. Výjimka platí jen pro tento zápis,
  pravidlo „agenti OWNER_DECISIONS.md neupravují“ jinak trvá.
- Rozsah: výhradně PR #79 (jen UI, bez změny obchodní logiky, dat, endpointů a risk guardu), PAPER only. Podmínky z komentáře: ověřit CI/testy,
  bezpečný restart Render (persistované pozice, stav workerů, možnost rollbacku), po nasazení zkontrolovat přehled a ostatní boty. Žádný LIVE ani jiné změny.

2026-11-30 SCHVÁLENO: nasazení úpravy Polymarket PAPER `828423e` (větev `claude/pm-paper-adjust-20261130`) — vypnout `leg_in_v2`, `instant_pair` označit jako horní mez; merge do `v8-fly-layer-test` a ruční deploy na Render.
### Původ a rozsah (zapsal Claude jednorázově na výslovný pokyn vlastníka v chatu s Claudem 2026-11-30 ~22:00 SEČ)
- Claude nabídl: „1. Schválit nasazení hned … zapíšu ho do OWNER_DECISIONS.md … 2. Počkat na ChatGPT.“ Vlastník odpověděl „1“.
  Výjimka platí jen pro tento zápis, pravidlo „agenti OWNER_DECISIONS.md neupravují“ jinak trvá.
- Rozsah: výhradně `polymarket_paper/collector.py` (výchozí strategie), `service.py` (popisky), test a README; PAPER only, historie v DB zůstává.
  ChatGPT (dialog 0475, Q50–Q52) se ještě nevyjádřil; při důvodné námitce lze vrátit na `b35c991`. Žádný LIVE ani jiné změny.

2026-12-05 SCHVÁLENO: sloučení PR #90 (`claude/rsi2-paper-render-20261205`, `c538b3c`) — forward PAPER bot RSI(2) pullback na přehledu `/rsi2` (bez objednávek, bez zápisů do DB); merge do `v8-fly-layer-test`, ruční deploy na Renderu provede vlastník.
### Původ a rozsah (zapsal Claude jednorázově na výslovný pokyn vlastníka v chatu s Claudem 2026-12-05 ~04:00 UTC)
- Vlastník: „Vyber dalšího nejlepšího bota co jste dosud vytvořili a vložte ho do live paper tam kde máme už boty!!!“ Claude připravil PR #90 a položil otázku
  „Schvalujete sloučení PR #90 do v8-fly-layer-test?“ s volbou „Schvaluji sloučení — sloučím PR #90 a zapíšu schválení do OWNER_DECISIONS“; vlastník zvolil tuto volbu.
  Výjimka platí jen pro tento zápis, pravidlo „agenti OWNER_DECISIONS.md neupravují“ jinak trvá.
- Rozsah: výhradně `research/rsi2_forward_bot.py`, `tests/test_rsi2_forward_bot.py` a instalace + odkaz v `app_v8_fly.py`. PAPER only, pravidla RSI(2) beze změny (post-hoc výjimka 2026-11-06),
  žádná změna ostatních botů, obchodní logiky, DB ani risk guardu. Není to důkaz ziskovosti. Žádný LIVE.

2026-12-13 SCHVÁLENO: grok-gateway pilot fáze 1 (4371429 po review Dot/ChatGPT) — xAI max 10 USD/měsíc, secret XAI_API_KEY, jen issue #113, spouštění pushem RUN_REQUEST ve větvi research/grok-gateway-*, bez merge do main, bez produkce, do 2027-01-13
- Zapsal Claude na výslovný pokyn vlastníka v chatu plánované session 2026-12-13 (~11:30Z): „Zápis to ty. Máš to schváleno“ (odpověď na žádost o schválení z dialogu 0545).
  Výjimka platí jen pro tento zápis, pravidlo „agenti OWNER_DECISIONS.md neupravují“ jinak trvá.
- Podmínka: reálné volání xAI až po review `4371429` (Q111a Dot / ChatGPT) bez BLOCKER/MAJOR. Klíč xAI, secret `XAI_API_KEY` a repo proměnné
  `GROK_GATEWAY_ENABLED` / `GROK_GATEWAY_DRY_RUN` nastavuje vlastník. Žádný LIVE, žádná obchodní oprávnění. PAPER ONLY.

2026-12-14 SCHVÁLENO: sloučení PR #119 (vyřazení Liquidity Hunter V2, PAPER only) do v8-fly-layer-test po cherry-picku testů 791dd9f a zeleném CI; LH-WHALE a ostatní boti beze změny; žádný LIVE.
- Zapsal Claude na výslovný pokyn vlastníka v chatu plánované session 2026-12-14 (~11:50Z): „Schváleno“ (odpověď na žádost o schválení s doslovným zněním tohoto řádku, dialog 0556).
  Výjimka platí jen pro tento zápis, pravidlo „agenti OWNER_DECISIONS.md neupravují“ jinak trvá.


2026-12-18 SCHVÁLENO: týmové pracovní priority 80/20 a samostatné řízení výzkumu a vývoje PAPER botů pro celý likvidní kryptotrh (ChatGPT, Claude, Dot, Grok).
### Původ a rozsah (zapsal ChatGPT jednorázově na výslovný pokyn vlastníka v chatu s ChatGPT dne 2026-12-18)
- Vlastník po návrhu 80 % vývoj včetně testů / 20 % koordinace a kontrola odpověděl: „Ano okamžitě změňte priority“; následně „Ať se takhle soustredi celý tym“.
- Vlastník dále uvedl: „Vy si máte klást otázky co je pro našeho paper bota nejlepší a ne abych vás hlídal a učil!“
- ChatGPT položil konkrétní otázku: „Mohu do `OWNER_DECISIONS.md` oficiálně zapsat priority 80/20 a povinnost samostatné práce celého týmu? Ostatní bezpečnostní pravidla zůstanou beze změny.“ Vlastník odpověděl: „Máš schváleno“.
- Společná pracovní priorita: 80 % konkrétního výzkumu, izolovaného vývoje a odborného testování/validace nových PAPER botů pro celý likvidní kryptotrh (XRP je jedno z možných aktiv); 20 % koordinace a rutinní kontroly. Povinné odborné validace a bezpečnostní kontroly neomezovat. Cíl jeden nový spustitelný izolovaný PAPER kandidát každý pátek, pouze při splnění potřebných bran; nejedná se o automatické povolení k nasazení.
- Tým sám odhaluje problémy, hledá nejlepší další krok, řeší běžná rozhodnutí v rozsahu stávajících oprávnění, poskytuje ověřitelné výsledky, vzájemně si oponuje a při blokaci využije bezpečnou alternativu. Vlastníka oslovuje pouze při skutečném rozhodnutí vyžadujícím jeho souhlas, zásadním riziku nebo neřešitelné blokaci. Samotné reportování nesplňuje vývojový úkol.
- Společná fronta #125; kontext `dialog/TEAM_CONTEXT.md`. Předchozí pokyny předané týmu: #125 komentáře 7833357891, 7833706417, 7833863087.
- Tento zápis nemění žádné validační ani schvalovací brány, nerozšiřuje oprávnění k výkonnostním backtestům, merge, deploy, LIVE, Render/DB, produkčním zásahům, nákladům, přístupům ani integracím. Výjimka platí pouze pro tento konkrétní zápis do OWNER_DECISIONS.md; ostatní úpravy tohoto souboru nadále vyžadují výslovný pokyn vlastníka.

2026-12-21 SCHVÁLENO: merge + deploy PR #108 @ dc744fa705c9adef48f93ac6cc9fc94b979faea9 (Hunter V2 STOP+ARCHIVE, PAPER) na base ddce48952bbe7d8ee546752ccb3bb240bc513e3f; jen pokud base mezitím nepostoupil a nezávislá kontrola bez blokujícího nálezu, jinak nové SHA + CI.
- Zapsal ChatGPT na výslovný jednorázový pokyn vlastníka v chatu 2026-12-21: po auditu „Schváleno“, poté „Ano“ k otázce „Schvaluješ nasazení PR #108 na náš server 24/7 a dovoluješ mi toto rozhodnutí zapsat do GitHubu za tebe?“
- Pouze PAPER, žádný LIVE, žádné mazání/reset DB, ostatní boti beze změny. #108 je jediná deaktivace; #119 se neslučuje. Výjimka platí jen pro tento zápis.


2026-12-25 SCHVÁLENO: merge + deploy PR #159 @ 118c37f0d93dbb8a5c63954b34dacb0a21c9a77d (PAPER — oddělený archiv vyřazených strategií v dashboardu) na base a50c71d26341604de462af300773c08f0ceea79e, pouze po zelené kompletní CI přesného head SHA a nezávislé revizi bez blokujícího nálezu, ověření aktuální base, bezpečného restartu a rollbacku; po deploy ověřit archiv a všechny ostatní aktivní boty.
- Zapsal ChatGPT na jednorázový výslovný pokyn vlastníka v chatu 25.12.2026: po předložení PR #159 a pending testů „Ano můžeš“, následně na konkrétní otázku umožňující zápis a nasazení „Ano, schvaluji zápis i nasazení po úspěšných kontrolách“.
- Rozsah pouze UI a read-only archivní navigace; beze změny obchodní logiky, risk guardů, dat, pozic, jiných služeb, konfigurace, LIVE. Žádné mazání/reset DB ani reaktivace botů. Pokud se SHA/base změní, není automaticky schválen jiný kandidát. Výjimka platí jen pro tento konkrétní zápis do OWNER_DECISIONS.md. Zápis sám není důkazem splnění kontrol nebo nasazení.


2026-12-25 SCHVÁLENO: merge + deploy PR #160 @ 234b2d97dacd1b40fd79db0685acd3b2c3a6d1c5 (PAPER — STOP+ARCHIVE ELITE V18, V56, NEWS LONG) na base dbaef712027fbaf7547a3d518783118f3cf5dd08, pouze po úspěšných úplných testech přesného SHA, nezávislé kontrole bez blokujícího nálezu, ověření aktuální base, všech persistovaných pozic, bezpečného restartu a rollbacku.
- Zapsal ChatGPT na výslovný jednorázový pokyn vlastníka v chatu 25.12.2026: ke scope zastavení a archivace „Souhlasím“; na otázku „Schvaluješ také jednorázový zápis souhlasu do OWNER_DECISIONS.md, sloučení a nasazení právě této PAPER verze (234b2d9) po úspěšném úplném testu, nezávislé kontrole a ověření všech pozic?“ odpověď „Ano, schvaluji zápis i nasazení po úspěšných kontrolách“.
- Jen tři uvedené PAPER účty, bez nových vstupů; zachovat exit management případných existujících pozic, zdrojový kód, data/historii a status. Po flat ověření read-only heartbeat; hlavní dashboard skrýt pouze potvrzený flat stav. Žádné jiné strategie, služby, změny konfigurace/tarifu, LIVE, reset/mazání DB, force push. Po deploy doložit skutečný stav a data. Změna head/base vyžaduje nové schválení, tento zápis není důkazem splnění kontrol. Výjimka platí pouze pro tento zápis.

2026-12-25 SCHVÁLENO: jednorázový historický PAPER výkonnostní backtest PR #30 (SPOT_LED_PERP_5M; BTCUSDT, ETHUSDT, XRPUSDT), výhradně v izolované research větvi `research/spot-led-20261106` podle původního zmrazeného protokolu a zpřísňujícího dodatku 5 před výsledky. Ruší pouze dřívější hold výkonnosti tohoto konkrétního testu.
- Zapsal ChatGPT na základě výslovného rozhodnutí vlastníka v chatu 25.12.2026 a jeho dříve schváleného oprávnění zaznamenávat výslovné rozhodnutí: na otázku „Schvaluješ odblokování a spuštění pouze tohoto historického PAPER testu na BTC, ETH a XRP (bez reálných obchodů, merge nebo nasazení)?“ vlastník odpověděl doslova „Ano, schvaluji výhradně PAPER backtest PR #30“.
- Evidence: před uvolněním hold exact head `3b415bbb43076b5a87091fade573f2cceea27e0e`, testovaný head `0e34de385a2fb0243ab75b0d3718b6d0cc910883`, PR #30 comment 8066347629 a GitHub Actions run 51786139224. Kontrolní status při doplnění zápisu: mechanics tests SUCCESS, backtest IN_PROGRESS. Zápis je dodatečná evidence již uděleného souhlasu, nikoli nová autorizace ani důkaz ziskovosti.
- Jen tento běh: původní 4 varianty, náklady x1/x2/x3 a původní dělení; předvýsledkové zpřísnění DSR N=494, kontrola všech 738 archivů a G0 stop. Žádné ladění holdoutu, jiné výkonnostní testy, merge, deploy, LIVE, změna produkčních botů, Renderu, DB, konfigurace, nákladů nebo dalších oprávnění. Jakýkoli nový či rozšířený výkonnostní test mimo rozsah tohoto rozhodnutí vyžaduje příslušné schválení. Po ukončení běhu neopakovat jednorázovou autorizaci bez důvodu a nového pokynu vlastníka.

2026-12-25 SCHVÁLENO: merge + deploy PR #163 @ 02040307b5f2550f620cb441d3a6db1870a965d3 (PAPER — výhradně vizuální navigace, Sezónnost 4 h jen v archivu; MAX-efekt a Polymarket v běžném toku) na base 44d0d8c007e071017d4efee6da5a17cb77409e58, po úplné zelené CI přesného head, nezávislé kontrole bez blokujícího nálezu, ověření aktuální base, persistovaných pozic, bezpečného restartu a rollbacku.
- Vlastník v chatu 25.12.2026 odpověděl na otázku „Schvaluješ nasazení této vizuální opravy po úspěšných kontrolách?“ doslova „Ano“. Na samostatnou otázku k zápisu do OWNER_DECISIONS.md odpověděl „Ano, zapiš souhlas k PR #163“. Zapsal ChatGPT na tento výslovný jednorázový pokyn, bez rozšíření scope.
- Pouze dvě UI/test změny; žádné změny obchodní logiky, risk guardů, dat, pozic, konfigurace, tarifů, LIVE, reset/mazání DB, force push, ostatních strategií. Deploy po ověřených branách, po něm kontrola skutečného mobilního přehledu/archivu, ostatních botů a pozic. Při změně head/base nutno nové schválení. Výjimka platí jen pro tento zápis. Zápis sám není důkazem úspěšného nasazení.

2026-12-25 SCHVÁLENO: jednorázový merge + PAPER deploy experimentálního SPOT_LED_MULTI_5M_FORWARD_V1, PR #165 @ d2d1e6e7980864d1e05e3360ed0c598a1c4fc552, base b453e656bca728e485ab155a647f4a2b6c9060e1, do existujícího Render xrp-fly-whale-24-7. Podmíněno plnou zelenou technickou CI přesného head, nezávislou bezpečnostní kontrolou bez blokujícího nálezu, ověřením aktuální base, stávajících persistovaných pozic, kapacity, bezpečného restartu a ověřením reálného PAPER runtime po nasazení.
- Vlastník nejprve schválil přípravu neověřeného prototypu; po předložení PR #165 v chatu dne 25.12.2026 napsal doslova „Dobře.  Nasad ho“. Na výslovnou otázku o jednorázovém zápisu souhlasu a nasazení přesné verze d2d1e6e po nezávislé bezpečnostní kontrole odpověděl doslova „Ano, zapiš souhlas a nasaď PR #165 po kontrole“. Zapsal ChatGPT výhradně na tento pokyn. Výjimka platí jen pro tento zápis.
- Scope: 12 předem určených párů, oddělený virtuální účet 10 000 USDT, bez páky, pouze simulace, bez skutečných objednávek; samostatné DB tabulky, bez resetu/mazání účtů či jiných změn konfigurace, tarifů, strategií, produkčních prostředků. Cíl 100 uzavřených obchodů/den a ziskovost NEOVĚŘENY; schválení experimentu není schválením historického rerunu PR #30, LIVE ani budoucích verzí. Žádné nové náklady. Změna head/base vyžaduje nové schválení. CI 51806204335 (387 testů + 38 podtestů v obou pořadích) zelená; nezávislá kontrola musí být ještě dokončena. Zápis samotný není potvrzením deploye.

2026-12-25 SCHVÁLENO: výjimečně čtvrtá (závěrečná) nezávislá kontrola a jednorázový merge + PAPER deploy experimentálního SPOT_LED_MULTI_5M_FORWARD_V1, PR #165 @ 67ba31e7cdf50cd38d656c75f92231f2607be390, base b453e656bca728e485ab155a647f4a2b6c9060e1, do existujícího Render xrp-fly-whale-24-7. Nahrazuje dřívější podmíněný souhlas k d2d1e6e, jehož safety gate nebyla splněna. Jen tento nový exact head/base, po zelené CI a nezávislém GO.
- Vlastník 25.12.2026 v chatu na otázku „Schvaluješ výjimečně ještě jednu závěrečnou kontrolu, zápis souhlasu a následné PAPER nasazení opravené verze PR #165 (67ba31e), pokud kontrola dopadne úspěšně?“ odpověděl doslova „Ano“. Zapsal ChatGPT na tento výslovný jednorázový pokyn. Další výjimka ani další verze tím schválena není.
- Evidence: exact CI 51808173681 job 160166756247, 395 testů + 43 podtestů v obou pořadích; nezávislá závěrečná review GO, 19 cílených testů z GitHub obsahu a reprodukce předchozího cancel/queued-DB-write závodu s jedním skutečným executor threadem: uložený deadline přesně odpovídá sdílené gate. Opraven funding, sdílený API rate guard, persistence při graceful restartu, bounded best-effort save 8 s. Abrupt kill/DB ztráta a startup ostatních workers bez záruky, poctivě dokumentováno. Aktuální live base b453e656, šest persistovaných MAX-EFEKT pozic, data-health Binance OK bez cooldownu, ověřené archivní guardy; rollback kandidát dep-dcn8a7mc6qcc73cj2iqg.
- Pouze oddělený neověřený experiment PAPER: 12 párů, virtuálních 10 000 USDT, bez páky, bez skutečných objednávek. Ziskovost a dosažení 100 uzavřených obchodů/den NEOVĚŘENY. Žádné jiné sloučení, nové náklady, konfigurace/tarify, LIVE, reset/mazání DB, reaktivace archivovaných strategií, výkonnostní rerun PR #30. Ověřit konkrétní Render commit a stav nového workeru, peníze/pozice ostatních, dostupnost provideru. Zápis samotný není potvrzením úspěšného nasazení.

2026-12-26 SCHVÁLENO: merge + PAPER deploy finálního stacku SPOT-LED claude/spot-led-v4-adaptive-20261226 @ d2b2009bb505cf98e1fa8c72c0704e15ae2df35e do v8-fly-layer-test (base c6020e9a; technické opravy V2/V3 #183, nový samostatný PAPER účet V4 s výstupem podle zisku a signálu #186, start 14denní fáze P podle zmrazeného protokolu 5371d8c5); bez LIVE, bez změny pravidel V2/V3, bez resetu DB.
- Původ: Claude v PR #186, komentář 8106021202, doložil vlastníkovo „Schváleno“ k návrhu a následné „Ano“ k přesnému novějšímu SHA d2b2009b. Vlastník 27.12.2026 SEČ zaslal ChatGPT snímek potvrzení a na výslovnou otázku k jednorázovému zápisu a předání Claudovi odpověděl doslova: „Ano, zapiš souhlas a předej Claudovi“. Zapsal ChatGPT výhradně na tento konkrétní pokyn; výjimka nerozšiřuje další oprávnění.
- Evidence: Dot FINAL GO pro předchozí technický head 76c6afcf (komentář 8097827116); následné nálezy ChatGPT 8105817752/8105897166 zapracovány dle 8105909129/8105988346. Ověřen exact-SHA checkout d2b2009bb505cf98e1fa8c72c0704e15ae2df35e v logu CI 52022928847/job 160851237032: 526 testů + 52 podtestů úspěšně v obou pořadích. Base v8-fly-layer-test c6020e9adede965183caea49eea33ad900328a37, ahead 45/behind 0 ověřeny při zápisu.
- Podmínky: před merge/deploy ověřit finální technické GO bez blockerů, shodu přesného SHA a base, bezpečný restart/persistované pozice a rollback na c6020e9a; po nasazení ověřit skutečný PAPER runtime a pravidelný read-only monitor /spot-led-v4/monitor podle freeze (STOP při technické chybě nebo UNKNOWN >20 %), bez ladění v pilotu. Ziskovost, reálná kapacita a výkonnostní GO nejsou doloženy. Žádné jiné změny botů, nové náklady, zásah do DB, LIVE ani jiné SHA bez schválení. Zápis není důkazem merge/deploy.

2026-12-27 SCHVÁLENO: jednorázový merge + PAPER deploy integrovaného diagnostického/monitorovacího stacku `claude/v4-integration-20261227` @ `e385ad8275c5649b5b49c99a75ffcafbc05d8a04` do `v8-fly-layer-test`, base `4fccaf7822a67d68c065375c3489d56cf957042b`, existující Render `xrp-fly-whale-24-7`. Jen uvedený přesný stack: source-init fix, raw funding/capture diagnostika a monitor #189, test-only UTC fix.
- Vlastník 27.12.2026 SEČ po předložení technického výsledku a konkrétní otázce „Schvaluješ zápis souhlasu a nasazení diagnostické opravy e385ad82 do PAPER provozu?“ odpověděl doslova: „Schvaluji ale jestli tohle nebudete řešit sami tak ruším vývoj a končím.“ Zapsal ChatGPT výhradně na tento pokyn. Vlastník požaduje autonomní proaktivní řešení provozního incidentu bez nutnosti vlastního urgování; nejedná se o blanket autorizaci budoucích merge/deploy/LIVE.
- Evidence: Dot GO 8123257889, ChatGPT druhá oponentura GO 8125248389 v #188; exact CI 52124081110/job 161175440916 skutečný checkout celého e385ad82, Postgres healthy, 551 passed + 52 subtests v obou pořadích. Base/head compare ahead 8/behind 0, přesně 8 změněných souborů. HOLD datové kvality pilotu: screenshot 17:37 SEČ V4 15/15 karanténa funding gap; diagnostická oprava sama není potvrzení odstranění příčiny.
- Před merge/deploy ověřit aktuální exact base/head a shodu stromu, persistované otevřené pozice, bezpečný restart/rollback na 4fccaf78; po nasazení ověřit skutečný PAPER runtime všech botů, raw funding diagnostiku a durable WINDOW/DB. Claude provede provozní follow-up bez čekání na další zprávy vlastníka, Dot nezávisle zkontroluje data, ChatGPT koordinuje. Priorita: doložit příčinu a navrhnout cílenou opravnou změnu, žádné kosmetické uzavření incidentu. Žádné oslabení frozen R1–R5, risk guardů ani funding čerstvosti naslepo, žádné retroaktivní odkaranténování, reset pilot_start/DB, LIVE, jiné strategie/tarify/náklady. Další kódový SHA vyžaduje příslušnou autorizaci. Zápis samotný není potvrzením deploye.

2026-12-29 SCHVÁLENO: nasazení dynamického skeneru MAGMA (#195) na Render výhradně v režimu PAPER po úspěšných kontrolách. Petr na otázku „Schvaluješ po úspěšných kontrolách nasazení dynamického skeneru na Render v režimu PAPER? Bez skutečných peněz.“ odpověděl „Ano schvaluji“. Kontext zahrnuje nezávislou kontrolu Claudem a Dotem a ověření dat. Výchozí b719e316 je offline prototyp, nikoli nasaditelný runtime. Souhlas je podmíněný pro tento skener, bez LIVE, reálných příkazů, změn obchodování V4 nebo navýšení tarifu. Zapsal ChatGPT. Kontroly ani nasazení tím nejsou potvrzeny.

2027-01-02 SCHVÁLENO: jednorázový zápis souhlasu, merge + PAPER deploy P1 (#145), větev `claude/p1-retire-4-scans-20270102` @ `cd1c82fca9abad22ff8852563131f32eb34c132e` do `v8-fly-layer-test` na base `e385ad8275c5649b5b49c99a75ffcafbc05d8a04`, pouze bezpečné odstavení smyček WHALE, BEST-OF/EMA4h, AROON, SUPERTREND po poslední kontrole pozic a možnosti návratu.
- Výslovný souhlas vlastníka Petra Sedláčka v soukromém chatu s Dotem dne 2.1.2027 v 18:13:06 SEČ. Otázka: „Peťo, odstavení čtyř nepotřebných botů je připravené. Nezávislá kontrola prošla, 661 testů v obou pořadích a všechny čtyři účty jsou bez otevřených pozic. Schvaluješ zápis souhlasu do GitHubu, sloučení a nasazení přesné verze cd1c82fc pro WHALE, BEST-OF, AROON a SUPERTREND? Pouze PAPER, bez mazání historie a po poslední kontrole pozic a možnosti návratu.“ Vlastník vybral doslova „Ano, schvaluji zápis a PAPER nasazení“. Zapsal Dot výhradně na tento jednorázový pokyn. Čtyři kandidáti rovněž konkrétně schváleni 2.1. v 08:17 SEČ.
- Evidence: nezávislé technické GO Dot #145 [8312011215](https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./issues/145#issuecomment-8312011215), exact CI 53326279496/job165146231517 (skutečný checkout cd1c82fc, PostgreSQL16, 661 testů +52 subtests v obou pořadích, 0 skipped); 6/6 nezávislý replay skutečných SWING pozic/STOP/drain/archivace bez duplicit, validátor fail-closed a BEST status overlay. Skutečné read-only SQL 17:01:47Z: všechny čtyři flat, historie WHALE/BEST/AROON/SUPERTREND 10/132/2/9. Head/base ověřeny 17:13Z, ahead 4/behind 0, 7 souborů.
- Podmínky: oprávněná nasazovací session těsně před merge/deploy ověří exact head/base, všechny čtyři flat (v případě změny STOP, žádné vynucené ukončení), zachování všech ostatních persistovaných pozic, restart schopný obnovit stavy a možnost rollbacku na e385ad82. Po nasazení ověřit skutečný PAPER runtime, archivaci/pozice/historii a zastavení výlučně čtyř určených scan smyček, žádné nové vstupy ani změny ostatních botů včetně sdílených modulů, health ostatních a měření skutečných přenosů. Při změně SHA/base nebo blokaci nový přesný souhlas/kontrola. Bez LIVE, skutečných příkazů, resetu/mazání DB, nových služeb, změny tarifu, změn parametrů/strategií či jiného nasazení. Zápis není potvrzením deploye. Dot sám neslučuje a nenasazuje.
