"""Testy XS časové knihy r2 (Dot PR191-RESULT MAJOR 1+2, Dot PR192 MAJOR 1–3).

Ruční protipříklady Dota jsou přepsané jako regresní testy s ručně spočtenou referencí."""
import math
import random

import pytest

from research.xs_ledger.ledger import Leg, LedgerFailClosed, reconcile, simulate

H = 3_600_000
DAY = 24 * H
T0 = 20_000 * DAY + 300_000
CAL = [T0 + i * DAY for i in range(6)]
A, A1000, B = "binance-um:AUSDT:x1", "binance-um:1000AUSDT:x1000", "binance-um:BUSDT:x1"


def ok(i, inst, side, w, p_in, p_out, lid=None, **kw):
    return Leg(leg_id=lid or f"{inst}-{i}", inst=inst, side=side, w=w, flag="ok", t_in=CAL[i], p_in=p_in,
               t_sched=CAL[i + 1], t_out=CAL[i + 1], p_out=p_out, fund_complete=True, **kw)


def run(legs, c=0.0, cal=CAL, cap=2.0, **kw):
    s = simulate(cal, legs, c, cap, **kw)
    assert reconcile(s, c)["match"]
    return s


def test_redenomination_switch_is_close_plus_open():
    s = run([ok(0, A, 1, 0.1, 1.0, 1.0), ok(1, A1000, 1, 0.1, 1000.0, 1000.0)], c=0.001)
    assert s["rows"][1]["turn"] == pytest.approx(0.2, abs=1e-4)


def test_same_contract_hold_nets():
    s = run([ok(0, A, 1, 0.1, 1.0, 1.0), ok(1, A, 1, 0.1, 1.0, 1.0)], c=0.001)
    assert s["rows"][1]["turn"] == pytest.approx(0.0, abs=1e-4)  # jen Δqty z driftu NAV


def test_dot_major1_forced_overhang_event_time():
    """D0 long A w=.5 @100, plán D1 nejde zavřít (mark 100), D1 otevře B .5, A zavře D2 @200."""
    a = Leg(leg_id="A0", inst=A, side=1, w=0.5, flag="forced", t_in=CAL[0], p_in=100.0, t_sched=CAL[1],
            t_out=CAL[2], p_out=200.0, marks=((CAL[1], 100.0),), fund_complete=True)
    b = ok(1, B, 1, 0.5, 10.0, 10.0, lid="B1")
    s = run([a, b], cal=CAL[:3])
    r = s["rows"]
    assert r[0]["ret"] == pytest.approx(0.0)
    assert r[1]["ret"] == pytest.approx(0.0)          # D0→D1 nic z budoucího výstupu
    assert r[1]["gross_expo"] == pytest.approx(1.0)   # A přesah + B
    assert r[1]["overhang_expo"] == pytest.approx(0.5)
    assert r[2]["ret"] == pytest.approx(0.5)          # zisk A až v intervalu D1→D2
    assert s["nav_end"] == pytest.approx(1.5)


def test_reopen_same_contract_during_overhang_fails_closed():
    a = Leg(leg_id="A0", inst=A, side=1, w=0.1, flag="forced", t_in=CAL[0], p_in=1.0, t_sched=CAL[1],
            t_out=CAL[1] + H, p_out=1.0, fund_complete=True)
    with pytest.raises(LedgerFailClosed):
        simulate(CAL, [a, ok(1, A, 1, 0.1, 1.0, 1.0)], 0.0, 2.0)


def test_missing_mark_fails_closed():
    a = Leg(leg_id="A0", inst=A, side=1, w=0.1, flag="forced", t_in=CAL[0], p_in=1.0, t_sched=CAL[1],
            t_out=CAL[2], p_out=1.0, fund_complete=True)
    with pytest.raises(LedgerFailClosed):
        simulate(CAL, [a], 0.0, 2.0)


def test_dot_major2_funding_uses_mark_at_settlement():
    """long w=.1 @100, settlement mark 200, sazba 1 % ⇒ −0,002 NAV (ne −0,001)."""
    l = Leg(leg_id="A0", inst=A, side=1, w=0.1, flag="ok", t_in=CAL[0], p_in=100.0, t_sched=CAL[1],
            t_out=CAL[1], p_out=200.0, funding=((CAL[0] + 8 * H, 0.01, 200.0),), fund_complete=True)
    s = run([l])
    assert s["fund_cash"] == pytest.approx(-0.002)


def test_settlement_at_exit_timestamp_is_paid():
    l = ok(0, A, -1, 0.1, 1.0, 1.0, funding=((CAL[1], 0.001, 1.0),))
    assert run([l])["fund_cash"] == pytest.approx(0.0001)   # short přijímá


def test_unknown_funding_is_not_certifiable_bound_is_sensitivity_only():
    l = Leg(leg_id="A0", inst=A, side=1, w=0.1, flag="ok", t_in=CAL[0], p_in=1.0, t_sched=CAL[1],
            t_out=CAL[1], p_out=1.0)
    s = run([l], fund_bound=0.001)
    assert s["status"] == "UNKNOWN" and not s["certifiable"]
    assert s["sensitivity_fund_bound_cash"] == pytest.approx(-0.1 * 0.001 * 24)
    assert s["nav_end"] == pytest.approx(1.0)   # mez se do NAV nepromítá


def test_dot_major3_all_no_fill_day_keeps_calendar_row():
    nf = Leg(leg_id="nf1", inst=B, side=1, w=0.1, flag="no_fill")
    s = run([ok(0, A, 1, 0.1, 1.0, 1.1), nf, ok(2, A, 1, 0.1, 1.0, 1.0)], cal=CAL[:4])
    assert [r["t"] for r in s["rows"]] == CAL[:4]
    assert s["rows"][1]["n_open"] == 0 and s["rows"][2]["ret"] == pytest.approx(0.0)  # interval bez pozic zůstává v kalendáři


@pytest.mark.parametrize("bad", [
    dict(side_cost=-0.001), dict(fund_bound=-0.001), dict(side_cost=float("nan")),
])
def test_invalid_parameters(bad):
    kw = {"side_cost": 0.0, **bad}
    c = kw.pop("side_cost")
    with pytest.raises(LedgerFailClosed):
        simulate(CAL, [ok(0, A, 1, 0.1, 1.0, 1.0)], c, 2.0, **kw)


@pytest.mark.parametrize("change", [
    dict(p_out=float("inf")), dict(p_out=0.0), dict(t_out=CAL[0]), dict(t_in=CAL[0] + 1),
    dict(inst="AUSDT"), dict(flag="no_exit"), dict(flag="unresolved"), dict(flag="forced"),
    dict(t_out=CAL[1] + H), dict(funding=((CAL[0], 0.001, 1.0),)), dict(funding=((CAL[0] + H, float("nan"), 1.0),)),
])
def test_invalid_legs_fail_closed(change):
    l = ok(0, A, 1, 0.1, 1.0, 1.0)
    with pytest.raises(LedgerFailClosed):
        simulate(CAL, [Leg(**{**l.__dict__, **change})], 0.0, 2.0)


def test_no_fill_with_entry_fields_fails_closed():
    with pytest.raises(LedgerFailClosed):
        simulate(CAL, [Leg(leg_id="x", inst=A, side=1, w=0.1, flag="no_fill", t_in=CAL[0])], 0.0, 2.0)


def test_random_books_reconcile():
    rnd = random.Random(20261227)
    insts = [A, A1000, B, "binance-um:CUSDT:x1", "binance-um:DUSDT:x1"]
    for _ in range(200):
        legs, busy = [], {}
        for i in range(len(CAL) - 2):
            for k, s in enumerate(rnd.sample(insts, 3)):
                if busy.get(s, -1) >= CAL[i]:
                    continue
                p = rnd.uniform(0.5, 2.0)
                if rnd.random() < 0.15:
                    po = p * rnd.uniform(0.7, 1.3)
                    l = Leg(leg_id=f"{i}-{k}", inst=s, side=rnd.choice((1, -1)), w=0.15, flag="forced",
                            t_in=CAL[i], p_in=p, t_sched=CAL[i + 1], t_out=CAL[i + 2], p_out=po,
                            marks=((CAL[i + 1], p * rnd.uniform(0.8, 1.2)),),
                            funding=((CAL[i] + 8 * H, rnd.uniform(-1e-3, 1e-3), p),), fund_complete=True)
                    busy[s] = CAL[i + 2]
                else:
                    l = ok(i, s, rnd.choice((1, -1)), 0.15, p, p * rnd.uniform(0.8, 1.2), lid=f"{i}-{k}",
                           funding=((CAL[i] + 16 * H, rnd.uniform(-1e-3, 1e-3), p),))
                    busy[s] = CAL[i + 1] - 1
                legs.append(l)
        s = run(legs, c=0.00115)
        assert len(s["rows"]) == len(CAL) and all(math.isfinite(r["nav"]) for r in s["rows"])


# ---------------------------------------------------------------- r3: Dot PR192-R2 MAJOR 1–3
def _exit_and_reenter(p_out, p_in2, side2=1):
    a = ok(0, A, 1, 0.5, 1.0, p_out, lid="A0")
    b = Leg(leg_id="A1", inst=A, side=side2, w=2 / 3, flag="ok", t_in=CAL[1], p_in=p_in2, t_sched=CAL[2],
            t_out=CAL[2], p_out=p_in2, fund_complete=True)
    return [a, b]


@pytest.mark.parametrize("side2", [1, -1])
def test_r2_major1_different_prices_same_notional_no_fake_netting(side2):
    """D0 long A qty .5 @1, D1 výstup @2 (notional 1) a nový vstup @1 w 2/3 při NAV 1,5 (qty 1, notional 1)."""
    s = run(_exit_and_reenter(2.0, 1.0, side2), c=0.01, cal=CAL[:3])
    od = [o for o in s["orders"] if o["t"] == CAL[1]]
    assert len(od) == 2                                    # bez nettingu: close i open
    assert sum(o["notional"] for o in od) == pytest.approx(2.0, rel=1e-2)  # NAV 1,5 snížené vstupním nákladem D0


def test_r2_major1_same_price_nets_by_qty():
    s = run(_exit_and_reenter(1.0, 1.0), c=0.01, cal=CAL[:3])
    od = [o for o in s["orders"] if o["t"] == CAL[1]]
    q0 = 0.5
    nav1 = 1 - 0.01 * 0.5
    assert len(od) == 1 and od[0]["dqty"] == pytest.approx(2 / 3 * nav1 - q0)


def test_r2_major2_entry_cost_in_first_row_and_chain_from_one():
    s = run([ok(0, A, 1, 0.5, 1.0, 1.0)], c=0.01, cal=CAL[:2])
    assert s["rows"][0]["ret"] == pytest.approx(-0.005)
    assert s["nav_end"] == pytest.approx(0.99)
    assert (1 + s["rows"][0]["ret"]) * (1 + s["rows"][1]["ret"]) == pytest.approx(0.99)


def test_r2_major2_offgrid_forced_exit_cost_in_row():
    a = Leg(leg_id="A0", inst=A, side=1, w=0.5, flag="forced", t_in=CAL[0], p_in=1.0, t_sched=CAL[1],
            t_out=CAL[1] + H, p_out=1.0, marks=((CAL[1], 1.0),), fund_complete=True)
    s = run([a], c=0.01, cal=CAL[:3])
    assert s["rows"][2]["cost"] == pytest.approx(0.005)      # výstup v (D1, D2]
    assert sum(r["cost"] for r in s["rows"]) == pytest.approx(sum(o["cost"] for o in s["orders"]))
    assert s["nav_end"] == pytest.approx(0.99)


def test_r2_major3_cap_breach_with_overhang_not_certifiable():
    a = Leg(leg_id="A0", inst=A, side=1, w=0.8, flag="forced", t_in=CAL[0], p_in=1.0, t_sched=CAL[1],
            t_out=CAL[2], p_out=1.0, marks=((CAL[1], 1.0),), fund_complete=True)
    s = run([a, ok(1, B, 1, 0.8, 1.0, 1.0)], cal=CAL[:3], cap=1.0)
    assert s["rows"][1]["gross_expo"] == pytest.approx(1.6)
    assert s["status"] == "FAIL_CAP" and not s["certifiable"]


def test_r2_major3_insolvency_after_cost_fails_closed():
    with pytest.raises(LedgerFailClosed):
        simulate(CAL, [ok(0, A, 1, 5.0, 1.0, 1.0)], 0.3, 10.0)


def test_r2_major3_offgrid_event_without_marks_is_unknown():
    a = Leg(leg_id="A0", inst=A, side=1, w=0.2, flag="forced", t_in=CAL[0], p_in=1.0, t_sched=CAL[1],
            t_out=CAL[1] + H, p_out=1.0, marks=((CAL[1], 1.0),), fund_complete=True)
    b = Leg(leg_id="B0", inst=B, side=1, w=0.2, flag="forced", t_in=CAL[0], p_in=1.0, t_sched=CAL[1],
            t_out=CAL[1] + 2 * H, p_out=1.0, marks=((CAL[1], 1.0),), fund_complete=True)
    s = run([a, b], cal=CAL[:3])
    assert s["status"] == "UNKNOWN" and s["solvency_unmarked_t"] == [CAL[1] + H]
    b2 = Leg(**{**b.__dict__, "marks": ((CAL[1], 1.0), (CAL[1] + H, 1.0))})
    assert run([a, b2], cal=CAL[:3])["status"] == "OK"


def test_gross_cap_required_positive():
    with pytest.raises(LedgerFailClosed):
        simulate(CAL, [ok(0, A, 1, 0.1, 1.0, 1.0)], 0.0, 0.0)


# ---------------------------------------------------------------- r4: Dot PR192-R3 — strop i mimo kalendář
def test_r3_cap_checked_offgrid():
    """cap=1: short w=.5 @1, mezi D0/D1 settlement rate 0 s markem 1,8 (i v marks), D1 výstup @1.
    Off-grid NAV .6, gross .9 ⇒ 1,5 > 1 ⇒ FAIL_CAP."""
    tm = CAL[0] + 12 * H
    l = Leg(leg_id="A0", inst=A, side=-1, w=0.5, flag="ok", t_in=CAL[0], p_in=1.0, t_sched=CAL[1], t_out=CAL[1],
            p_out=1.0, marks=((tm, 1.8),), funding=((tm, 0.0, 1.8),), fund_complete=True)
    s = run([l], cal=CAL[:2], cap=1.0)
    assert s["cap_breach_t"] == [tm] and s["status"] == "FAIL_CAP" and not s["certifiable"]


def test_r3_mark_only_offgrid_also_checked():
    tm = CAL[0] + 6 * H
    l = ok(0, A, -1, 0.5, 1.0, 1.0, marks=((tm, 1.8),))
    assert run([l], cal=CAL[:2], cap=1.0)["cap_breach_t"] == [tm]
