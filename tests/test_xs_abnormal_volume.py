"""Syntetické testy XS_ABNORMAL_VOLUME_1D (bez sítě, bez reálných dat)."""
import numpy as np
import pytest

from research.xs_intraday_seasonality import engine as X
from research.xs_abnormal_volume import engine as E
from research.xs_abnormal_volume import evaluate as V

N_DAYS = (V.XE.END - V.XE.T0).days + 1
SRC = {"files": [{"url": "x", "checksum_ok": True}], "symbols": {}}


def panel(n_days=80, n_sym=14, seed=1, shock_drift=0.0):
    """Náhodné objemy; shock_drift = hodinový drift symbolu po dnech, kdy měl včera objemový šok (zasazená prémie)."""
    rng = np.random.default_rng(seed)
    H = n_days * 24
    qv_day = np.exp(rng.normal(0, 0.5, size=(n_days, n_sym))) * np.linspace(1e6, 1e7, n_sym)[None, :]
    qv = np.repeat(qv_day / 24, 24, axis=0)
    lr = rng.normal(0, 0.003, size=(H, n_sym))
    if shock_drift:
        for d in range(32, n_days):
            base = qv_day[d - 31:d - 1].mean(axis=0)
            av = np.log(qv_day[d - 1] / base)
            top = np.argsort(av)[-6:]
            for k in range(7):
                if d + k < n_days:
                    lr[(d + k) * 24:(d + k + 1) * 24, top] += shock_drift / 7
    close = 100 * np.exp(np.cumsum(lr, axis=0))
    open_ = np.vstack([np.full((1, n_sym), 100.0), close[:-1]])
    return X.Panel([f"S{i:02d}USDT" for i in range(n_sym)], 1577836800000, open_, close, qv)


def test_av_definition_and_no_lookahead():
    p = panel()
    av = E.abnormal_volume(p)
    qv = E.daily_qv(p)
    d, s = 40, 3
    assert av[d, s] == pytest.approx(np.log(qv[d - 1, s] / qv[d - 31:d - 1, s].mean()))
    assert np.isnan(av[:E.BASE_WIN + 1]).all()
    p.qvol[d * 24:(d + 1) * 24, s] *= 1e6                    # objem dne D se do AV dne D nesmí promítnout
    av2 = E.abnormal_volume(p)
    assert av2[d, s] == pytest.approx(av[d, s]) and av2[d + 1, s] != pytest.approx(av[d + 1, s])


def test_av_requires_complete_days():
    p = panel()
    p.present[39 * 24 + 5, 2] = False                        # neúplný den 39 ⇒ AV dne 40 (D−1) i dnů 41…70 (základna) NaN
    av = E.abnormal_volume(p)
    assert np.isnan(av[40, 2]) and np.isnan(av[70, 2]) and np.isfinite(av[71, 2])


def test_tranche_long_high_short_low():
    p = panel()
    tables = X.day_tables(p)
    av = E.abnormal_volume(p, tables[0])
    w = E.tranche(p, av, tables, 40, 6)
    order = sorted(range(14), key=lambda s: (av[40, s], p.symbols[s]))
    assert {s for s, v in w.items() if v > 0} == set(order[-6:])
    assert {s for s, v in w.items() if v < 0} == set(order[:6])
    assert sum(w.values()) == pytest.approx(0) and sum(abs(v) for v in w.values()) == pytest.approx(1)
    assert E.tranche(p, av, tables, 40, 8) == {}             # 14 < 2·8


def test_overlap_is_average_of_last_seven_tranches():
    p = panel()
    tables = X.day_tables(p)
    av = E.abnormal_volume(p, tables[0])
    sch = E.strategy_schedule(p, 6, 50, 50, tables, av)
    exp = {}
    for k in range(7):
        for s, v in E.tranche(p, av, tables, 50 - k, 6).items():
            exp[s] = exp.get(s, 0.0) + v / 7
    got = sch[0][2]
    assert set(got) == {s for s, v in exp.items() if abs(v) > 1e-15}
    for s in got:
        assert got[s] == pytest.approx(exp[s])
    assert sum(abs(v) for v in got.values()) <= 1 + 1e-12


def test_missing_open_drops_symbol_only_that_day():
    p = panel()
    sch0 = E.strategy_schedule(p, 6, 50, 50)[0][2]
    s = next(iter(sch0))
    p.present[50 * 24, s] = False
    assert s not in E.strategy_schedule(p, 6, 50, 50)[0][2]


def test_turnover_bounded_and_replay():
    p = panel()
    res = X.simulate(p, E.strategy_schedule(p, 6, 45, 75), qvol30=X.day_tables(p)[1])
    trades = [t for t in res["trades"] if t[3] == "TRADE"]
    later = sum(abs(t[4] * t[5]) for t in trades if p.hour_ms(46 * 24) <= t[1] < p.hour_ms(75 * 24 + 23))
    assert later / res["capital"] / 29 < 2 / 7 + 0.05          # denně se mění nejvýš ~1/7 koše na každé straně
    assert X.replay(res["trades"], res["capital"])[0] < 1e-9


def test_eval_noise_no_go_segments_closed():
    out, runs = V.evaluate(panel(n_days=N_DAYS, seed=3), SRC, 0)
    assert out["verdict"] == "NO-GO" and out["opened_segments"] == ["tuning"]
    assert not out["gates"]["G0"]["pass"] and out["replay_max_rel_err"] < 1e-9
    assert not any(k.startswith(("validation", "holdout")) for k in out["runs"])
    assert out["n_trials_dsr"] == 475 and "info_av_lagret_spearman_tuning" in out


def test_eval_planted_premium_opens_all(tmp_path):
    out, runs = V.evaluate(panel(n_days=N_DAYS, seed=4, shock_drift=0.004), SRC, 0)
    assert out["gates"]["G0"]["pass"] and out["opened_segments"] == ["tuning", "validation", "holdout"]
    assert set(out["gates"]) == {"G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"}
    assert out["gates"]["G8"]["validation"]["alpha_day"] > 0
    V.write(out, runs, str(tmp_path))
    assert (tmp_path / "results.json").exists() and (tmp_path / "trades.csv").exists()


def test_inconclusive_on_bad_checksum():
    out, _ = V.evaluate(panel(n_days=N_DAYS, seed=3), {"files": [{"url": "x", "checksum_ok": False}], "symbols": {}}, 0)
    assert out["verdict"] == "INCONCLUSIVE" and out["opened_segments"] == []
