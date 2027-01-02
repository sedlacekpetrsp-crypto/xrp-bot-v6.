"""Syntetické testy kroku 0 XS_REALIZED_SKEW_1D (bez sítě, bez dat, bez výnosů)."""
import math
import random
from datetime import date, timedelta

from research.xs_rskew_step0 import audit as T

D = date(2024, 3, 1)
Y = D - timedelta(days=1)


def _bars(rets):
    out, p = {}, 1.0
    for k, r in enumerate(rets):
        out[k] = (p, p * math.exp(r))
        p *= math.exp(r)
    return out


def _spot(days=40, qv=1000.0, close=1.0):
    return {D - timedelta(days=k): (qv, qv / 2, close) for k in range(1, days + 1)}


def test_parse_1d_and_5m():
    t = "open_time,o,h,l,c,v,ct,qv,n,tbb,tbq,i\n1735689600000,1,1,1,2.5,1,0,200,7,0,120,0\n"
    assert T.parse_1d(t) == {date(2025, 1, 1): (200.0, 120.0, 2.5)}
    t5 = "1735689600000000,2,3,1,2.2,1,0,1,1,0,0,0\n1735689900000,2.2,3,1,2.0,1,0,1,1,0,0,0\n1735776000000,9,9,9,9,1,0,1,1,0,0,0\n"
    out = T.parse_5m(t5, {date(2025, 1, 1)})
    assert out == {date(2025, 1, 1): {0: (2.0, 2.2), 1: (2.2, 2.0)}}


def test_symmetric_returns_zero_skew():
    rets = [0.01 if k % 2 == 0 else -0.01 for k in range(T.BARS)]
    rsk, rvol, rkurt = T.realized_moments(_bars(rets))
    assert abs(rsk) < 1e-9 and abs(rvol - math.sqrt(T.BARS) * 0.01) < 1e-12 and abs(rkurt - 1.0) < 1e-9


def test_single_jump_positive_skew_sign_and_scale_invariance():
    rets = [0.001 * (1 if k % 2 else -1) for k in range(T.BARS)]
    rets[100] = 0.05
    a = T.realized_moments(_bars(rets))[0]
    b = T.realized_moments(_bars([3 * r for r in rets]))[0]
    assert a > 5 and abs(a - b) < 1e-9
    rets[100] = -0.05
    assert T.realized_moments(_bars(rets))[0] < -5


def test_missing_or_bad_bar_invalid():
    rets = [0.001 * (1 if k % 2 else -1) for k in range(T.BARS)]
    b = _bars(rets)
    del b[5]
    assert T.realized_moments(b) is None
    b = _bars(rets)
    b[7] = (0.0, 1.0)
    assert T.realized_moments(b) is None
    assert T.realized_moments(_bars([0.0] * T.BARS)) is None
    assert T.realized_moments(None) is None


def test_daily_features_and_lookahead():
    s = _spot()
    s[Y] = (2000.0, 1000.0, 1.1)
    f = T.daily_features(s, D)
    assert abs(f["ret1d"] - math.log(1.1)) < 1e-12 and abs(f["av"] - math.log(2.0)) < 1e-12
    assert abs(f["size"] - math.log(2000.0 + 29 * 1000.0)) < 1e-9
    s[D] = (1e9, 1.0, 100.0)                     # den D (budoucnost) nesmí nic změnit
    assert T.daily_features(s, D) == f
    s2 = _spot(days=20)
    s2[Y] = (2000.0, 1000.0, 1.1)
    g = T.daily_features(s2, D)
    assert g["av"] is None and g["size"] is None and g["ret1d"] is not None


def test_perp_ok_daily():
    p = {"XUSDT": {Y: (5.0, 1.0, 1.0)}, "1000YUSDT": {D: (5.0, 1.0, 1.0)}}
    assert T.perp_ok(p, ("XUSDT",), D)
    assert not T.perp_ok(p, ("1000YUSDT",), D)            # jen svíčka D (budoucí) ⇒ neobchodovatelné
    assert not T.perp_ok({"XUSDT": {Y: (0.0, 0.0, 1.0)}}, ("XUSDT",), D)


def test_day_status_and_legs_direction():
    assert T.day_status(19, list(range(20))) == "univ_lt20"
    assert T.day_status(20, list(range(15))) == "incomplete"
    v = [float(i) for i in range(20)]
    assert T.day_status(20, v) == "valid"
    v2 = v[:]
    v2[14] = v2[15]
    assert T.day_status(20, v2) == "tie"
    rows = [{"sym": f"S{i:02d}", "rsk": float(i)} for i in range(20)]
    lo, sh = T.legs(rows)
    assert lo == {f"S{i:02d}" for i in range(5)} and sh == {f"S{i:02d}" for i in range(15, 20)}


def test_survivorship_counts_only_ended_members():
    last = {"AUSDT": date(2022, 5, 1), "BUSDT": date(2026, 11, 30), "CUSDT": date(2026, 10, 31), "DUSDT": date(2021, 1, 1)}
    s = T.survivorship(last, {"AUSDT", "BUSDT", "CUSDT"})
    assert s["s_del"] == 2 and s["dead"] == ["AUSDT", "CUSDT"]


def _panel(seed=3, ndays=60, start=date(2020, 1, 1)):
    rnd = random.Random(seed)
    panel = []
    for i in range(ndays):
        d = start + timedelta(days=i)
        for k in range(20):
            x = rnd.gauss(0, 1)
            panel.append({"D": d, "rank": k + 1, "sym": f"S{k:02d}", "valid": True, "rsk": x,
                          "ret1d": 0.3 * x + rnd.gauss(0, 1), "rvol": rnd.random(), "av": rnd.gauss(0, 1),
                          "size": rnd.gauss(0, 1), "tf5": rnd.gauss(0, 1), "rkurt": rnd.random()})
    return panel


def test_analyze_matches_recount_and_gate_order(tmp_path):
    panel = _panel()
    p = tmp_path / "panel.csv.gz"
    T.write_panel(p, panel)
    back = T.read_panel(p)
    res = T.analyze(back, {"s_del": 7, "dead": [], "ever": 20})
    rc = T.recount(back)
    assert res["segments"]["dev"]["eligible_days"] == rc["dev"]["eligible_days"] == 60
    assert abs(res["segments"]["dev"]["neff"] - rc["dev"]["neff"]) < 1e-9
    for k in T.CONTROLS:
        assert abs(res["rho_mean"][k] - rc[f"rho_{k}"]) < 1e-9
    assert res["gate"]["verdict"] == "POWER_NO-GO"
    assert T.analyze(back, {"s_del": 4, "dead": [], "ever": 20})["gate"]["verdict"] == "BLOCKER_SURVIVORSHIP"
    assert 0 <= res["rho_share_ge05_dev"]["ret1d"] <= 1 and res["rho_abs_mean_dev"]["ret1d"] >= abs(res["rho_mean"]["ret1d"]) - 1e-12


def test_overlap_gate():
    res = {"segments": {"dev": {"neff": 400}, "hold": {"neff": 80}}, "survivorship": {"s_del": 9},
           "rho_mean": {k: 0.1 for k in T.CONTROLS}}
    assert T.gate(res)["verdict"] == "GO_FREEZE_PROTOCOL"
    res["rho_mean"]["rvol"] = 0.5
    assert T.gate(res)["verdict"] == "OVERLAP_NO-GO"
    res["rho_mean"]["rvol"] = None
    assert T.gate(res)["verdict"] == "OVERLAP_NO-GO"


def test_universe_pit_filters_before_ranking_without_future():
    # A: největší objem, perp svíčka D−1 je; archiv končí D−1 (žádná D) ⇒ PIT musí A zařadit
    spot = {f"S{i:02d}USDT": _spot(days=31, qv=1000.0 - i) for i in range(22)}
    spot["AUSDT"] = _spot(days=31, qv=5000.0)
    perp1d = {f"S{i:02d}USDT": {Y: (1.0, 0.5, 1.0), D: (1.0, 0.5, 1.0)} for i in range(22)}
    perp1d["AUSDT"] = {Y: (1.0, 0.5, 1.0)}
    perp_of = {s: (s,) for s in spot}
    u = T.universe_pit(spot, perp1d, perp_of, D)
    assert u[0] == "AUSDT" and len(u) == 20 and "S19USDT" not in u
    # nový perp listovaný až v D (bez svíčky D−1) ⇒ v D ještě není kandidát
    perp1d["AUSDT"] = {D: (1.0, 0.5, 1.0)}
    assert "AUSDT" not in T.universe_pit(spot, perp1d, perp_of, D)
    # budoucí data (den D a později) pořadí nemění
    spot["S05USDT"][D] = (1e12, 0.0, 1.0)
    assert T.universe_pit(spot, perp1d, perp_of, D)[0] == "S00USDT"


def test_turnover_counts_side_flip_twice():
    lo, sh = {"A", "B", "C", "D", "E"}, {"F", "G", "H", "I", "J"}
    assert abs(T.turnover((lo, sh), (lo, sh))) < 1e-12
    assert abs(T.turnover((lo, sh), (sh, lo)) - 2.0) < 1e-12
    lo2 = {"A", "B", "C", "D", "K"}
    assert abs(T.turnover((lo, sh), (lo2, sh)) - 0.2) < 1e-12
