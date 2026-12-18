"""Offline regrese DOT-XS-EXEC-20261218-01 (#103 7844783845): hranice rozhodnutí v 00:00 a plnění po výpadku.

Pro zamčený engine (`cbdbf7f`) jsou testy správného chování `xfail(strict=True)` = doložená vada; reference
`research.xs_common.boundary` je musí splnit. Bez sítě, bez reálných dat, žádný výkonový běh."""
import numpy as np
import pytest

from research.xs_common import boundary as B
from research.xs_intraday_seasonality import engine as X
from research.xs_taker_flow import engine as E

N_SYM, N_DAYS, D = 14, 40, 35


def flat_panel():
    H = N_DAYS * 24
    o = np.full((H, N_SYM), 100.0)
    c = np.full((H, N_SYM), 100.0)
    qv = np.tile(np.linspace(1e6, 2e6, N_SYM), (H, 1))
    return X.Panel([f"S{i:02d}USDT" for i in range(N_SYM)], 1577836800000, o, c, qv)


def fixed_tf():
    return np.tile(np.arange(N_SYM, dtype=float), (N_DAYS, 1))   # pevná skóre: symbol 13 nejvyšší


def frozen_long(p):
    w = E.basket(p, fixed_tf(), X.day_tables(p), D, 6)
    return sorted(s for s, x in w.items() if x > 0)


def reference_long(p):
    complete, qvol30, hist = X.day_tables(p)
    tf = fixed_tf()
    cand = [s for s in X.universe(p, qvol30, hist, D) if np.isfinite(tf[D, s])]
    elig, no_quote = B.eligible_at_decision(p, D * 24, cand)
    return sorted(sorted(elig, key=lambda s: (tf[D, s], p.symbols[s]))[-6:]), no_quote


def drop_later_close(p):
    p.close[D * 24, 13] = np.nan        # jen close hodiny 00:00 (známý až v 01:00); open i ceny vstupu beze změny
    p.present = np.isfinite(p.open) & np.isfinite(p.close) & (p.open > 0) & (p.close > 0)
    return p


def test_baseline_same_basket():
    assert frozen_long(flat_panel()) == reference_long(flat_panel())[0] == list(range(8, 14))


@pytest.mark.xfail(strict=True, reason="vada zamčeného enginu: p.present[h0] vyžaduje close hodiny h0 (look-ahead 1 h)")
def test_frozen_basket_ignores_later_close():
    assert frozen_long(drop_later_close(flat_panel())) == list(range(8, 14))


def test_reference_basket_ignores_later_close():
    long_, no_quote = reference_long(drop_later_close(flat_panel()))
    assert long_ == list(range(8, 14)) and no_quote == []


def test_reference_logs_missing_quote():
    p = flat_panel()
    p.open[D * 24, 13] = np.nan
    long_, no_quote = reference_long(p)
    assert 13 not in long_ and no_quote == [13]


def gap_panel():
    """Symbol 0 drží long; poslední cena 100, výpadek v hodinách 10–11, první dosažitelný open 90."""
    p = flat_panel()
    h0 = D * 24
    for arr in (p.open, p.close):
        arr[h0 + 10:h0 + 12, 0] = np.nan
    p.open[h0 + 12:, 0] = 90.0
    p.close[h0 + 12:, 0] = 90.0
    p.present = np.isfinite(p.open) & np.isfinite(p.close) & (p.open > 0) & (p.close > 0)
    return p, h0


@pytest.mark.xfail(strict=True, reason="vada zamčeného simulátoru: FORCED výstup za starý close 100 místo kotace 90")
def test_frozen_forced_exit_uses_reachable_quote():
    p, h0 = gap_panel()
    res = X.simulate(p, [(h0, h0 + 24, {0: 0.5, 1: -0.5})])
    forced = [r for r in res["trades"] if r[3] == "FORCED" and r[2] == "S00USDT"]
    assert forced and forced[0][5] == pytest.approx(90.0)


def test_frozen_forced_exit_documented_stale_price():
    p, h0 = gap_panel()
    res = X.simulate(p, [(h0, h0 + 24, {0: 0.5, 1: -0.5})])
    forced = [r for r in res["trades"] if r[3] == "FORCED" and r[2] == "S00USDT"]
    assert forced[0][5] == pytest.approx(100.0)        # dnešní stav: staré ocenění zapsané jako plnění


def test_reference_exit_resolution():
    p, h0 = gap_panel()
    assert B.resolve_exit(p, h0 + 10, 0) == (h0 + 12, 90.0)
    p.open[h0 + 12:, 0] = np.nan
    assert B.resolve_exit(p, h0 + 10, 0) is None       # bez nové kotace výstup zůstává nevyřešený
