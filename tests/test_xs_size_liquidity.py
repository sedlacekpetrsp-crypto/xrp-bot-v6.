"""Syntetické testy XS_SIZE_LIQUIDITY_1D (bez sítě, bez reálných dat)."""
import numpy as np
import pytest

from research.xs_intraday_seasonality import engine as X
from research.xs_size_liquidity import engine as E
from research.xs_size_liquidity import evaluate as V

N_DAYS = (V.XE.END - V.XE.T0).days + 1
SRC = {"files": [{"url": "x", "checksum_ok": True}], "symbols": {}}


def panel(n_days=60, n_sym=14, seed=1, small_drift=0.0, mkt=None):
    """qvol rostoucí s indexem ⇒ S00 nejméně likvidní, S13 nejlikvidnější. small_drift = hodinový drift 6 nejméně likvidních."""
    rng = np.random.default_rng(seed)
    H = n_days * 24
    lr = rng.normal(0, 0.003, size=(H, n_sym))
    lr[:, :6] += small_drift
    if mkt is not None:
        lr += mkt(H)[:, None] * np.linspace(2.0, 0.5, n_sym)[None, :]   # malé = vysoká β
    close = 100 * np.exp(np.cumsum(lr, axis=0))
    open_ = np.vstack([np.full((1, n_sym), 100.0), close[:-1]])
    qv = np.tile(np.linspace(1e6, 1e7, n_sym)[None, :], (H, 1))
    return X.Panel([f"S{i:02d}USDT" for i in range(n_sym)], 1577836800000, open_, close, qv)


def test_schedule_long_least_liquid_short_most_liquid():
    p = panel()
    sch = E.strategy_schedule(p, 6, 30, 31)
    h0, h1, w = sch[0]
    assert (h0, h1) == (30 * 24, 31 * 24)
    assert {p.symbols[s] for s, v in w.items() if v > 0} == {f"S{i:02d}USDT" for i in range(6)}
    assert {p.symbols[s] for s, v in w.items() if v < 0} == {f"S{i:02d}USDT" for i in range(8, 14)}
    assert sum(w.values()) == pytest.approx(0) and sum(abs(v) for v in w.values()) == pytest.approx(1)


def test_schedule_no_lookahead_volume_of_day_d():
    p = panel()
    base = E.strategy_schedule(p, 6, 30, 30)[0][2]
    p.qvol[30 * 24:31 * 24, 0] = 1e15                       # objem dne D se do pořadí dne D nesmí promítnout
    assert E.strategy_schedule(p, 6, 30, 30)[0][2] == base
    assert E.strategy_schedule(p, 6, 31, 31)[0][2] != base


def test_schedule_requires_open_and_min_eligible():
    p = panel(n_sym=13)
    p.present[30 * 24, 12] = False                          # chybí open 00:00 ⇒ nezpůsobilý ⇒ 12 způsobilých
    assert len(E.strategy_schedule(p, 6, 30, 30)[0][2]) == 12
    p.present[30 * 24, 11] = False                          # 11 < 12 ⇒ hotovost
    assert E.strategy_schedule(p, 6, 30, 30)[0][2] == {}
    assert E.strategy_schedule(panel(), 8, 30, 30)[0][2] == {}   # 14 < 2·8


def test_low_turnover_with_stable_ranking():
    p = panel()
    res = X.simulate(p, E.strategy_schedule(p, 6, 31, 50), qvol30=X.day_tables(p)[1])
    trades = [t for t in res["trades"] if t[3] == "TRADE"]
    first_day_ms = p.hour_ms(31 * 24)
    later = sum(abs(t[4] * t[5]) for t in trades if first_day_ms < t[1] < p.hour_ms(50 * 24 + 23))
    assert later / res["capital"] / 19 < 0.05                # jen dorovnání vah, ne výměna koše
    assert X.replay(res["trades"], res["capital"])[0] < 1e-9


def test_alpha_regression_recovers_known_values():
    rng = np.random.default_rng(7)
    x = rng.normal(0, 0.02, 3000)
    y = 0.001 + 1.5 * x + rng.normal(0, 0.002, 3000)
    a, b, r2, t = E.alpha_regression(y, x)
    assert a == pytest.approx(0.001, abs=2e-4) and b == pytest.approx(1.5, abs=0.02) and r2 > 0.9 and t > 5
    a0, _, _, t0 = E.alpha_regression(1.5 * x + rng.normal(0, 0.002, 3000), x)
    assert abs(t0) < 3


def test_eval_noise_no_go_segments_closed():
    out, runs = V.evaluate(panel(n_days=N_DAYS, seed=3), SRC, 0)
    assert out["verdict"] == "NO-GO" and out["opened_segments"] == ["tuning"]
    assert not out["gates"]["G0"]["pass"] and out["replay_max_rel_err"] < 1e-9
    assert not any(k.startswith(("validation", "holdout")) for k in out["runs"])


def test_eval_planted_premium_opens_all_and_g8_computed(tmp_path):
    out, runs = V.evaluate(panel(n_days=N_DAYS, seed=4, small_drift=0.0004), SRC, 0)
    assert out["gates"]["G0"]["pass"] and out["opened_segments"] == ["tuning", "validation", "holdout"]
    assert set(out["gates"]) == {"G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"}
    assert out["gates"]["G8"]["validation"]["alpha_day"] > 0 and out["gates"]["G2"]["pass"]
    V.write(out, runs, str(tmp_path))
    assert (tmp_path / "results.json").exists() and (tmp_path / "trades.csv").exists()


def test_g8_rejects_pure_beta():
    """Malé coiny jen s vysokou β a kladným trhem: hrubý výnos kladný, ale alfa ~0 ⇒ G8 nesmí projít."""
    def mkt(H):
        return np.full(H, 0.0004) + np.random.default_rng(9).normal(0, 0.004, H)
    out, _ = V.evaluate(panel(n_days=N_DAYS, seed=5, mkt=mkt), SRC, 0)
    if "G8" in out["gates"]:
        assert not out["gates"]["G8"]["pass"]
    assert out["verdict"] != "GO"


def test_inconclusive_on_bad_checksum():
    out, _ = V.evaluate(panel(n_days=N_DAYS, seed=3), {"files": [{"url": "x", "checksum_ok": False}], "symbols": {}}, 0)
    assert out["verdict"] == "INCONCLUSIVE" and out["opened_segments"] == []
