"""Syntetické testy kroku 0 XS_CLOSE_LOCATION_1D (bez sítě, bez dat, bez výnosů)."""
import math
import random
from datetime import date, timedelta

from research.xs_close_location_step0 import audit as T

D = date(2024, 3, 1)


def _daily(qv=1000.0, tb=500.0, n=100.0, close=1.0, high=1.1, low=0.9, days=40, last=None):
    out = {D - timedelta(days=k): (qv, tb, n, close, high, low) for k in range(1, days + 1)}
    if last:
        out[D - timedelta(days=1)] = last
    return out


def test_parse_1d_columns_and_header():
    t = "open_time,o,h,l,c,v,ct,qv,n,tbb,tbq,i\n1735689600000,1,3,0.5,2.5,1,0,200,7,0,120,0\n"
    assert T.parse_1d(t) == {date(2025, 1, 1): (200.0, 120.0, 7.0, 2.5, 3.0, 0.5)}
    t2 = "1735689600000000,1,4,2,3,1,0,10,2,0,4,0\n"                       # µs timestamp (Vision od 2025)
    assert T.parse_1d(t2) == {date(2025, 1, 1): (10.0, 4.0, 2.0, 3.0, 4.0, 2.0)}


def test_clv_extremes_and_mid():
    assert abs(T.member_features(_daily(last=(1000.0, 500.0, 100.0, 1.1, 1.1, 0.9)), D)["clv"] - 1.0) < 1e-12
    assert abs(T.member_features(_daily(last=(1000.0, 500.0, 100.0, 0.9, 1.1, 0.9)), D)["clv"] + 1.0) < 1e-12
    assert abs(T.member_features(_daily(), D)["clv"]) < 1e-12


def test_flat_controls():
    f = T.member_features(_daily(), D)
    assert abs(f["ret1d"]) < 1e-12 and abs(f["tf1"]) < 1e-12 and abs(f["av"]) < 1e-12
    assert abs(f["size"] - math.log(30_000.0)) < 1e-9 and abs(f["rng"] - math.log(1.1 / 0.9)) < 1e-12


def test_ret1d_tf1_use_d1():
    d = _daily()
    d[D - timedelta(days=1)] = (2000.0, 1500.0, 100.0, 1.05, 1.1, 0.9)
    f = T.member_features(d, D)
    assert abs(f["ret1d"] - math.log(1.05)) < 1e-12 and abs(f["tf1"] - 0.25) < 1e-12
    assert abs(f["av"] - math.log(2.0)) < 1e-12


def test_invalid_cases_and_no_lookahead():
    d = _daily()
    del d[D - timedelta(days=31)]
    assert T.member_features(d, D) is None                                  # chybí den v okně
    assert T.member_features(_daily(last=(1000.0, 500.0, 100.0, 1.0, 1.0, 1.0)), D) is None   # H = L
    assert T.member_features(_daily(last=(1000.0, 500.0, 100.0, 1.2, 1.1, 0.9)), D) is None   # C mimo [L, H]
    assert T.member_features(_daily(last=(0.0, 0.0, 100.0, 1.0, 1.1, 0.9)), D) is None       # qv = 0
    d = _daily(days=31)
    d[D] = (1.0, 1.0, 1e9, 99.0, 100.0, 98.0)                              # den D sám se nesmí použít
    assert T.member_features(d, D) == T.member_features(_daily(days=31), D)


def test_day_status_order():
    vals = [float(i) for i in range(20)]
    assert T.day_status(19, vals) == "univ_lt20"
    assert T.day_status(20, vals[:15]) == "incomplete"
    assert T.day_status(20, vals[:16]) == "valid"
    v = vals[:]
    v[14] = v[15]
    assert T.day_status(20, v) == "tie"
    v = vals[:]
    v[4] = v[5]
    assert T.day_status(20, v) == "tie"


def _panel(days, rnd, valid_n=20, corr=None, start=date(2020, 1, 1)):
    panel = []
    for i in range(days):
        d = start + timedelta(days=i)
        for r in range(20):
            a = rnd.gauss(0, 1)
            row = {"D": d, "rank": r + 1, "sym": f"S{r:02d}USDT", "valid": r < valid_n, "clv": a}
            for k in T.CONTROLS:
                row[k] = a if corr == k else rnd.gauss(0, 1)
            if not row["valid"]:
                row.update({k: None for k in T.COLS[5:]})
            panel.append(row)
    return panel


def test_analyze_matches_recount_and_gate(tmp_path):
    rnd = random.Random(1)
    panel = _panel(120, rnd, valid_n=18)
    res = T.analyze(panel)
    rc = T.recount(panel)
    for seg in ("dev", "hold"):
        assert res["segments"][seg]["valid"] == rc[seg]["valid"]
        assert abs(res["segments"][seg]["neff"] - rc[seg]["neff"]) < 1e-9
    for k in T.CONTROLS:
        assert abs(res["rho_mean"][k] - rc[f"rho_{k}"]) < 1e-9
    assert res["gate"]["verdict"] == "NO-GO"                                 # 120 dní < 300
    p = tmp_path / "panel.csv.gz"
    T.write_panel(p, panel)
    assert T.recount(T.read_panel(p)) == rc


def test_overlap_with_ret1d_fails_gate():
    res = T.analyze(_panel(60, random.Random(2), corr="ret1d"))
    assert abs(res["rho_mean"]["ret1d"] - 1.0) < 1e-9
    assert res["gate"]["checks"]["|rho_ret1d|<0.5"] is False


def test_neff_iid_close_to_n_and_gate_go():
    res = T.analyze(_panel(1000, random.Random(4), start=T.D1 - timedelta(days=999)))     # dev 495 + hold 505
    dev, hold = res["segments"]["dev"], res["segments"]["hold"]
    assert dev["neff"] >= 300 and hold["neff"] >= 75
    assert res["gate"]["verdict"] == "GO_FREEZE_PROTOCOL"


def test_incomplete_days_excluded():
    res = T.analyze(_panel(30, random.Random(3), valid_n=15))
    assert res["segments"]["dev"]["valid"] == 0 and res["segments"]["hold"]["valid"] == 0
