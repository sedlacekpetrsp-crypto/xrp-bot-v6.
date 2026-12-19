"""Syntetické testy XS_TAKER_FLOW_IMBALANCE_1D (bez sítě, bez reálných dat)."""
import csv

import numpy as np
import pytest

from research.xs_intraday_seasonality import engine as X
from research.xs_taker_flow import engine as E
from research.xs_taker_flow import evaluate as V
from research.xs_taker_flow import fetch_taker as FT

N_DAYS = (V.XE.END - V.XE.T0).days + 1
SRC = {"files": [{"url": "x", "checksum_ok": True}], "symbols": {}}


def panel(n_days=80, n_sym=14, seed=1, flow_drift=0.0):
    """Náhodné objemy a taker podíly; flow_drift = denní drift dne D pro 6 symbolů s nejvyšším 5d TF (zasazená hrana)."""
    rng = np.random.default_rng(seed)
    H = n_days * 24
    qv_day = np.exp(rng.normal(0, 0.3, size=(n_days, n_sym))) * np.linspace(1e6, 1e7, n_sym)[None, :]
    tbr_day = np.clip(0.5 + rng.normal(0, 0.03, size=(n_days, n_sym)), 0.05, 0.95)
    qv = np.repeat(qv_day / 24, 24, axis=0)
    tb = np.repeat(qv_day * tbr_day / 24, 24, axis=0)
    lr = rng.normal(0, 0.003, size=(H, n_sym))
    if flow_drift:
        for d in range(5, n_days):
            tf = tbr_day[d - 5:d].mean(axis=0)
            top = np.argsort(tf)[-6:]
            lr[d * 24:(d + 1) * 24, top] += flow_drift / 24
    close = 100 * np.exp(np.cumsum(lr, axis=0))
    open_ = np.vstack([np.full((1, n_sym), 100.0), close[:-1]])
    return X.Panel([f"S{i:02d}USDT" for i in range(n_sym)], 1577836800000, open_, close, qv), tb


def test_ratio_and_score_definition_no_lookahead():
    p, tb = panel()
    tbr = E.taker_ratio(p, tb)
    tf = E.taker_score(tbr)
    d, s = 40, 3
    qd = p.qvol[(d - 1) * 24:d * 24, s].sum()
    assert tbr[d - 1, s] == pytest.approx(tb[(d - 1) * 24:d * 24, s].sum() / qd)
    assert tf[d, s] == pytest.approx(tbr[d - 5:d, s].mean() - 0.5)
    assert np.isnan(tf[:5]).all()
    tb[d * 24:(d + 1) * 24, s] = p.qvol[d * 24:(d + 1) * 24, s]   # tok dne D se do TF dne D nesmí promítnout
    tf2 = E.taker_score(E.taker_ratio(p, tb))
    assert tf2[d, s] == pytest.approx(tf[d, s]) and tf2[d + 1, s] != pytest.approx(tf[d + 1, s])


def test_invalid_days_break_score():
    p, tb = panel()
    tb[30 * 24 + 3, 2] = np.nan                                 # chybí taker hodina dne 30 ⇒ TF dnů 31…35 NaN
    tb[50 * 24:51 * 24, 4] = p.qvol[50 * 24:51 * 24, 4] * 1.5    # tb > qv ⇒ neplatný den 50
    p.present[60 * 24 + 1, 5] = False                            # neúplný den 60
    tf = E.taker_score(E.taker_ratio(p, tb))
    assert np.isnan(tf[31:36, 2]).all() and np.isfinite(tf[36, 2]) and np.isfinite(tf[30, 2])
    assert np.isnan(tf[51:56, 4]).all() and np.isfinite(tf[56, 4])
    assert np.isnan(tf[61:66, 5]).all()


def test_basket_long_high_short_low():
    p, tb = panel()
    tables = X.day_tables(p)
    tf = E.taker_score(E.taker_ratio(p, tb, tables[0]))
    w = E.basket(p, tf, tables, 40, 6)
    order = sorted(range(14), key=lambda s: (tf[40, s], p.symbols[s]))
    assert {s for s, v in w.items() if v > 0} == set(order[-6:])
    assert {s for s, v in w.items() if v < 0} == set(order[:6])
    assert sum(w.values()) == pytest.approx(0) and sum(abs(v) for v in w.values()) == pytest.approx(1)
    assert E.basket(p, tf, tables, 40, 8) == {}                  # 14 < 2·8


def test_missing_open_drops_symbol_and_replay():
    p, tb = panel()
    tf = E.taker_score(E.taker_ratio(p, tb))
    sch0 = E.strategy_schedule(p, tf, 6, 50, 50)[0][2]
    s = next(iter(sch0))
    p.present[50 * 24, s] = False
    assert s not in E.strategy_schedule(p, tf, 6, 50, 50)[0][2]
    res = X.simulate(p, E.strategy_schedule(p, tf, 6, 45, 75), qvol30=X.day_tables(p)[1])
    assert X.replay(res["trades"], res["capital"])[0] < 1e-9


def test_invalid_share():
    p, tb = panel()
    tables = X.day_tables(p)
    assert E.invalid_share(p, E.taker_ratio(p, tb, tables[0]), tables, 31, 79) == 0.0
    tb[:, 0] = np.nan
    assert E.invalid_share(p, E.taker_ratio(p, tb, tables[0]), tables, 31, 79) > 0.01


def test_parse_rows_and_load_taker(tmp_path):
    txt = ("open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n"
           "1577836800000,1,2,0.5,1.5,10,1577840399999,15,3,4,6,0\n"
           "1577840400000000,1.5,2,1,1.2,10,1577843999999,12,3,4,5,0\n"
           "1577844000000,1.2,2,1,1.3,10,1577847599999,13,3\n")
    rows = FT.parse_rows(txt)
    assert rows[0] == (1577836800000, 1.0, 1.5, 15.0, 6.0) and rows[1][0] == 1577840400000 and rows[2][4] == ""
    d = tmp_path / "data"
    d.mkdir()
    with open(d / "AAAUSDT.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["open_time_ms", "open", "close", "quote_volume", "taker_buy_quote_volume"])
        w.writerows(rows)
    p, off = V.XE.load_panel(str(d))
    tb = E.load_taker(str(d), p)
    assert off == 0 and tb[0, 0] == 6.0 and tb[1, 0] == 5.0 and np.isnan(tb[2, 0]) and p.qvol[2, 0] == 13.0


def test_eval_noise_no_go_segments_closed():
    p, tb = panel(n_days=N_DAYS, seed=3)
    out, runs = V.evaluate(p, tb, SRC, 0)
    assert out["verdict"] == "NO-GO" and out["opened_segments"] == ["tuning"]
    assert not out["gates"]["G0"]["pass"] and out["replay_max_rel_err"] < 1e-9
    assert not any(k.startswith(("validation", "holdout")) for k in out["runs"])
    assert out["n_trials_dsr"] == 478 and "info_tf_ret5_spearman_tuning" in out
    assert out["taker_invalid_share_tuning"] == 0.0


def test_eval_planted_flow_opens_all(tmp_path):
    p, tb = panel(n_days=N_DAYS, seed=4, flow_drift=0.01)
    out, runs = V.evaluate(p, tb, SRC, 0)
    assert out["gates"]["G0"]["pass"] and out["opened_segments"] == ["tuning", "validation", "holdout"]
    assert set(out["gates"]) == {"G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"}
    assert out["gates"]["G8"]["validation"]["alpha_day"] > 0
    V.write(out, runs, str(tmp_path))
    assert (tmp_path / "results.json").exists() and (tmp_path / "trades.csv").exists()


def test_inconclusive_on_bad_checksum_and_missing_taker():
    p, tb = panel(n_days=N_DAYS, seed=3)
    out, _ = V.evaluate(p, tb, {"files": [{"url": "x", "checksum_ok": False}], "symbols": {}}, 0)
    assert out["verdict"] == "INCONCLUSIVE" and out["opened_segments"] == []
    tb[:, :3] = np.nan
    out, _ = V.evaluate(p, tb, SRC, 0)
    assert out["verdict"] == "INCONCLUSIVE" and out["opened_segments"] == ["tuning"]
