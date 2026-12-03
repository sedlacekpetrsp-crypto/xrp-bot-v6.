"""Syntetické regresní testy verdict_d1 (review ChatGPT PR #86 body 1–5)."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from verdict_d1 import verdict  # noqa: E402

S = "instant_pair"
C = "instant_pair_confirmed"


def A(s=S, n=400, pnl=10.0, h1=4.0, h2=6.0, cost=1000.0, **kw):
    r = dict(strategy=s, n=n, n_status_bad=0, n_null=0, pnl=pnl, cost=cost, n_h1=n // 2, pnl_h1=h1,
             n_h2=n - n // 2, pnl_h2=h2, realized_abs=0, dup_rows=0)
    r.update(kw)
    return r


def R(s=S, n=400, pnl=10.0, cost=1000.0, **kw):
    r = dict(strategy=s, n=n, n_no_fills=0, n_with_sell=0, n_cost_mismatch=0, n_pnl_mismatch=0,
             n_share_mismatch=0, pnl_b=pnl, cost_b=cost, pnl_fee_x2=pnl - 1, pnl_fee_x3=pnl - 2, pnl_slip_1tick=pnl - 3)
    r.update(kw)
    return r


def v(a, r, c=()):
    return verdict(list(a), list(r), list(c))


def test_pass_is_only_upper_bound():
    out = v([A()], [R()])
    assert out[S]["verdict"] == "PROŠLO_HORNÍ_MEZ"
    assert out[C]["verdict"] == "NEPRŮKAZNÉ"


# bod 1: žádné tiché None→0, NaN/Inf, jednostranně chybějící cesta
def test_none_pnl_invalid():
    assert v([A(pnl=None)], [R()])[S]["verdict"] == "INVALID_RUN"


def test_nan_and_inf_invalid():
    assert v([A(pnl=float("nan"))], [R()])[S]["verdict"] == "INVALID_RUN"
    assert v([A()], [R(pnl=float("inf"))])[S]["verdict"] == "INVALID_RUN"


def test_missing_key_invalid():
    r = R()
    del r["n_share_mismatch"]
    assert v([A()], [r])[S]["verdict"] == "INVALID_RUN"


def test_one_sided_missing_path_invalid_not_low_n():
    assert v([A()], [])[S]["verdict"] == "INVALID_RUN"
    assert v([], [R()])[S]["verdict"] == "INVALID_RUN"


def test_both_missing_inconclusive():
    assert v([], [])[S]["verdict"] == "NEPRŮKAZNÉ"


# bod 2: nevyřešené statusy / NULL
def test_status_bad_invalid():
    assert v([A(n_status_bad=1)], [R()])[S]["verdict"] == "INVALID_RUN"
    assert v([A(n_null=1)], [R()])[S]["verdict"] == "INVALID_RUN"


# bod 3: cost shoda + per-slug rekonciliace (kompenzující chyby)
def test_cost_disagreement_invalid_even_if_pnl_agrees():
    assert v([A()], [R(cost=1000.5)])[S]["verdict"] == "INVALID_RUN"


def test_compensating_per_slug_errors_invalid():
    # agregát PnL i cost sedí, ale 2 trhy se navzájem vyrovnávají
    assert v([A()], [R(n_pnl_mismatch=2)])[S]["verdict"] == "INVALID_RUN"
    assert v([A()], [R(n_cost_mismatch=2)])[S]["verdict"] == "INVALID_RUN"


def test_unequal_up_down_shares_invalid():
    assert v([A()], [R(n_share_mismatch=1)])[S]["verdict"] == "INVALID_RUN"


def test_halves_must_sum():
    assert v([A(h1=4.0, h2=5.0)], [R()])[S]["verdict"] == "INVALID_RUN"


# bod 4: explicitní brána verze/7 dní a C
def test_secondary_cannot_pass_short_version():
    out = v([A(s=C)], [R(s=C)])
    assert out[C]["verdict"] == "NEPRŮKAZNÉ" and "verze" in out[C]["reason"]


def test_unsettled_blocks_positive_verdict():
    out = v([A()], [R()], [dict(strategy=S, slugs_with_fills_no_settlement=3)])
    assert out[S]["verdict"] == "NEPRŮKAZNÉ"


def test_unsettled_does_not_mask_failure():
    out = v([A(pnl=2.0, h1=-1.0, h2=3.0)], [R(pnl=2.0)], [dict(strategy=S, slugs_with_fills_no_settlement=3)])
    assert out[S]["verdict"] == "NEPROŠLO"


def test_low_n_and_negative_half():
    assert v([A(n=299)], [R(n=299)])[S]["verdict"] == "NEPRŮKAZNÉ"
    assert v([A(pnl=10.0, h1=-1.0, h2=11.0)], [R()])[S]["verdict"] == "NEPROŠLO"


# bod 5: stres jen omezení
def test_stress_flags_do_not_change_verdict():
    out = v([A(pnl=1.5, h1=0.5, h2=1.0)], [R(pnl=1.5)])
    assert out[S]["verdict"] == "PROŠLO_HORNÍ_MEZ"
    assert out[S]["stress_flags"] == ["pnl_fee_x3", "pnl_slip_1tick"]


def test_bad_c_input_invalid():
    out = v([A()], [R()], [dict(strategy=S, slugs_with_fills_no_settlement=None)])
    assert out[S]["verdict"] == "INVALID_RUN"
