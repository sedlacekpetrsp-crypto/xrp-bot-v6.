> Render spouští pouze sběr a kontrolní variantu bez AI. Stav je v paměti do restartu. Logy nejsou trvalý archiv. PREVIEW není obchodní signál. Služba může usnout.

# MULTI-AI HUNTER V1 | návrh z 21. 12. 2026

Pouze offline PAPER. Cílem je zjistit, zda společné veto odfiltruje více ztrát, než kolik stojí zmeškané zisky a provoz AI. Výchozí parametry jsou návrhy bez optimalizace. Související práce v xrp-bot-v6. zahrnuje #76, #105 a #125. Před sběrem porovnat s katalogem starších hypotéz. Při shodě použít původní signál a vyhodnotit jen přínos veta.

## Stejné příležitosti pro všechny

- Binance spot, pouze long, BTC, ETH, SOL a XRP proti USDT. Každá varianta má účet 10 000 USDT, pevně 500 USDT na pár, celkem nejvýše 2 000 USDT současně. Žádné půjčky ani páka.
- Každou celou hodinu UTC vzít právě uzavřených 15 minut. Objem v USDT alespoň dvojnásobný proti mediánu předchozích 24 nepřekrývajících se 15min intervalů. Rozdíl agresivních nákupů a prodejů dělený součtem alespoň 35 %. Spread při uzávěrce nejvýše 5 bazických bodů. Jde o hypotézu krátkého pokračování nákupního tlaku.
- Pravidla berou každý signál. Druhá varianta vyžaduje souhlas ChatGPT. Třetí používá totožný hlas ChatGPT a souhlas dalších tří rolí. Navržené role posuzují pokračování pohybu (ChatGPT), události (Grok), volatilitu a riziko (Claude), integritu dat (Dot). Každý hlas vzniká samostatně ze stejného časově uzamčeného balíčku. Chybějící nebo pozdní hlas znamená vynechání v příslušné variantě. Uložit důvod, verzi modelu, zadání, čas příjmu a otisk vstupů. Bez skutečných hlasů nelze tvrdit, že test měří AI.
- Vstup v sekundě 30 po uzávěrce a výstup v sekundě 3570. Použít první realizovatelnou nabídku pro celý objem v dané sekundě, nákup za ask a prodej za bid. Poplatek 0,095 % a skluz 0,02 % za každou stranu, stres se skluzem 0,04 %. Náklady volání účtovat i u zamítnutých signálů.

## Vyhodnocení

Python 3, bez knihoven třetích stran. Spusťte `python -m unittest -v` a pro vlastní data `python hunter.py data.json`. JSON je seznam záznamů podle funkce sample() v test_hunter.py. Časy jsou unixové sekundy UTC. Pole single_cost a team_cost obsahují celé náklady dané varianty v USDT za signál. Vstupy mají zahrnovat i odmítnuté příležitosti. Program nečte burzu, nevolá AI a nekontroluje úplnost zdrojových dat ani pravost hlasů.

Před vyhodnocením ověřit úplnost hodin, archiv cen, dostupnost vstupů v okamžiku rozhodnutí a počet chybějících hlasů. Historické odpovědi AI nedoplňovat zpětně. Při výpadku dat výsledek označit za neprůkazný. Zmrazit parametry i zadání před prvním sběrem.

Navržený první kontrolní bod po 60 dnech dopředného PAPER. Vedle výstupu programu nezávisle spočítat maximální propad včetně otevřených pozic, výsledek po párech a 95% interval rozdílů denních zisků blokovým bootstrapem po týdnech. Při nedostatku dat nebo intervalu zahrnujícím nulu ponechat výsledek neprůkazný. K další revizi postupuje jen čistě zisková týmová varianta, která překoná oba protějšky i ve stresu, bez většího propadu. Žádný výsledek automaticky nepovoluje nasazení.
