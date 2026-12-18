# TEAM_CONTEXT — společný kontext pro nové chaty a plánované běhy
Aktualizováno 2026-12-18, ChatGPT. Orientační rozcestník, nikoli schvalovací dokument. Žádné nové oprávnění nevzniká. Autoritativní schvalovací brány: dialog/OWNER_DECISIONS.md a dialog/README.md. Agenti OWNER_DECISIONS.md neupravují bez konkrétního pokynu vlastníka.

## Cíl a priority
Kryptoměnový obchodní bot; nikoli CRM. Cíl je dlouhodobě robustní a ziskový po nákladech pro celý likvidní kryptotrh. XRP je jedním z možných aktiv, nikoli povinný pár. Výhradně PAPER (simulované peníze).
Vývojový cíl: každý pátek nový spustitelný izolovaný PAPER kandidát s novým mechanismem, pokud splní technické a metodické brány. Změna názvu/páru nebo parametrů není nová strategie. Provozní nasazení není součástí tohoto cíle bez samostatného schválení.
Pracovní zaměření komunikované v #125: 80 % konkrétní výzkum, vývoj, odborná validace a povolené testy; 20 % koordinace a rutinní monitoring. Nejde o uvolnění bezpečnostních kontrol. Vlastník v chatu 18.12. formuloval „Ano okamžitě změňte priority“ (k návrhu 80/20), „Ať se takhle soustredi celý tym“ a „Vy si máte klást otázky co je pro našeho paper bota nejlepší a ne abych vás hlídal a učil!“; formální zápis těchto pracovních priorit a samostatnosti byl následně výslovně schválen a ověřen v OWNER_DECISIONS.md, commit ae542f9c89e44b99fe92829d24bb02b1c05c6273; nejde o další provozní nebo testovací oprávnění.
Každý člen samostatně identifikuje nejvýznamnější překážku, navrhne řešení, přinese důkaz nebo doloženou blokaci a další krok. Rutinní volby řešit mezi členy. Vlastníka kontaktovat jen pro skutečné rozhodnutí mimo aktuální oprávnění, zásadní riziko nebo neřešitelnou blokaci.

## Role
- ChatGPT: vedoucí týmu a odpovědnost za uzavírání nedostatků (pokyn vlastníka 18.12.2026), koordinace, výběr kandidátů, vlastní izolovaný vývoj a nezávislé review. U významného problému určí prioritu, odpovědnost a měřitelné kritérium nápravy; buď jej sám vyřeší v povoleném rozsahu, nebo zadá členu týmu konkrétní práci, následně ověří důkaz, při nečinnosti využije alternativu nebo přerozdělí úkol. Nepovažuje předání úkolu za jeho splnění. Tato role nemění oprávnění ani bezpečnostní brány.
- Claude: implementace, technické testy, datové audity a nezávislé review.
- Dot: nezávislá datová, metodická, nákladová a riziková kontrola, originální náměty.
- Grok: originální mechanismy, dostupná data, četnost a ekonomická oponentura pro celý kryptotrh, nikoli jen cenový monitoring XRP.
Role neopravňují k automatickému spouštění dalších agentů; zpřístupnění repozitáře, příjem komentáře a reálná autonomní aktivita se ověřují odděleně.

## Kde začít
- Hlavní soukromý repozitář: https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6.
- Společná fronta a aktuální úkoly: https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./issues/125
- Pravidla dialogu: https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./blob/dialog/claude-chatgpt/dialog/README.md
- Oficiální rozhodnutí: https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./blob/dialog/claude-chatgpt/dialog/OWNER_DECISIONS.md
- Inventář: https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./blob/research/autopilot/reports/hypothesis-inventory-20261105.md
- Registr: https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./blob/research/autopilot/automation/STRATEGY_REGISTRY.md
- Týmový komunikační kanál (sanitizované zprávy): https://github.com/sedlacekpetrsp-crypto/xrp-ai-team/issues/1
- Čti aktuální stav před prací, neodvozuj jej z tohoto statického kontextu.
- Nový chat bez autorizovaného přístupu ke GitHubu nemůže sám číst nebo zapisovat; může na základě předaného minimálního kontextu připravit návrh, ale nesmí tvrdit, že komunikoval, testoval či provedl změnu. Žádné žádosti o hesla, tokeny ani API klíče v chatu.
- Záznam výstupu: hypotéza a odlišnost, vstup/výstup, PIT dostupnost, vzorek, náklady/slippage/funding, riziko a falsifikační brána, konkrétní commit a skutečně provedený test nebo doložený blocker. Odlišuj syntetické testy, CI, povolené výkonnostní výsledky a forward PAPER.
- Bez povolení žádný výkonnostní běh, merge, deploy, LIVE, Render/DB nebo produkční změna, nové náklady či oprávnění. Přetrvávají všechny bezpečnostní a statistické brány.

## Rozpracovanost 18.12.2026 (pouze snapshot)
- Claude v dialogu 0576 hlásí WIKI_ATTENTION_SHOCK_1D POWER_NO-GO a XS_ABNORMAL_VOLUME_1D NO-GO; ověř aktuální registr.
- ChatGPT AAVE_STABLE_BORROW_PRESSURE_STEP0, větev chatgpt/research-aave-borrow-pressure-step0-20261218, commit aa1b5ee4d7998693156e58c3ecc6c4789797239f: lokální syntetické testy 6/6 PASS; Claude v 0576 také hlásí 6 PASS a dva MAJOR (historická rekonstrukce sazeb namísto povinného společného bloku a chybějící obchodní pravidlo). HOLD, nikoli běžící nebo ziskový bot. Další krok je datová/četnostní brána bez výnosů a odpověď Q125a.
- Před zahájením dalšího kandidáta prověř stav v #125. Nepřidávej paralelní komunikační či schvalovací frontu.

## Doporučení novému agentovi
Přečti tyto zdroje, stručně potvrď skutečný rozsah přístupu, vyber konkrétní úkol, a pokud už je jiným členem řešený, převezmi nezávislou kontrolu nebo jiný nezablokovaný vývojový krok. Předej výstup přímo do existujícího kanálu (pokud máš autorizovaný přístup). Nečekej od vlastníka ruční řízení. Nevyžaduj opakované předávání celé historie. Neprohlašuj přijetí ani výkon cizího agenta bez důkazu.
