"""Syntetické testy kroku 0 XS_TRADE_SIZE_1D (bez sítě, bez dat, bez výnosů)."""
import math
import random
from datetime import date, timedelta

from research.xs_trade_size_step0 import audit as T

D = date(2024, 3, 1)


def _daily(qv=1000.0, n=100.0, close=1.0, tb=500.0, days=40, last=None):
    out = {D - timedelta(days=k): (qv, tb, n, close) for k in range(1, days + 1)}
    if last:
        out[D - timedelta(days=1)] = last
    return out


def test_parse_1d_columns_and_header():
    t = "open_time,o,h,l,c,v,ct,qv,n,tbb,tbq,i\n1735689600000,1,1,1,2.5,1,0,200,7,0,120,0\n"
    assert T.parse_1d(t) == {date(2025, 1, 1): (200.0, 120.0, 7.0, 2.5)}
    t2 = "1735689600000000,1,1,1,3,1,0,10,2,0,4,0\n"                       # µs timestamp (Vision od 2025)
    assert T.parse_1d(t2) == {date(2025, 1, 1): (10.0, 4.0, 2.0, 3.0)}


def test_features_flat_history_zero():
    f = T.member_features(_daily(), D)
    assert abs(f["ats"]) < 1e-12 and abs(f["av"]) < 1e-12 and abs(f["an"]) < 1e-12
    assert abs(f["size"] - math.log(30_000.0)) < 1e-9 and abs(f["lvl"] - math.log(10.0)) < 1e-12


def test_retail_swarm_negative_ats():
    # stejný objem, 4× víc obchodů v D−1 ⇒ průměrná velikost ÷4 ⇒ ats = −ln 4, av = 0, an = ln 4
    f = T.member_features(_daily(last=(1000.0, 500.0, 400.0, 1.0)), D)
    assert abs(f["ats"] + math.log(4)) < 1e-12 and abs(f["av"]) < 1e-12 and abs(f["an"] - math.log(4)) < 1e-12


def test_identity_ats_equals_av_minus_an():
    rnd = random.Random(7)
    daily = {D - timedelta(days=k): (rnd.uniform(1e3, 1e6), 1.0, rnd.uniform(10, 1e4), rnd.uniform(0.5, 2))
             for k in range(1, 32)}
    f = T.member_features(daily, D)
    assert abs(f["ats"] - (f["av"] - f["an"])) < 1e-9


def test_invalid_missing_day_zero_trades_and_no_lookahead():
    d = _daily()
    del d[D - timedelta(days=31)]
    assert T.member_features(d, D) is None
    assert T.member_features(_daily(last=(1000.0, 500.0, 0.0, 1.0)), D) is None
    d = _daily(days=31)
    d[D] = (1.0, 1.0, 1e9, 99.0)                                            # den D sám se nesmí použít
    assert T.member_features(d, D) == T.member_features(_daily(days=31), D)


def test_ret1d_uses_d1_d2_close():
    d = _daily()
    d[D - timedelta(days=1)] = (1000.0, 500.0, 100.0, 1.1)
    assert abs(T.member_features(d, D)["ret1d"] - math.log(1.1)) < 1e-12


def test_day_status_order():
    vals = [float(i) for i in range(20)]
    assert T.day_status(19, vals) == "univ_lt20"
    assert T.day_status(20, vals[:15]) == "incomplete"
    assert T.day_status(20, vals[:16]) == "valid"
    v = vals[:]
    v[14] = v[15]                                                            # remíza na 5./6. shora
    assert T.day_status(20, v) == "tie"
    v = vals[:]
    v[4] = v[5]                                                              # remíza na 5./6. zdola
    assert T.day_status(20, v) == "tie"


def _panel(days, rnd, valid_n=20, corr=None):
    panel = []
    for i in range(days):
        d = date(2020, 1, 1) + timedelta(days=i)
        for r in range(20):
            a = rnd.gauss(0, 1)
            row = {"D": d, "rank": r + 1, "sym": f"S{r:02d}USDT", "valid": r < valid_n, "ats": a,
                   "av": (a if corr == "av" else rnd.gauss(0, 1)), "an": rnd.gauss(0, 1), "size": rnd.gauss(0, 1),
                   "ret1d": rnd.gauss(0, 1), "tf5": rnd.gauss(0, 1), "lvl": rnd.gauss(0, 1)}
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
    back = T.read_panel(p)
    assert T.recount(back) == rc


def test_overlap_with_av_fails_gate():
    rnd = random.Random(2)
    res = T.analyze(_panel(60, rnd, corr="av"))
    assert abs(res["rho_mean"]["av"] - 1.0) < 1e-9
    assert res["gate"]["checks"]["|rho_av|<0.5"] is False


def test_incomplete_days_excluded():
    rnd = random.Random(3)
    res = T.analyze(_panel(30, rnd, valid_n=15))
    assert res["segments"]["dev"]["valid"] == 0 and res["segments"]["hold"]["valid"] == 0
