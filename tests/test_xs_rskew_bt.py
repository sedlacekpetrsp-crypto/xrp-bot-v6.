"""Offline testy XS_REALIZED_SKEW_1D backtestu (bez sítě, bez cen)."""
import math
import random
from datetime import date, timedelta

from research.xs_rskew_bt import bt


def _row(sym, rsk, ret1d, ret=0.0, fund=0.0):
    return {"sym": sym, "rsk": rsk, "ret1d": ret1d, "entry": 1.0, "exit": 1 + ret, "ret": ret, "fund": fund,
            "perp": sym, "exit_flag": "ok"}


def test_ranks_ties():
    assert bt._ranks([3.0, 1.0, 3.0, 2.0]) == [3.5, 1.0, 3.5, 2.0]


def test_resid_orthogonal_to_ret1d_rank():
    rnd = random.Random(1)
    rows = [_row(f"S{i}", rnd.gauss(0, 1), rnd.gauss(0, 1)) for i in range(20)]
    e = bt.resid_scores(rows)
    b = bt._ranks([r["ret1d"] for r in rows])
    b = [v - 10.5 for v in b]
    assert abs(sum(x * y for x, y in zip(e, b))) < 1e-9
    assert abs(sum(e)) < 1e-9


def test_resid_identical_ranks_zero():
    rows = [_row(f"S{i}", float(i), float(i)) for i in range(12)]
    assert all(abs(v) < 1e-12 for v in bt.resid_scores(rows))


def test_select_short_high_long_low_and_tie():
    rows = [_row(f"S{i:02d}", float(i), 0.0) for i in range(20)]
    lo, sh, why = bt.select(rows, "rsk")
    assert why is None
    assert {r["sym"] for r in sh} == {f"S{i:02d}" for i in range(15, 20)}
    assert {r["sym"] for r in lo} == {f"S{i:02d}" for i in range(5)}
    rows[14]["rsk"] = 15.0
    assert bt.select(rows, "rsk")[2] == "tie"
    assert bt.select(rows[:9], "rsk")[2] == "few"


def test_netting_same_legs_only_drift_cost():
    d0 = date(2021, 3, 1)
    rows = [_row(f"S{i:02d}", float(i), 0.0, ret=0.0) for i in range(20)]
    lo, sh, _ = bt.select(rows, "rsk")
    days = {d0 + timedelta(days=k): (lo, sh) for k in range(3)}
    out = bt.simulate_variant(days)
    assert abs(out[d0]["turn"] - 1.0) < 1e-12                       # plné otevření
    assert abs(out[d0 + timedelta(days=1)]["turn"]) < 1e-12        # stejné nohy, nulový drift
    assert abs(out[d0 + timedelta(days=2)]["turn"] - 1.0) < 1e-12  # poslední den: uzavření
    assert abs(out[d0]["net1"] - (-bt.SIDE_COST)) < 1e-12


def test_gap_day_counts_close_and_reopen():
    d0 = date(2021, 3, 1)
    rows = [_row(f"S{i:02d}", float(i), 0.0) for i in range(20)]
    lo, sh, _ = bt.select(rows, "rsk")
    out = bt.simulate_variant({d0: (lo, sh), d0 + timedelta(days=2): (lo, sh)})
    assert abs(out[d0]["turn"] - 2.0) < 1e-12
    assert abs(out[d0 + timedelta(days=2)]["turn"] - 2.0) < 1e-12


def test_side_flip_counts_twice():
    d0 = date(2021, 3, 1)
    a = [_row(f"S{i:02d}", float(i), 0.0) for i in range(20)]
    b = [_row(f"S{i:02d}", float(19 - i), 0.0) for i in range(20)]
    l1, s1, _ = bt.select(a, "rsk")
    l2, s2, _ = bt.select(b, "rsk")
    out = bt.simulate_variant({d0: (l1, s1), d0 + timedelta(days=1): (l2, s2)})
    assert abs(out[d0 + timedelta(days=1)]["t_open"] - 2.0) < 1e-12


def test_recount_matches_simulate_random():
    rnd = random.Random(7)
    univ = {}
    d = date(2020, 1, 1)
    for k in range(400):
        if rnd.random() < 0.9:
            univ[d] = [_row(f"S{i:02d}", rnd.gauss(0, 1), rnd.gauss(0, 0.03), ret=rnd.gauss(0, 0.04),
                            fund=None if rnd.random() < 0.02 else rnd.gauss(0, 0.0003)) for i in range(18)]
        d += timedelta(days=1)
    daily, trades, bench, _ = bt.simulate(univ, ("lad",))
    rows = [{k: ("" if v is None else str(v) if not isinstance(v, float) else repr(v)) for k, v in t.items()} for t in trades]
    rc = bt.recount_daily(rows)
    for v in daily:
        for dd, x in daily[v].items():
            y = rc[(v, dd.isoformat())]
            assert abs(y["net2"] - x["net2"]) < 1e-12 and abs(y["turn"] - x["turn"]) < 1e-12
    res = bt.evaluate(daily, bench, {"ok": True})
    assert res["opened"] == ["lad"] and res["verdict"] in ("NO-GO", "INCONCLUSIVE")
    assert "G0R" in res["gates"]


def test_parse_5m_and_exit():
    t = int((date(2021, 1, 2) - date(1970, 1, 1)).days * bt.DAY_MS)
    text = "\n".join([f"{t + 5 * 60000},10,11,9,10.5,0", f"{t + 10 * 60000},10.5,11,9,10.2,0"])
    px = bt.parse_5m(text)
    assert px[date(2021, 1, 2)]["x"] == 10.0
    assert bt.resolve_exit(px, date(2021, 1, 2)) == (10.0, "ok")
    assert bt.resolve_exit(px, date(2021, 1, 1))[1] == "forced"
    assert bt.resolve_exit(px, date(2021, 1, 3))[1] == "unresolved"


def test_funding_sum_window_and_fallback():
    t = (date(2021, 1, 2) - date(1970, 1, 1)).days * bt.DAY_MS + bt.ENTRY_MS
    ev = [(t, 0.1), (t + 8 * 3600_000, 0.0001), (t + bt.DAY_MS, 0.0002)]
    assert abs(bt.funding_sum(ev, {"2021-01"}, t, t + bt.DAY_MS) - 0.0003) < 1e-15
    assert bt.funding_sum(ev, set(), t, t + bt.DAY_MS) is None


def test_constants_frozen():
    assert bt.N_TRIALS == 493 and bt.SIDE_COST == 0.00115 and bt.G0R_MIN_INC == 0.0005
    assert bt.SEGS[2][1] == date(2025, 7, 14) and bt.D1 == date(2026, 11, 29)
    assert math.isclose(bt.W, 0.1)
