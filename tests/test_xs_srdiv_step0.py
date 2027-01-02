"""Syntetické testy kroku 0 XS_SMART_RETAIL_DIVERGENCE_1D (bez sítě, bez dat, bez výnosů)."""
import math
import random
from datetime import date, timedelta

from research.xs_srdiv_step0 import audit as T

D = date(2024, 3, 1)
HDR = ("create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,"
       "sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio")


def _csv(day, n=288, top=2.0, glob=1.0, oi=100.0, extra=""):
    rows = [HDR]
    for k in range(n):
        t = f"{day.isoformat()} {k * 5 // 60:02d}:{k * 5 % 60:02d}:00"
        rows.append(f"{t},XUSDT,{oi + k},{(oi + k) * 2},1.1,{top},{glob},0.9")
    return "\n".join(rows) + extra


def test_parse_metrics_by_header_and_filters():
    txt = _csv(D, n=3) + "\n2024-03-01 00:17:00,XUSDT,5,5,1,1,1,1\n2024-03-01 00:20:00,XUSDT,0,5,1,1,1,1\n" \
                         "2024-03-01 00:25:00,XUSDT,5,5,1,nan,1,1\n2024-03-01 00:30:00,XUSDT,5,5,1,1,,1\n"
    out = T.parse_metrics(txt)
    assert list(out) == [D] and sorted(out[D]) == [0, 1, 2]
    assert out[D][2] == (102.0, 2.0, 1.0)
    # permutované sloupce: rozhoduje hlavička, ne pozice
    perm = "symbol,create_time,count_long_short_ratio,sum_toptrader_long_short_ratio,sum_open_interest\n" \
           "XUSDT,2024-03-01 00:05:00,4,8,50\n"
    assert T.parse_metrics(perm) == {D: {1: (50.0, 8.0, 4.0)}}


def test_day_value_min_slots_and_log_difference():
    slots = T.parse_metrics(_csv(D, top=2.0, glob=1.0))[D]
    v, oi_end, n = T.day_value(slots)
    assert abs(v - math.log(2.0)) < 1e-12 and oi_end == 100.0 + 287 and n == 288
    short = {k: slots[k] for k in range(T.MIN_SLOTS - 1)}
    assert T.day_value(short) is None
    assert T.day_value({k: slots[k] for k in range(T.MIN_SLOTS)}) is not None


def test_signal_uses_only_d_minus_1_to_d_minus_8():
    days = {D - timedelta(days=k): (0.1 * k, 100.0 * k, 288) for k in range(1, 9)}
    s = T.signal(days, D)
    base = sum(0.1 * k for k in range(2, 9)) / 7
    assert abs(s["sig"] - (0.1 - base)) < 1e-12 and abs(s["lvl"] - 0.1) < 1e-12
    assert abs(s["doi"] - math.log(100.0 / 800.0)) < 1e-12
    # den D (budoucnost) ani D−9 nemají vliv
    days2 = dict(days)
    days2[D] = (99.0, 1.0, 288)
    days2[D - timedelta(days=9)] = (-99.0, 1.0, 288)
    assert T.signal(days2, D) == s
    days.pop(D - timedelta(days=8))
    assert T.signal(days, D) is None
    days[D - timedelta(days=8)] = None
    assert T.signal(days, D) is None


def test_pick_perp_order_and_d_minus_1():
    y = D - timedelta(days=1)
    perp1d = {"XUSDT": {y: (0.0, 0, 1)}, "1000XUSDT": {y: (5.0, 1, 1)}}
    assert T.pick_perp(perp1d, ("XUSDT", "1000XUSDT"), D) == "1000XUSDT"
    perp1d["XUSDT"][y] = (1.0, 0, 1)
    assert T.pick_perp(perp1d, ("XUSDT", "1000XUSDT"), D) == "XUSDT"
    assert T.pick_perp({"XUSDT": {D: (9.0, 0, 1)}}, ("XUSDT",), D) is None      # svíčka D nestačí


def _spot(days=40, qv=1000.0, close=1.0):
    return {D - timedelta(days=k): (qv, qv / 2, close) for k in range(1, days + 1)}


def test_build_member_validity():
    y = D - timedelta(days=1)
    perp1d = {"XUSDT": {y: (5.0, 1, 1)}}
    md = {"XUSDT": {D - timedelta(days=k): (0.0, 1.0, 288) for k in range(1, 9)}}
    r = T.build_member(D, 1, "XUSDT", _spot(), perp1d, ("XUSDT",), md)
    assert r["valid"] and r["perp"] == "XUSDT" and r["sig"] == 0.0 and r["ret7d"] == 0.0 and r["tf5"] == 0.0
    md["XUSDT"].pop(D - timedelta(days=3))
    assert not T.build_member(D, 1, "XUSDT", _spot(), perp1d, ("XUSDT",), md)["valid"]
    assert not T.build_member(D, 1, "XUSDT", _spot(), {}, ("XUSDT",), md)["valid"]


def test_legs_direction_long_high_sig():
    rows = [{"sym": f"S{i:02d}", "sig": float(i)} for i in range(20)]
    lo, sh = T.legs(rows)
    assert lo == {f"S{i:02d}" for i in range(15, 20)} and sh == {f"S{i:02d}" for i in range(5)}


def _panel(days, rnd, persist=0.0):
    panel, prev = [], {}
    for j in range(days):
        d = date(2022, 1, 1) + timedelta(days=j)
        for i in range(20):
            s = f"S{i:02d}"
            x = persist * prev.get(s, 0.0) + rnd.gauss(0, 1)
            prev[s] = x
            panel.append({"D": d, "rank": i + 1, "sym": s, "perp": s, "valid": True, "sig": x, "lvl": x,
                          "ret1d": rnd.gauss(0, 1), "ret7d": rnd.gauss(0, 1), "av": rnd.gauss(0, 1),
                          "size": rnd.gauss(0, 1), "tf5": rnd.gauss(0, 1), "doi": x + rnd.gauss(0, 0.01),
                          "n_slots": 288.0})
    return panel


def test_analyze_and_recount_agree_and_overlap_gate(tmp_path):
    rnd = random.Random(7)
    panel = _panel(120, rnd, persist=0.6)
    p = tmp_path / "panel.csv.gz"
    T.write_panel(p, panel)
    back = T.read_panel(p)
    surv = {"s_del": 6, "dead": [], "ever": 20}
    res = T.analyze(back, surv)
    rc = T.recount(back)
    for seg in ("dev", "hold"):
        assert res["segments"][seg]["eligible_days"] == rc[seg]["eligible_days"]
        assert abs(res["segments"][seg]["neff"] - rc[seg]["neff"]) < 1e-9
    for k in T.CONTROLS:
        assert abs(res["rho_mean"][k] - rc[f"rho_{k}"]) < 1e-9
    assert res["segments"]["dev"]["rho_lags"][0] > 0.3                 # persistence se projeví
    assert res["gate"]["verdict"] == "POWER_NO-GO"                    # 120 dní < 300
    assert res["rho_mean"]["doi"] > 0.9


def test_gate_order():
    seg = {"dev": {"neff": 400}, "hold": {"neff": 80}}
    rm = {k: 0.1 for k in T.CONTROLS}
    base = {"segments": seg, "rho_mean": rm, "survivorship": {"s_del": 5}}
    assert T.gate(base)["verdict"] == "GO_FREEZE_PROTOCOL"
    assert T.gate({**base, "survivorship": {"s_del": 4}})["verdict"] == "BLOCKER_SURVIVORSHIP"
    assert T.gate({**base, "segments": {"dev": {"neff": 400}, "hold": {"neff": 74}}})["verdict"] == "POWER_NO-GO"
    assert T.gate({**base, "rho_mean": {**rm, "doi": -0.5}})["verdict"] == "OVERLAP_NO-GO"
    assert T.gate({**base, "rho_mean": {**rm, "tf5": None}})["verdict"] == "OVERLAP_NO-GO"
