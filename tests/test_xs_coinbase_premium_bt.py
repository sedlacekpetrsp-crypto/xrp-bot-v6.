"""Offline testy kroku 1 XS_COINBASE_PREMIUM_1D (bez sítě, syntetická data)."""
import math
import random
from datetime import date, timedelta

from research.xs_coinbase_premium_bt import bt as B

T0 = 1704067200  # 2024-01-01 00:00 UTC


def test_parse_cb6h_freshness_and_volume():
    c = [[T0 + 0 * 21600, 1, 2, 1, 10.0, 2.0], [T0 + 3 * 21600, 1, 2, 1, 11.0, 1.0],
         [T0 + 86400 + 1 * 21600, 1, 2, 1, 12.0, 1.0]]  # D2 bez 18:00 svíčky ⇒ stale
    h = B.parse_cb6h(c)
    d1, d2 = date(2024, 1, 1), date(2024, 1, 2)
    assert h[d1]["close18"] == 11.0 and math.isclose(h[d1]["qv"], 31.0) and h[d1]["n"] == 2
    assert h[d2]["close18"] is None and h[d2]["n"] == 1
    assert B.cb_schema_ok([[1, 2, 3, 4, 5, 6]]) and not B.cb_schema_ok({"message": "x"}) and not B.cb_schema_ok([[1, 2]])


def test_parse_1d_and_1m_entry_exact_0005():
    ms = T0 * 1000
    d1 = B.parse_1d(f"open_time,o,h,l,c,v,ct,qv\n{ms},1,2,0.5,1.5,100,0,150\n{(ms + 86400000) * 1000},2,2,2,3,1,0,7")
    assert d1[date(2024, 1, 1)] == (1.0, 1.5, 150.0) and d1[date(2024, 1, 2)] == (2.0, 3.0, 7.0)
    lines = [f"{ms + m * 60000},{100 + m},1,1,{100.5 + m}" for m in (0, 4, 6, 9)]  # 00:05 chybí
    px = B.parse_1m("\n".join(lines))
    e = px[date(2024, 1, 1)]
    assert e["x"] is None and e["fa"] == (6 * 60000, 106.0) and e["f0"] == (0, 100.0) and e["lc"][1] == 109.5
    px2 = B.parse_1m(f"{ms + 5 * 60000},50,1,1,51")
    assert px2[date(2024, 1, 1)]["x"] == 50.0


def test_resolve_exit_flags():
    d = date(2024, 1, 2)
    assert B.resolve_exit({d: {"x": 5.0, "fa": None, "f0": None, "lc": None}}, d) == (5.0, "ok")
    assert B.resolve_exit({d: {"x": None, "fa": (1, 6.0), "f0": None, "lc": None}}, d) == (6.0, "forced")
    assert B.resolve_exit({d - timedelta(days=1): {"x": None, "fa": None, "f0": None, "lc": (9, 7.0)}}, d) == (7.0, "unresolved")
    assert B.resolve_exit({}, d) == (None, "unresolved")


def test_funding_window_and_fail_closed():
    t_in = T0 * 1000 + B.ENTRY_MS
    ev = [(T0 * 1000, 0.5), (T0 * 1000 + 8 * 3600000, 0.001), (T0 * 1000 + 86400000, 0.002), (T0 * 1000 + 86400000 + 8 * 3600000, 9.0)]
    assert math.isclose(B.funding_sum(ev, {"2024-01"}, t_in, t_in + B.DAY_MS), 0.003)
    assert B.funding_sum(ev, set(), t_in, t_in + B.DAY_MS) is None


def _world(n=20, d=date(2024, 3, 10)):
    cb, bn, perp1d, perps = {}, {}, {}, {}
    for i in range(n):
        b = f"C{i:02d}"
        cb[b] = {d: {"close18": 100.0 * math.exp(0.001 * i), "qv": 1e6, "n": 4}}
        bn[b] = {d: (1, 100.0, 1e6), d - timedelta(days=1): (1, 100.0 * (1 + 0.01 * (i % 7)), 1e6)}
        perps[b] = [f"1000{b}USDT", f"{b}USDT"]
        perp1d[f"{b}USDT"] = {d: (1, 1, 5.0)}
    return d, cb, bn, perp1d, perps


def test_day_signal_filters_stale_mismatch_and_daily_perp():
    d, cb, bn, perp1d, perps = _world()
    cb["C00"][d]["close18"] = None              # stale
    cb["C01"][d]["close18"] = 200.0             # mismatch (|x| > 0,25)
    del perp1d["C02USDT"]                       # bez denní perp svíčky
    perp1d["1000C03USDT"] = {d: (1, 1, 9.0)}    # první perp v pořadí s denní svíčkou
    perp1d["C04USDT"][d] = (1, 1, 0.0)          # nulový objem ⇒ neexistuje
    rows, st = B.day_signal(d, cb, bn, perp1d, perps)
    syms = {r["sym"] for r in rows}
    assert st["stale"] == 1 and st["mismatch"] == 1 and st["no_perp"] == 2 and st["valid"] == 19
    assert "C00" not in syms and "C01" not in syms and "C02" not in syms and "C04" not in syms and len(rows) == 16
    assert next(r for r in rows if r["sym"] == "C03")["perp"] == "1000C03USDT"
    assert abs(sum(r["x"] for r in rows)) < 0.05
    r5 = next(r for r in rows if r["sym"] == "C05")
    assert math.isclose(r5["r1"], math.log(100.0 / 105.0))


def test_select_direction_and_tie():
    rows = [{"sym": f"S{i}", "x": float(i)} for i in range(12)]
    lo, sh, why = B.select(rows, "x", True)
    assert why is None and {r["sym"] for r in lo} == {"S11", "S10", "S9", "S8", "S7"}
    assert {r["sym"] for r in sh} == {"S0", "S1", "S2", "S3", "S4"}
    lo2, sh2, _ = B.select(rows, "x", False)
    assert {r["sym"] for r in lo2} == {r["sym"] for r in sh}
    rows[6]["x"] = rows[7]["x"]
    assert B.select(rows, "x", True)[2] == "tie"
    assert B.select(rows[:9], "x", True)[2] == "few"


def test_build_picks_beta_uses_only_previous_days():
    rnd = random.Random(1)
    sig = {}
    d0 = date(2020, 6, 1)
    for k in range(30):
        sig[d0 + timedelta(days=k)] = [{"sym": f"S{i}", "x": rnd.random(), "r1": rnd.random(), "perp": f"S{i}USDT"}
                                       for i in range(16)]
    picks, reasons, betas = B.build_picks(sig)
    assert reasons["resid"]["warmup"] == B.BETA_MIN and len(picks["primary"]) == 30
    d = d0 + timedelta(days=B.BETA_MIN)
    exp = sum(B.rank_slope(sig[d0 + timedelta(days=k)]) for k in range(B.BETA_MIN)) / B.BETA_MIN
    assert math.isclose(betas[d], exp)
    sig2 = dict(sig)                                         # změna dne D nemění β_D
    sig2[d] = [dict(r, r1=-r["x"]) for r in sig[d]]
    assert math.isclose(B.build_picks(sig2)[2][d], exp)
    few = {d0: sig[d0][:14]}
    assert B.build_picks(few)[1]["primary"]["few"] == 1


def _leg(sym, ret, fund=0.0):
    return {"sym": sym, "ret": ret, "fund": fund}


def test_simulate_netting_no_fill_and_recount():
    d1, d2, d4 = date(2021, 1, 1), date(2021, 1, 2), date(2021, 1, 4)
    days = {
        d1: ([_leg("A", 0.1), _leg("B", None)] + [_leg(f"L{i}", 0.0) for i in range(3)],
             [_leg(f"S{i}", 0.0, 0.001) for i in range(5)]),
        d2: ([_leg("A", 0.0)] + [_leg(f"L{i}", 0.0) for i in range(4)], [_leg(f"S{i}", 0.0, None) for i in range(5)]),
        d4: ([_leg(f"L{i}", 0.0) for i in range(5)], [_leg(f"S{i}", 0.0) for i in range(5)]),
    }
    out = B.simulate_variant(days)
    assert math.isclose(out[d1]["gross"], 0.01) and math.isclose(out[d1]["turn"], 0.9)  # NO_FILL B ⇒ váha 0
    assert math.isclose(out[d1]["fund"], 5 * 0.1 * 0.001)
    # d2: A drift 0,11 → 0,1 (0,01) + L3 nový 0,1 ⇒ open 0,11; d3 neobchodován ⇒ uzavření 1,0
    assert math.isclose(out[d2]["t_open"], 0.11) and math.isclose(out[d2]["t_close"], 1.0)
    assert math.isclose(out[d2]["fund"], -5 * 0.1 * B.FUND_FALLBACK)
    assert math.isclose(out[d4]["turn"], 2.0)
    assert math.isclose(out[d1]["net2"], 0.01 - 2 * B.SIDE_COST * 0.9 + out[d1]["fund"])
    trades = []
    for d, (lo, sh) in days.items():
        for side, leg in (("L", lo), ("S", sh)):
            for r in leg:
                trades.append({"D": d.isoformat(), "variant": "primary", "side": side, "sym": r["sym"],
                               "ret": "" if r["ret"] is None else repr(r["ret"]),
                               "fund": "" if r["fund"] is None else repr(r["fund"])})
    rc = B.recount_daily(trades)
    for d in days:
        assert abs(rc[("primary", d.isoformat())]["net2"] - out[d]["net2"]) <= 1e-12
        assert abs(rc[("primary", d.isoformat())]["turn"] - out[d]["turn"]) <= 1e-12


def test_fill_leg_no_fill_and_ok():
    d = date(2021, 5, 1)
    e1, e2 = d + timedelta(days=1), d + timedelta(days=2)
    px = {"PUSDT": {e1: {"x": 10.0, "fa": None, "f0": None, "lc": None}, e2: {"x": 11.0, "fa": None, "f0": None, "lc": None}}}
    fund = {"PUSDT": ([], {"2021-05"})}
    r = B.fill_leg({"sym": "P", "perp": "PUSDT", "x": 0.1, "r1": 0.0}, d, px, fund)
    assert math.isclose(r["ret"], 0.1) and r["exit_flag"] == "ok" and r["fund"] == 0
    px["PUSDT"][e1]["x"] = None
    r2 = B.fill_leg({"sym": "P", "perp": "PUSDT", "x": 0.1, "r1": 0.0}, d, px, fund)
    assert r2["exit_flag"] == "no_fill" and r2["ret"] is None


def test_gates_g0_fail_keeps_val_hold_closed():
    d = date(2020, 3, 1)
    mk = lambda g: {"gross": g, "fund": 0.0, "turn": 1.0, "t_open": 1.0, "t_close": 0.0, "net1": g - 0.00115,
                    "net2": g - 0.0023, "net3": g - 0.00345, "net2_full_rt": g - 0.0046}
    daily = {v: {d + timedelta(days=k): mk(0.0001 * ((-1) ** k)) for k in range(200)} for v in B.VARIANTS}
    res = B.evaluate(daily, {}, {"x": True})
    assert res["verdict"] == "NO-GO" and res["opened"] == ["lad"] and not res["gates"]["G0"]["pass"]
    res2 = B.evaluate(daily, {}, {"x": False})
    assert res2["verdict"] == "INCONCLUSIVE"


def test_constants_frozen():
    assert B.N_TRIALS == 496 and B.LEG == 5 and B.MIN_TRADABLE == 15 and B.MISMATCH == 0.25
    assert B.ENTRY_MS == 300000 and B.SIDE_COST == 0.00115 and B.SEGS[2][2] == date(2026, 11, 28)
    assert B.seg_of(date(2022, 12, 31)) == "lad" and B.seg_of(date(2023, 1, 1)) == "val" and B.seg_of(date(2026, 11, 29)) is None


def test_load_universe_from_frozen_coins():
    u = B.load_universe()
    assert 200 <= len(u) <= 288 and "BTC" in u and u["BTC"][1][0] == "BTCUSDT"
