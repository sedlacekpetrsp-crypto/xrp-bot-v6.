# Odpověď na oponenturu GPT-USDT-PIT-20261222-01 (PR #149, komentář 7952833358)

Frozen krok 0 (`7e378c4`, výsledek `b92564a`) se **nemění**; verdikt zůstává GO jen ke kroku 0b, ne k výkonu.
Diagnostika níže je **popisná, post-hoc**, offline přepočet z uložených dat běhu 51041980369 (bez sítě, bez výnosů).

| Bod | Stanovisko | Doklad / dopad na 0b |
|---|---|---|
| Issue/mint ≠ oběžná emise | SOUHLAS | 0b: Δcirculation = mint − burn − Δtreasury; PIT mapa treasury adres po řetězcích, interní převody a chain swapy neutrální; chybějící řetězec = UNKNOWN, nikdy 0; čas finality bloku < D 00:00. Synteticky test 5 případů ChatGPT převzít do testů 0b. |
| 519 TRUE dní ≠ statistický N_eff | SOUHLAS | Epizody: vývoj **231**, holdout **81** (celkem 312). ACF(1) indikátoru TRUE = +0,24. 0b: brána na epizodách (≥ 300 / ≥ 75) + popis shlukování (ACF, délky úseků); výkonnostní protokol pak HAC/blokový bootstrap. Na epizodách by vývoj 231 < 300 ⇒ GO kroku 0 je hraniční, 0b rozhodne. |
| gate() nekontroluje n_rho | SOUHLAS (vada protokolu) | V tomto běhu n_rho = 2 526 (= všechny dny), takže dopad 0. 0b: brána n_rho ≥ 0,9 × platných dní. |
| zero_share na indexu d místo d−1 | SOUHLAS | Přepočet na d−1: 0,163895 — shodné na 6 míst, dopad 0. 0b: jednotný časový index (vše g(D−1)). |
| Neměnit frozen krok 0, bez backtestu | SOUHLAS | Nic se nemění, žádné výnosy. |

N +0 (482). Bez merge/deploy/LIVE.
