import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import eval_d2 as E  # noqa: E402

OK_STATS = {"n_total": 1000, "n_recon_bad": 0, "n_c": 0, "n_token_found": 1000, "n_trades_complete": 1000}


def mk_leg(side, ts, p, q=10, rate=0.01, trades=()):
    return E.Leg(side=side, ts=ts, shares=q, cost=q * (p + rate * p * (1 - p)), trades=list(trades))


def buy(ts, price, size):
    return E.Trade(ts=ts, side="BUY", price=price, size=size)


def test_net_price_roundtrip():
    for r in (0.0, 0.01, 0.05):
        for p in (0.03, 0.47, 0.5, 0.91):
            c = p + r * p * (1 - p)
            assert abs(E.net_price(c, r) - p) < 1e-12


def test_net_price_rejects_nan():
    with pytest.raises(ValueError):
        E.net_price(float("nan"), 0.01)


def test_feasibility_window_and_depth():
    t = 1000.7  # floor 1000 ⇒ okno [1002, 1007]
    leg = mk_leg("UP", t, 0.48, trades=[buy(1001, 0.48, 100)])  # před L
    assert not E.leg_feasible(leg, 0.48, 2)
    leg = mk_leg("UP", t, 0.48, trades=[buy(1002, 0.48, 19.9)])  # < 2·q
    assert not E.leg_feasible(leg, 0.48, 2)
    leg = mk_leg("UP", t, 0.48, trades=[buy(1002, 0.48, 10), buy(1007, 0.47, 10)])
    assert E.leg_feasible(leg, 0.48, 2)
    leg = mk_leg("UP", t, 0.48, trades=[buy(1008, 0.48, 100)])  # za W
    assert not E.leg_feasible(leg, 0.48, 2)
    leg = mk_leg("UP", t, 0.48, trades=[buy(1003, 0.49, 100)])  # dražší než p
    assert not E.leg_feasible(leg, 0.48, 2)
    leg = mk_leg("UP", t, 0.48, trades=[E.Trade(1003, "SELL", 0.40, 100)])  # taker SELL ≠ ask
    assert not E.leg_feasible(leg, 0.48, 2)


def _pair_market(i, feasible_up=True, feasible_dn=True, winner="UP", pu=0.47, pd=0.50, settle=None):
    t = 1796700000 + i * 300
    tu = [buy(t + 3, pu, 50)] if feasible_up else []
    td = [buy(t + 3, pd, 50)] if feasible_dn else []
    return E.Market(slug=f"x-{i}", settle_ts=settle or t + 300, winner=winner, rate=0.01,
                    legs=[mk_leg("UP", t, pu, trades=tu), mk_leg("DOWN", t, pd, trades=td)])


def test_market_pnl_states():
    m = _pair_market(0)
    pnl, st = E.market_pnl(m, 1, 2)
    exp = 10 - 10 * (0.47 + 0.01 * 0.47 * 0.53) - 10 * (0.50 + 0.01 * 0.25)
    assert st == "pair" and abs(pnl - exp) < 1e-12
    pnl, st = E.market_pnl(_pair_market(0, feasible_dn=False, winner="DOWN"), 1, 2)
    assert st == "orphan" and pnl < 0  # sirotek UP, vyhrál DOWN
    pnl, st = E.market_pnl(_pair_market(0, False, False), 1, 2)
    assert st == "missed" and pnl == 0.0
    # k = 3 je dražší než k = 1
    assert E.market_pnl(m, 3, 2)[0] < E.market_pnl(m, 1, 2)[0]


def test_verdict_pass_on_clear_edge():
    ms = [_pair_market(i, winner="UP" if i % 2 else "DOWN") for i in range(600)]
    ms += [_pair_market(1000 + i, settle=E.H_SPLIT_TS + 10 + i * 300) for i in range(10)]
    r = E.evaluate(ms, OK_STATS)
    assert r["verdict"] == "PROŠLO (proxy)", r
    assert r["boot_lower_99"] > 0


def test_verdict_low_n_inconclusive():
    ms = [_pair_market(i) for i in range(100)] + [_pair_market(10_000, settle=E.H_SPLIT_TS + 5)]
    assert E.evaluate(ms, OK_STATS)["verdict"] == "NEPRŮKAZNÉ"


def test_verdict_fail_when_orphans_lose():
    # páry s nulovou hranou + ztrátoví sirotci ⇒ PnL ≤ 0
    ms = [_pair_market(i, pu=0.5, pd=0.5) for i in range(300)]
    ms += [_pair_market(400 + i, feasible_dn=False, winner="DOWN") for i in range(300)]
    assert E.evaluate(ms, OK_STATS)["verdict"] == "NEPROŠLO"


def test_fee_x3_gate():
    # hrubá hrana 0,02/kus ≈ 4× poplatek při r=0,01? p(1-p)≈0,25 ⇒ poplatek/kus/noha 0,0025 ⇒ pár 0,005;
    # hrana 0,012 ⇒ ×3 = 0,015 > 0,012 ⇒ k=3 záporné ⇒ ne PROŠLO
    ms = [_pair_market(i, pu=0.494, pd=0.494, winner="UP" if i % 2 else "DOWN") for i in range(600)]
    ms += [_pair_market(1000 + i, pu=0.494, pd=0.494, settle=E.H_SPLIT_TS + 10 + i * 300) for i in range(5)]
    r = E.evaluate(ms, OK_STATS)
    assert r["results"]["L2_k1"]["pnl"] > 0 and r["results"]["L2_k3"]["pnl"] < 0
    assert r["verdict"] == "NEPRŮKAZNÉ"


def test_c_markets_count_as_full_loss():
    ms = [_pair_market(i) for i in range(600)] + [_pair_market(1000, settle=E.H_SPLIT_TS + 5)]
    base = E.evaluate(ms, OK_STATS)["results"]["L2_k1"]["pnl"]
    r = E.evaluate(ms, OK_STATS, c_markets=[(1796700000, 1e6)])
    assert math.isclose(r["results"]["L2_k1"]["pnl"], base - 1e6)
    assert r["verdict"] == "NEPROŠLO"


@pytest.mark.parametrize("key,val", [("n_recon_bad", 11), ("n_c", 11), ("n_token_found", 989),
                                     ("n_trades_complete", 949), ("version_changed", True)])
def test_integrity_invalid(key, val):
    st = dict(OK_STATS, **{key: val})
    assert E.evaluate([_pair_market(0)], st)["verdict"] == "INVALID_RUN"


def test_bootstrap_deterministic():
    b = {1: [1.0, -0.5], 2: [0.3], 3: [-0.2, 0.4]}
    assert E.bootstrap_lower(b, reps=500) == E.bootstrap_lower(b, reps=500)
