"""Mechanické testy XRP_VOLATILITY_HARVEST_V1 (syntetická data, NE důkaz ziskovosti)."""
import pytest

from research.volatility_harvest.engine import Portfolio, State, run_path

Z = dict(mult=0.0, min_notional=0.0)   # bez nákladů / min. objemu pro hrubé testy


def alt_path():
    # A 1 -> 1,25 -> 1,0 ; B 1 -> 0,8 -> 1,0 (opačné střídání 1,25/0,8)
    return [("2020-01-01", 1.0, 1.25, 1.0, 0.8), ("2020-01-02", 1.25, 1.0, 0.8, 1.0)]


def test_alternating_daily_gross_10506_25():
    p, curve = run_path(alt_path(), "daily", **Z)
    assert curve[-1][1] == pytest.approx(10_506.25)


def test_alternating_buy_hold_10000():
    p, curve = run_path(alt_path(), "hold", **Z)
    assert curve[-1][1] == pytest.approx(10_000.0)


def test_flat_prices_no_trades_after_start():
    bars = [(f"2020-01-{d:02d}", 2.0, 2.0, 3.0, 3.0) for d in range(1, 11)]
    for rule in ("daily", "band3", "band5", "band10"):
        p, curve = run_path(bars, rule, **Z)
        assert len(p.s.trades) == 2 and curve[-1][1] == pytest.approx(10_000.0)


def test_identical_returns_no_rebalance():
    bars = [("2020-01-01", 1.0, 1.1, 5.0, 5.5), ("2020-01-02", 1.1, 1.3, 5.5, 6.5),
            ("2020-01-03", 1.3, 0.9, 6.5, 4.5)]
    p, _ = run_path(bars, "daily", **Z)
    assert len(p.s.trades) == 2


def test_costs_accounting_and_cash_conservation():
    p, _ = run_path(alt_path(), "daily", mult=1.0, min_notional=0.0)
    # start: 2 nákupy; den 2: prodej + nákup => 4 nohy
    assert [t["side"] for t in p.s.trades] == ["BUY", "BUY", "SELL", "BUY"]
    assert p.s.fees == pytest.approx(sum(t["cost"] for t in p.s.trades))
    k_leg = 1 - (1 - 0.0002) * (1 - 0.00095)
    assert p.s.trades[2]["cost"] == pytest.approx(p.s.trades[2]["notional"] * k_leg)
    gross, _ = run_path(alt_path(), "daily", **Z)
    net_final = p.mark(1.0, 1.0)
    assert net_final < gross.mark(1.0, 1.0)
    assert net_final + p.s.fees == pytest.approx(10_000 + (gross.mark(1.0, 1.0) - 10_000), rel=2e-3)


def test_threshold_equality_does_not_trade():
    p = Portfolio("band5", **Z)
    assert not p.wants_rebalance(0.55) and not p.wants_rebalance(0.45)
    assert p.wants_rebalance(0.5501) and p.wants_rebalance(0.4499)


def test_band_triggers_after_drift():
    bars = [("2020-01-01", 1.0, 1.0, 1.0, 1.0), ("2020-01-02", 1.0, 1.25, 1.0, 1.0),
            ("2020-01-03", 1.25, 1.25, 1.0, 1.0)]
    p, _ = run_path(bars, "band10", **Z)       # w = 0,5556 < 0,6 => nic
    assert len(p.s.trades) == 2
    p, _ = run_path(bars, "band5", **Z)        # w = 0,5556 > 0,55 => rebalance za open 3. dne
    assert len(p.s.trades) == 4 and p.s.trades[2]["day"] == "2020-01-03"


def test_missing_or_stale_quote_fails_closed():
    p = Portfolio("daily", **Z)
    p.start("2020-01-01", 1.0, 1.0)
    p.s.qty_a *= 2
    assert p.step("2020-01-02", None, 1.0, 1.0, 1.0) is False
    assert p.step("2020-01-03", 1.0, 1.0, 0.0, 1.0) is False
    assert len(p.s.trades) == 2


def test_no_negative_holdings_and_min_order():
    p, _ = run_path(alt_path(), "daily", mult=1.0, min_notional=1e9)
    assert p.s.trades == [] and p.s.cash == pytest.approx(10_000)   # pod min. objemem se nekupuje nic
    p, _ = run_path(alt_path(), "daily", mult=3.0, step_a=1.0, step_b=1.0, min_notional=5.0)
    p.check_invariants()
    assert all(t["qty"] == int(t["qty"]) for t in p.s.trades)


def test_no_future_leakage():
    base = alt_path() + [("2020-01-03", 1.0, 1.0, 1.0, 1.0)]
    shocked = alt_path() + [("2020-01-03", 1.0, 50.0, 1.0, 0.01)]   # jiný close posledního dne
    p1, _ = run_path(base, "daily", mult=1.0)
    p2, _ = run_path(shocked, "daily", mult=1.0)
    assert p1.s.trades == p2.s.trades


def test_idempotent_same_day_twice():
    p, _ = run_path(alt_path(), "daily", mult=1.0)
    n = len(p.s.trades)
    assert p.step("2020-01-02", 1.25, 0.8, 1.25, 0.8) is False
    assert len(p.s.trades) == n


def test_restart_recovery_identical():
    bars = alt_path() + [("2020-01-03", 1.0, 1.4, 1.0, 0.7), ("2020-01-04", 1.4, 1.1, 0.7, 0.9)]
    full, _ = run_path(bars, "band3", mult=1.0)
    part, _ = run_path(bars[:2], "band3", mult=1.0)
    restored = Portfolio("band3", mult=1.0, state=State.from_dict(part.s.to_dict()))
    for i in range(2, len(bars)):
        d, oa, _, ob, _ = bars[i]
        restored.step(d, bars[i - 1][2], bars[i - 1][4], oa, ob)
    assert restored.s.to_dict() == full.s.to_dict()


def test_usdt_cash_sleeve():
    bars = [("2020-01-01", 1.0, 2.0, None, None), ("2020-01-02", 2.0, 2.0, None, None)]
    p, curve = run_path(bars, "daily", b_is_cash=True, **Z)
    assert p.s.qty_b == pytest.approx(7_500) and curve[-1][1] == pytest.approx(15_000)
    assert p.weight_a(2.0, None) == pytest.approx(0.5)
