# MAGMA 29. 12. 2026 – doplněk SPOT-LED 5m, PAPER krok 0

Účel: zjistit, zda se neobvyklý nákupní tlak objeví i tam, kde už
perpetual roste spolu se spotem a původní long se neaktivuje.
MAGMA je inspirační případ vybraný zpětně. Vyloučit jej z důkazu výkonnosti.
Žádný zásah do V4, změna univerza, nový sběr či objednávky.

## Postup pro archivní replay

Pro každý původní plný tick a každý tehdy způsobilý pár V3/V4 zavolat
research.magma_step0.classify(spot, perp, received_at, short_bins).
Použít první známé řádky Binance spot a normalizované OKX jako v closed_pair,
včetně 24 předchozích uzavřených 5m spot svíček. Běžný dotaz na 3 svíčky
nestačí. Bez doložené dostupnosti v čase rozhodnutí tick vykázat jako UNKNOWN.
Do short_bins patří výhradně úplné intervaly nuceného zavření shortů OKX
pro daný kontrakt v USDT včetně explicitně ověřených nul. Vzorkovaný feed,
24h součet, pozdější revize ani součet z jiné burzy nepoužít.

- Výchozí návrh před testem: watch při objemu v USDT alespoň 3× medián
  předchozích 24 intervalů, podílu agresivních nákupů nad 65 % a růstu
  spotu nad 0,2 % a pod 5 % za 5 minut.
- Potvrzení vyžaduje vyšší likvidace shortů než v každém z předchozích
  24 intervalů. Neznámé potvrzení evidovat odděleně.
- Vykázat počty platných a chybějících ticků, překryv s baseline_long,
  samostatné watch a potvrzené případy po symbolech a dnech.
  U MAGMA nejdřív ověřit tehdejší způsobilost a dostupnost dat.
  Porovnat první received_at s doloženým časem oznámení Upbit a zvlášť
  se zahájením obchodování. Čas zprávy nesmí být vstupem do signálu.

Pokud chybí historie nebo pokrytí, výsledek je nedostatek dat.
Teprve v dalším kroku na odděleném období porovnat původní V4, watch
a potvrzenou variantu včetně falešných poplachů, drawdownu a čistého P/L
při stejných limitech, adaptivním výstupu, kotaci po přijetí signálu,
spreadu, poplatku 0,095 % a skluzu 0,02 % za stranu a fundingu.
Bez ladění na MAGMA. Tento krok neměří výnosy.
