"""Syntetické testy kroku 0 NEW3 C BASKET (bez sítě, bez dat)."""
import math
import random
from datetime import date, timedelta

from research.new3.core import basket
from research.new3_basket_step0 import audit as B


def _mins(xs, o=1.0, c=1.0):
    """60 minut z požadovaného x (q = 100), open první / close poslední minuty."""
    return {m: (o if m == 0 else 1.0, c if m == 59 else 1.0, 100.0, 50.0 * (1 + x)) for m, x in enumerate(xs)}


def test_parse_1d_close_and_header():
    t = "open_time,o,h,l,c,v,ct,qv,n,tbb,tbq,i\n1735689600000,1,1,1,2.5,1,0,200,5,0,120,0\n"
    assert B.parse_1d(t) == {date(2025, 1, 1): (200.0, 120.0, 2.5)}


def test_parse_1m_window_last_hour_only():
    base = 1_735_689_600_000
    lines = [f"{(base + m * 60_000) * 1000},{m},1,1,{m + 0.5},1,0,{100 + m},5,0,{40 + m},0" for m in range(1440)]
    out = B.parse_1m_window("\n".join(lines), {date(2025, 1, 1)})[date(2025, 1, 1)]
    assert len(out) == 60 and min(out) == 0 and max(out) == 59
    assert out[0] == (1380.0, 1380.5, 1480.0, 1420.0)
    assert B.parse_1m_window("\n".join(lines), {date(2025, 1, 2)}) == {}


def test_window_invalid_cases():
    xs = [0.1] * 60
    assert B.window(_mins(xs)) is not None
    m = _mins(xs)
    del m[30]
    assert B.window(m) is None
    m = _mins(xs)
    m[5] = (1.0, 1.0, 0.0, 0.0)
    assert B.window(m) is None
    m = _mins(xs)
    m[5] = (1.0, 1.0, 100.0, 101.0)
    assert B.window(m) is None
    m = _mins(xs)
    m[59] = (1.0, 0.0, 100.0, 50.0)
    assert B.window(m) is None
    w = B.window(_mins(xs, o=2.0, c=3.0))
    assert abs(sum(w[0]) - 6.0) < 1e-12 and w[3] == 2.0 and w[4] == 3.0


def test_flow_parts_pure_beta_and_pure_idio():
    random.seed(3)
    others = [[random.uniform(-1, 1) for _ in range(60)] for _ in range(19)]
    for t in range(0, 60, 3):
        for y in others[:16]:
            y[t] = -abs(y[t]) - 0.1
    m = [sum(y[t] for y in others) / 19 for t in range(60)]
    xi = [0.02 + 1.5 * v for v in m]                       # čistě beta ⇒ reziduál 0
    bflow, bres, ns = B.flow_parts(xi, others)
    bk = basket(xi, others)
    assert ns >= 20 and abs(bres) < 1e-12
    sell = [t for t in range(60) if sum(y[t] < 0 for y in others) >= 15]
    assert abs(bk - (bflow - 0.02)) < 1e-12 and abs(bflow + 1.5 * sum(m[t] for t in sell) / len(sell)) < 1e-12
    assert B.flow_parts([0.0] * 60, [[1.0] * 60] * 19) == (None, None, 0)


def test_price_beta_identity_and_missing():
    d = date(2025, 3, 1)
    syms = [f"S{i}" for i in range(20)]
    random.seed(5)
    mk = [random.gauss(0, 0.03) for _ in range(31)]
    spot = {}
    for i, s in enumerate(syms):
        lvl, px = 0.0, {}
        for k in range(31, 0, -1):
            lvl += mk[31 - k] * (2.0 if s == "S0" else 1.0)
            px[d - timedelta(days=k)] = (1.0, 0.5, math.exp(lvl))
        spot[s] = px
    be = B.price_beta(spot, syms, d)
    assert abs(be["S0"] - 2.0) < 1e-9
    del spot["S7"][d - timedelta(days=31)]
    assert B.price_beta(spot, syms, d) == {}


def _day(d, xs_list, spot1d=None):
    syms = [f"S{i:02d}" for i in range(20)]
    windows = {(s, d - timedelta(days=1)): _mins(xs) for s, xs in zip(syms, xs_list)}
    return B.day_rows(d, syms, spot1d or {}, windows)


def test_day_rows_matches_core_and_status():
    random.seed(7)
    d = date(2024, 5, 5)
    xs_list = [[random.uniform(-0.9, 0.9) for _ in range(60)] for _ in range(20)]
    for t in range(10):
        for xs in xs_list:
            xs[t] = -abs(xs[t]) - 0.01                    # 20/20 prodává ⇒ každý člen má epizodu
    rows = _day(d, xs_list)
    xw = [B.window(_mins(xs))[0] for xs in xs_list]       # x po průchodu (q, tb) — stejná cesta jako běh
    for i, r in enumerate(rows):
        others = [xw[j] for j in range(20) if j != i]
        assert r["basket"] == basket(xw[i], others) and r["nsell"] >= 10
        assert r["bflow"] is not None and r["bresid"] is not None
    assert B.day_status(rows) == "valid"
    rows2 = _day(d, [[0.1] * 60] * 20)
    assert B.day_status(rows2) == "no_episode"


def test_partial_day_when_exactly_15_of_20_sell():
    d = date(2024, 5, 5)
    xs_list = [[0.1] * 60 for _ in range(20)]
    for j in range(15):
        xs_list[j][7] = -0.5                               # v minutě 7 prodává právě 15/20
    rows = _day(d, xs_list)
    assert [r["basket"] is None for r in rows] == [True] * 15 + [False] * 5
    assert B.day_status(rows) == "partial"


def test_incomplete_day_no_basket():
    d = date(2024, 5, 5)
    syms = [f"S{i:02d}" for i in range(20)]
    windows = {(s, d - timedelta(days=1)): _mins([-0.2] * 60) for s in syms[:19]}
    rows = B.day_rows(d, syms, {}, windows)
    assert B.day_status(rows) == "incomplete" and all(r["basket"] is None for r in rows)


def test_analyze_and_recount_match_synthetic():
    random.seed(11)
    panel = []
    syms = [f"S{i:02d}" for i in range(20)]
    d = B.D0
    while d <= B.D1:
        if d.toordinal() % 3 == 0:
            for rank, s in enumerate(syms, 1):
                panel.append({"D": d, "rank": rank, "sym": s, "valid": True, "nsell": 5,
                              **{k: random.gauss(0, 1) for k in ("basket", "sumx", "nf", "tf5", "beta_p", "bflow",
                                                                 "bresid", "ret1h", "ret1d")}})
        d += timedelta(days=1)
    res = B.analyze(panel)
    rc = B.recount(panel)
    for seg in ("dev", "hold"):
        assert res["segments"][seg]["valid"] == rc[seg]["valid"]
        assert abs(res["segments"][seg]["neff"] - rc[seg]["neff"]) < 1e-9
    for k in B.RHO_KEYS:
        assert abs(res["rho_mean"][k] - rc[f"rho_{k}"]) < 1e-9
    assert res["gate"]["verdict"] == "GO_FREEZE_PROTOCOL"


def test_gate_fails_on_beta_overlap():
    random.seed(13)
    panel = []
    syms = [f"S{i:02d}" for i in range(20)]
    d = B.D0
    while d <= B.D1:
        for rank, s in enumerate(syms, 1):
            b = random.gauss(0, 1)
            panel.append({"D": d, "rank": rank, "sym": s, "valid": True, "nsell": 5, "basket": b, "bflow": b + 0.1 * random.gauss(0, 1),
                          **{k: random.gauss(0, 1) for k in ("sumx", "nf", "tf5", "beta_p", "bresid", "ret1h", "ret1d")}})
        d += timedelta(days=1)
    g = B.analyze(panel)["gate"]
    assert g["verdict"] == "NO-GO" and not g["checks"]["|rho_bflow|<0.5"]
