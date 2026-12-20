"""Syntetické testy jádra XS_INTRADAY_SEASONALITY_4H (bez sítě, bez reálných dat)."""
import math

import numpy as np
import pytest

from research.xs_intraday_seasonality import engine as E


def make_panel(n_sym=14, n_days=40, seed=1, drift=None, names=None):
    rng = np.random.default_rng(seed)
    H = n_days * 24
    names = names or [f"S{i:02d}USDT" for i in range(n_sym)]
    lr = rng.normal(0, 0.002, size=(H, n_sym))
    if drift is not None:
        lr += drift(H, n_sym)
    close = 100 * np.exp(np.cumsum(lr, axis=0))
    open_ = np.vstack([np.full((1, n_sym), 100.0), close[:-1]])
    qvol = np.tile(np.linspace(5e7, 1e8, n_sym)[None, :], (H, 1))  # S13 nejlikvidnější
    return E.Panel(names, 1577836800000, open_, close, qvol)


def test_excluded():
    assert E.excluded("USDCUSDT") and E.excluded("BTCUSDT_230331") and E.excluded("BTCBUSD")
    assert not E.excluded("XRPUSDT") and E.excluded("FDUSDUSDT") and not E.excluded("1000PEPEUSDT")


def test_slip_bands():
    assert E.slip_rate(1e9) == 0.0002 and E.slip_rate(5e8) == 0.0005 and E.slip_rate(2.99e8) == 0.0010


def test_universe_pit_history_and_volume():
    p = make_panel(n_sym=3, n_days=40)
    p.present[:24 * 15, 2] = False                        # S02 má prvních 15 dní díru
    _, qv, hist = E.day_tables(p)
    assert hist[30, 0] == 30 and hist[30, 2] == 15
    assert E.universe(p, qv, hist, 29) == []              # nikdo nemá 30 úplných dní před D=29
    assert E.universe(p, qv, hist, 30) == [1, 0]          # dle objemu, S02 ještě nezpůsobilý
    # qvol30 = součet D−30…D−1, žádný den D samotný (look-ahead)
    p.qvol[24 * 30:24 * 31, 0] = 1e15
    _, qv2, _ = E.day_tables(p)
    assert qv2[30, 0] == qv[30, 0] and qv2[31, 0] > 1e15


def test_block_return_and_scores_no_lookahead():
    p = make_panel(n_sym=2, n_days=25)
    br = E.block_returns(p)
    h0 = 3 * 24 + 2 * 4
    assert br[3, 2, 0] == pytest.approx(math.log(p.close[h0 + 3, 0] / p.open[h0, 0]))
    sc = E.scores(br, 20)
    assert np.isnan(sc[19]).all()
    assert sc[20, 1, 1] == pytest.approx(br[0:20, 1, 1].mean())
    # změna dne D se do skóre dne D nepromítne
    p.close[20 * 24 + 7, 1] *= 5
    sc2 = E.scores(E.block_returns(p), 20)
    assert sc2[20, 1, 1] == pytest.approx(sc[20, 1, 1])
    # chybějící svíčka ⇒ výnos bloku NaN ⇒ skóre NaN na 20 dní
    p.present[5 * 24 + 4, 0] = False
    sc3 = E.scores(E.block_returns(p), 20)
    assert np.isnan(sc3[20, 1, 0]) and np.isnan(sc3[24, 1, 0]) and np.isfinite(sc3[20, 1, 1])


def test_schedule_legs_dollar_neutral_and_cash_when_few():
    p = make_panel(n_sym=14, n_days=40)
    sch = E.strategy_schedule(p, 20, 30, 31)
    assert len(sch) == 12
    for h0, h1, w in sch:
        assert h1 - h0 == 4
        assert len(w) == 12 and sum(w.values()) == pytest.approx(0) and sum(abs(v) for v in w.values()) == pytest.approx(1)
    p.present[24 * 25: 24 * 26, 0:3] = False               # 3 symboly bez skóre ⇒ 11 < 12 ⇒ hotovost
    sch = E.strategy_schedule(p, 20, 30, 30)
    assert all(w == {} for _, _, w in sch)


def test_signal_picks_persistent_blocks():
    """Symboly S00–S05 rostou vždy v bloku 2, S08–S13 v něm klesají ⇒ long/short přesně tyto koše."""
    def drift(H, S):
        d = np.zeros((H, S))
        for h in range(H):
            if (h % 24) // 4 == 2:
                d[h, :6] = 0.003
                d[h, 8:] = -0.003
        return d
    p = make_panel(n_sym=14, n_days=40, drift=drift)
    sch = E.strategy_schedule(p, 20, 30, 39)
    for h0, _, w in sch:
        if (h0 % 24) // 4 == 2:
            assert {s for s, v in w.items() if v > 0} == set(range(6))
            assert {s for s, v in w.items() if v < 0} == set(range(8, 14))
    res = E.simulate(p, sch, mult=1.0)
    g = [b[3] for b in res["blocks"] if (b[0] % 24) // 4 == 2]
    assert np.mean(g) > 0.0025                            # ≈ 4 h × 0,3 % × (long + short)/2


def test_costs_scale_and_funding_and_replay():
    p = make_panel(n_sym=14, n_days=40)
    sch = E.strategy_schedule(p, 20, 30, 35)
    r1, r2, r3 = (E.simulate(p, sch, mult=m) for m in (1, 2, 3))
    c1 = sum(b[4] for b in r1["blocks"])
    c2 = sum(b[4] for b in r2["blocks"])
    assert c2 == pytest.approx(2 * c1, rel=0.02)
    assert r1["blocks"][-1][5] > r2["blocks"][-1][5] > r3["blocks"][-1][5]
    kinds = [row[3] for row in r1["trades"]]
    n_fund = kinds.count("FUNDING")
    assert n_fund == 3 * 6 * 12                            # 3 zúčtování/den × 6 dní × 12 noh
    # první rebalanc: obrat 1 × E, náklad = (fee + pásmo 0,02 %, 30d objem ≥ 1 mld) × 10 000 (+ funding 0,01 % v 00:00)
    first = r1["blocks"][0]
    assert first[4] * first[2] == pytest.approx(10_000 * (E.FEE + 0.0002) + 10_000 * E.FUNDING, rel=0.01)
    for r in (r1, r2, r3):
        err, cash, q = E.replay(r["trades"])
        assert err < 1e-9 and not q and cash == pytest.approx(r["blocks"][-1][5])


def test_forced_close_on_missing_hour():
    p = make_panel(n_sym=14, n_days=40)
    sch = E.strategy_schedule(p, 20, 30, 30)
    h0, _, w = sch[1]
    s = next(iter(w))
    p.present[h0 + 2, s] = False                          # díra uvnitř držení
    res = E.simulate(p, sch, mult=1.0)
    forced = [r for r in res["trades"] if r[3] == "FORCED"]
    assert len(forced) == 1 and forced[0][2] == p.symbols[s]
    assert forced[0][5] == pytest.approx(p.close[h0 + 1, s])
    assert res["missing_legs"] == 1
    assert E.replay(res["trades"])[0] < 1e-9


def test_benchmark_long_only_and_dd_nw():
    p = make_panel(n_sym=5, n_days=40)
    sch = E.benchmark_schedule(p, 30, 35)
    assert all(sum(w.values()) == pytest.approx(1) for _, _, w in sch)
    res = E.simulate(p, sch)
    eq = E.daily_equity(res)
    assert len(eq) == 7 and E.replay(res["trades"])[0] < 1e-9
    assert E.max_dd([1, 2, 1, 3]) == pytest.approx(0.5)
    x = np.r_[np.ones(50), -np.ones(50)] * 0.01 + 0.001
    assert abs(E.newey_west_t(x)) < abs(x.mean() / (x.std() / 10))   # autokorelace snižuje t
