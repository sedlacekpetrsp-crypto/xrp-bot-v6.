import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from verdict import verdict  # noqa: E402


def _a(s, n, pnl, h1, h2, cost=1000.0, **kw):
    r = dict(strategy=s, n=n, n_not_resolved=0, pnl=pnl, cost=cost, n_h1=n // 2, pnl_h1=h1,
             n_h2=n - n // 2, pnl_h2=h2, realized_sum=0, dup_rows=0)
    r.update(kw)
    return r


def _b(s, n, pnl, **kw):
    r = dict(strategy=s, n=n, n_with_sell=0, pnl_b=pnl, pnl_fee_x2=pnl - 1, pnl_fee_x3=pnl - 2, pnl_slip_1tick=pnl - 3)
    r.update(kw)
    return r


def test_pass_upper_bound_only():
    v = verdict([_a("instant_pair", 400, 10, 4, 6)], [_b("instant_pair", 400, 10)], [])
    assert v["instant_pair"]["verdict"] == "PROŠLO_HORNÍ_MEZ"
    assert v["instant_pair_confirmed"]["verdict"] == "NEPRŮKAZNÉ"


def test_one_half_negative_fails():
    v = verdict([_a("instant_pair", 400, 10, -1, 11)], [_b("instant_pair", 400, 10)], [])
    assert v["instant_pair"]["verdict"] == "NEPROŠLO"


def test_too_few_markets_inconclusive():
    v = verdict([_a("instant_pair_confirmed", 20, 5, 2, 3)], [_b("instant_pair_confirmed", 20, 5)], [])
    assert v["instant_pair_confirmed"]["verdict"] == "NEPRŮKAZNÉ"


def test_path_disagreement_invalid():
    v = verdict([_a("instant_pair", 400, 10, 4, 6)], [_b("instant_pair", 400, 9.9)], [])
    assert v["instant_pair"]["verdict"] == "INVALID_RUN"


def test_count_mismatch_and_dups_invalid():
    v = verdict([_a("instant_pair", 400, 10, 4, 6, dup_rows=2)], [_b("instant_pair", 399, 10)], [])
    assert v["instant_pair"]["verdict"] == "INVALID_RUN"
    assert len(v["instant_pair"]["issues"]) == 2


def test_stress_flags():
    v = verdict([_a("instant_pair", 400, 1.5, 0.5, 1.0)], [_b("instant_pair", 400, 1.5)], [])
    assert v["instant_pair"]["stress_flags"] == ["pnl_fee_x3", "pnl_slip_1tick"]
