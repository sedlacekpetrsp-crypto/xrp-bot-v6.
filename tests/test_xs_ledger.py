"""Testy sdílené XS časové knihy (Dot PR191-RESULT MAJOR 1 + 2)."""
import random

import pytest

from research.xs_ledger.ledger import Leg, LedgerFailClosed, recount_orders, simulate

DAY = 86_400_000
T0 = 20_000 * DAY + 300_000  # 00:05
C = 0.00115


def leg(i, inst, side, ret, w=0.1, flag="ok", fund=0.0, late=0):
    t_in = T0 + i * DAY
    return Leg(day=f"d{i:03d}", inst=inst, side=side, w=w, t_in=t_in, t_sched=t_in + DAY,
               t_out=t_in + DAY + late, ret=ret, fund=fund, flag=flag)


def test_hold_same_instrument_nets_to_drift_only():
    legs = [leg(0, "AUSDT", 1, 0.0), leg(1, "AUSDT", 1, 0.0)]
    r = simulate(legs, C)
    # otevření 0,1 + zavření 0,1 na konci; mezi dny nulový obrat
    assert r["total_turn"] == pytest.approx(0.2)
    assert r["days"]["d001"]["t_open"] == pytest.approx(0.0)


def test_major1_redenomination_switch_is_close_plus_open():
    """A-USDT → 1000A-USDT: táž báze, jiný instrument ⇒ 0,1 zavřít + 0,1 otevřít, ne držení."""
    legs = [leg(0, "AUSDT", 1, 0.0), leg(1, "1000AUSDT", 1, 0.0)]
    r = simulate(legs, C)
    assert r["days"]["d001"]["t_open"] == pytest.approx(0.2)
    assert r["total_turn"] == pytest.approx(0.4)
    assert recount_orders(legs)["total_turn"] == pytest.approx(0.4)


def test_major2_forced_late_exit_not_netted_and_extra_cost():
    ok = [leg(0, "AUSDT", 1, 0.0), leg(1, "AUSDT", 1, 0.0)]
    forced = [leg(0, "AUSDT", 1, 0.0, flag="forced", late=3_600_000), leg(1, "AUSDT", 1, 0.0)]
    a, b = simulate(ok, C), simulate(forced, C)
    assert b["total_turn"] == pytest.approx(a["total_turn"] + 0.2)
    assert b["n_forced"] == 1
    assert b["days"]["d000"]["overhang_expo"] == pytest.approx(0.1)
    assert recount_orders(forced)["total_turn"] == pytest.approx(b["total_turn"])


def test_major2_no_exit_fails_closed():
    with pytest.raises(LedgerFailClosed):
        simulate([leg(0, "AUSDT", 1, None, flag="no_exit")], C)
    with pytest.raises(LedgerFailClosed):
        recount_orders([leg(0, "AUSDT", 1, 0.01, flag="unresolved")])


def test_ok_flag_with_off_schedule_exit_fails_closed():
    with pytest.raises(LedgerFailClosed):
        simulate([leg(0, "AUSDT", 1, 0.0, late=60_000)], C)


def test_missing_funding_fails_closed_unless_bound():
    l = [leg(0, "AUSDT", -1, 0.0, fund=None, flag="forced", late=DAY)]
    with pytest.raises(LedgerFailClosed):
        simulate(l, C)
    r = simulate(l, C, fund_bound=0.001)
    # 48 h držení = 6 intervalů 8 h, vždy proti pozici
    assert r["days"]["d000"]["fund"] == pytest.approx(-0.1 * 0.001 * 6)
    assert r["n_fund_bound"] == 1


def test_no_fill_is_zero_weight():
    legs = [leg(0, "AUSDT", 1, 0.0), leg(0, "BUSDT", -1, None, flag="no_fill")]
    legs[1] = Leg(**{**legs[1].__dict__, "t_in": None, "t_out": None})
    r = simulate(legs, C)
    assert r["total_turn"] == pytest.approx(0.2)


def test_gap_day_closes_and_reopens():
    legs = [leg(0, "AUSDT", 1, 0.0), leg(2, "AUSDT", 1, 0.0)]
    assert simulate(legs, C)["total_turn"] == pytest.approx(0.4)


def test_random_books_two_paths_agree():
    rnd = random.Random(20261227)
    insts = ["AUSDT", "1000AUSDT", "BUSDT", "CUSDT", "DUSDT", "EUSDT"]
    for _ in range(200):
        legs = []
        for i in range(rnd.randint(1, 12)):
            if rnd.random() < 0.15:
                continue  # mezera
            for s in rnd.sample(insts, 4):
                fl = "forced" if rnd.random() < 0.1 else "ok"
                legs.append(leg(i, s, rnd.choice((1, -1)), rnd.uniform(-0.2, 0.2), flag=fl,
                                late=rnd.randint(1, 5) * 3_600_000 if fl == "forced" else 0,
                                fund=rnd.uniform(-1e-3, 1e-3)))
        if not legs:
            continue
        a, b = simulate(legs, C), recount_orders(legs)
        assert a["total_turn"] == pytest.approx(b["total_turn"], rel=1e-12, abs=1e-12)
        for d, v in a["days"].items():
            assert v["gross"] == pytest.approx(b["gross"][d])
            assert v["fund"] == pytest.approx(b["fund"][d])
            assert v["net2"] == pytest.approx(v["gross"] - 2 * C * v["turn"] + v["fund"])
