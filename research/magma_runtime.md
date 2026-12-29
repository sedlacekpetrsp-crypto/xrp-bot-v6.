# MAGMA PAPER – provozní návrh pro #195

Souhlas vlastníka a0deb912, až po kontrolách. Tento text nahrazuje pro
provoz původní offline rozsah kroku 0. Jde o spotová pozorování bez příkazů
a bez změny pozic. Není to simulátor plnění ani důkaz výnosnosti.

Každých 5 min v čase +35 až +70 s proběhne přes společný spot_get
jeden veřejný Binance 24h ticker dotaz. USDT páry po vyloučení V3 a
kontrole čerstvosti se porovnají proti předchozímu vzorku podle lastPrice.
Po startu nebo mezeře první okno jen založí srovnávací ceny.
Nejvýše 12 nejvíce rostoucích párů dostane postupně po jednom dotazu
na 26 svíček. Jde o limit zátěže, nikoli ověřené optimum. První výběr
používá okamžitou cenu po uzávěrce, proto nikdy nedatovat výsledek k end.
Sledovat received, případné výnosy zkoumat až po něm.

Pouze uzavřené svíčky pro watch podle magma_step0. Žádné potvrzení
likvidacemi, bez dat z perpetualů. Chybějící údaje nejsou nulový signál.
Mimo Binance spot, při nedostatečné historii nebo mimo shortlist může
skener růst minout. Selhání zdroje, timeout nebo DB způsobí UNKNOWN,
nový start přeruší srovnání. Žádný zpětný dopočet.
Sdílený cooldown při 418/429 může ovlivnit V3/V4. Před nasazením ověřit
rezervu limitů a souběh se sběrem V3, latence a pokrytí včetně 60/60.
Spouštět pouze s jedním pracovníkem na existující službě.

Kontrola: python -m unittest test_magma_step0 test_magma_scan test_magma_runtime
a kompletní CI s PostgreSQL. Ověřit po restartu /magma-paper/status,
running, fresh, orders_enabled=false, checked vs selected, růst bar_ms
v magma_paper_windows a beze změny účty V4. Při dopadu na provoz vypnout
MAGMA_PAPER_DISABLED=1 a restartovat nebo obnovit předchozí verzi.
Historii neodstraňovat. Žádná další služba ani změna tarifu.
