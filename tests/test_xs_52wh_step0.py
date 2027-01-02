"""Syntetické testy kroku 0 XS_52W_HIGH_FRESH_BREAKOUT_3D (bez sítě, bez dat, bez výnosů)."""
import random
from datetime import date, timedelta

from research.xs_52wh_step0 import audit as T

D = date(2022, 6, 1)


def _closes(start, n, f):
    return {start + timedelta(days=i): f(i) for i in range(n)}


def _naive_raw(closes, d):
    lo, hi = d - timedelta(days=366), d - timedelta(days=2)
    if not closes or min(closes) > lo:
        return False
    win = [closes[x] for x in (lo + timedelta(days=i) for i in range((hi - lo).days + 1)) if x in closes]
    last = closes.get(d - timedelta(days=1))
    return len(win) >= 330 and last is not None and last > max(win)


def test_raw_matches_naive_on_random_paths_with_gaps():
    rnd = random.Random(7)
    for _ in range(5):
        start = date(2019, 1, 1)
        c, p = {}, 100.0
        for i in range(1100):
            p *= 1 + rnd.gauss(0.001, 0.04)
            if rnd.random() > 0.03:               # díry v datech
                c[start + timedelta(days=i)] = p
        d_from, d_to = date(2020, 1, 15), date(2021, 12, 31)
        raw = T.raw_series(c, d_from, d_to)
        for k in range((d_to - d_from).days + 1):
            d = d_from + timedelta(days=k)
            assert raw[d] == _naive_raw(c, d), d


def test_raw_requires_history_and_strict_break():
    flat = _closes(D - timedelta(days=400), 399, lambda i: 10.0)        # poslední close D−2
    flat[D - timedelta(days=1)] = 10.0                                 # rovno maximu ⇒ ne průraz
    assert T.raw_series(flat, D, D)[D] is False
    flat[D - timedelta(days=1)] = 10.01
    assert T.raw_series(flat, D, D)[D] is True
    young = _closes(D - timedelta(days=300), 300, lambda i: 1.0 + i)   # historie < 366 dní
    assert T.raw_series(young, D, D)[D] is False
    sparse = {k: v for k, v in flat.items() if (k - D).days % 10 != 0 or k == D - timedelta(days=1)}
    sparse = {k: v for i, (k, v) in enumerate(sorted(sparse.items())) if i % 9 != 0 or k == D - timedelta(days=1)}
    assert T.raw_series(sparse, D, D)[D] is False                      # < 330 přítomných closů


def test_fresh_needs_30_days_without_raw():
    raw = {D - timedelta(days=k): False for k in range(0, 40)}
    raw[D] = True
    assert T.fresh_of(raw, D)
    raw[D - timedelta(days=30)] = True
    assert not T.fresh_of(raw, D)
    raw[D - timedelta(days=30)] = False
    raw[D - timedelta(days=31)] = True
    assert T.fresh_of(raw, D)


def test_blocks_greedy_three_days():
    ds = [D, D + timedelta(days=1), D + timedelta(days=2), D + timedelta(days=3), D + timedelta(days=7)]
    assert T.blocks(ds) == 3
    assert T.blocks([]) == 0


def test_in_top_ties_count_as_top():
    rows = [{"sym": f"S{i}", "k": float(v)} for i, v in enumerate([9, 8, 7, 6, 5, 5, 1])]
    assert T.in_top(rows, "S5", "k") is True        # remíza na 5. místě
    assert T.in_top(rows, "S6", "k") is False
    rows[6]["k"] = None
    assert T.in_top(rows, "S6", "k") is None


def _panel(rnd):
    panel = []
    for i in range(900):
        d = date(2024, 9, 1) + timedelta(days=i)
        n = 20 if rnd.random() > 0.05 else 19
        for rank in range(1, n + 1):
            valid = rnd.random() > 0.08
            fresh = valid and rnd.random() < 0.04
            panel.append({"D": d, "rank": rank, "sym": f"S{rank}", "valid": valid, "raw": fresh, "fresh": fresh,
                          "ret56": rnd.choice([None, rnd.gauss(0, 1), 0.5]) if valid else None,
                          "ret1d": rnd.gauss(0, 1) if valid else None,
                          "av": rnd.choice([rnd.gauss(0, 1), 1.0]) if valid else None})
    return panel


def test_recount_matches_analyze_and_gate_order(tmp_path):
    rnd = random.Random(3)
    panel = _panel(rnd)
    p = tmp_path / "panel.csv.gz"
    T.write_panel(p, panel)
    back = T.read_panel(p)
    surv = {"s_del": 6, "dead": ["S3"], "ever": 20}
    res = T.analyze(back, surv)
    rc = T.recount(back)
    for seg in ("dev", "hold"):
        for k in ("eligible_days", "event_days", "events", "neff"):
            assert res["segments"][seg][k] == rc[seg][k], (seg, k)
    for k in T.CONTROLS:
        assert abs(res["overlap_share"][k] - rc[f"share_{k}"]) <= 1e-12
    assert res["segments"]["hold"]["eligible_days"] > 0 and res["segments"]["dev"]["eligible_days"] > 0
    assert res["gate"]["verdict"] == "POWER_NO-GO"            # syntetické N_eff vývoje < 300
    assert T.gate({**res, "survivorship": {"s_del": 4}})["verdict"] == "BLOCKER_SURVIVORSHIP"
    big = {**res, "segments": {"dev": {"neff": 300}, "hold": {"neff": 75}}}
    v = T.gate({**big, "overlap_share": {"ret56": 0.49, "ret1d": 0.2, "av": 0.1}})["verdict"]
    assert v == "GO_FREEZE_PROTOCOL"
    assert T.gate({**big, "overlap_share": {"ret56": 0.5, "ret1d": 0.2, "av": 0.1}})["verdict"] == "OVERLAP_NO-GO"
    assert T.gate({**big, "overlap_share": {"ret56": None, "ret1d": 0.2, "av": 0.1}})["verdict"] == "OVERLAP_NO-GO"


def test_member_validity_and_no_future_close():
    closes = _closes(D - timedelta(days=500), 499, lambda i: 3.0 - 0.001 * i)   # klesající, poslední close D−2
    closes[D - timedelta(days=1)] = 5.0
    spot = {k: (1e6, 5e5, v) for k, v in closes.items()}
    perp1d = {"XUSDT": {D - timedelta(days=1): (1.0, 0.5, 1.0)}}
    raw = T.raw_series(closes, D - timedelta(days=30), D)
    m = T.build_member(D, 1, "XUSDT", spot, closes, raw, perp1d, ("XUSDT",))
    assert m["valid"] and m["raw"] and m["fresh"] and m["ret56"] > 0
    closes2 = dict(closes)
    closes2[D] = 999.0                                 # close dne D se nesmí projevit
    raw2 = T.raw_series(closes2, D - timedelta(days=30), D)
    m2 = T.build_member(D, 1, "XUSDT", spot, closes2, raw2, perp1d, ("XUSDT",))
    assert m2 == m
    m3 = T.build_member(D, 1, "XUSDT", spot, closes, raw, {}, ("XUSDT",))   # bez perpu D−1 ⇒ neplatný
    assert not m3["valid"] and not m3["fresh"]
