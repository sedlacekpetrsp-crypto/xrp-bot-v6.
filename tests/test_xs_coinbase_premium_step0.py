"""Offline testy kroku 0 XS_COINBASE_PREMIUM_1D (bez sítě, syntetická data; šablona testů PR #175)."""
import math
from datetime import date, timedelta

from research.xs_coinbase_premium_step0 import audit as A


def test_candidate_bases_filters_stables_and_leveraged():
    syms = ["BTCUSDT", "XRPUSDT", "USDCUSDT", "BTCUPUSDT", "ETHDOWNUSDT", "BNBBULLUSDT", "ETHBTC", "FDUSDUSDT", "USDT", "\u5e01\u5b89USDT", "a1USDT"]
    assert A.candidate_bases(syms) == ["BTC", "XRP"]


def test_split_and_month():
    assert A.split_of(date(2018, 1, 1)) == "dev"
    assert A.split_of(date(2024, 12, 31)) == "dev"
    assert A.split_of(date(2025, 1, 1)) == "holdout"
    assert A.split_of(date(2026, 12, 1)) is None
    assert A.split_of(date(2017, 12, 31)) is None
    assert A.month_key(date(2020, 3, 9)) == "2020-03"


def test_spearman_and_ties():
    assert A.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0
    assert A.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert A.ranks([5, 1, 5]) == [2.5, 1.0, 2.5]
    assert A.spearman([1, 1, 1], [1, 2, 3]) is None


def test_parse_kline_ms_and_us():
    ms = "1704067200000,1,2,0.5,1.5,100,1704153599999,150,10,50,75,0"
    us = "1735689600000000,1,2,0.5,2.5,100,1735775999999999,250,10,50,75,0"
    assert A.parse_kline_csv(ms) == {date(2024, 1, 1): (1.5, 150.0)}
    assert A.parse_kline_csv("open_time,o\n" + us) == {date(2025, 1, 1): (2.5, 250.0)}


def test_parse_coinbase():
    c = [[1588291200, 1.0, 3.0, 2.0, 2.5, 4.0], ["bad"], [1588377600, 1, 1, 1, 1, 0]]
    assert A.parse_coinbase(c) == {date(2020, 5, 1): (2.5, 10.0), date(2020, 5, 2): (1.0, 0.0)}


def test_coinbase_windows_cover_range_without_overlap():
    w = A.coinbase_windows(date(2017, 12, 1), date(2026, 11, 30))
    assert w[0][1] == date(2026, 11, 30) and w[-1][0] == date(2017, 12, 1)
    assert all((b - a).days + 1 <= 300 for a, b in w)
    assert all(w[i][0] - timedelta(days=1) == w[i + 1][1] for i in range(len(w) - 1))
    assert sum((b - a).days + 1 for a, b in w) == (date(2026, 11, 30) - date(2017, 12, 1)).days + 1


def test_usd_online_filters_quote_status_disabled():
    p = [{"base_currency": "BTC", "quote_currency": "USD", "status": "online", "trading_disabled": False},
         {"base_currency": "ETH", "quote_currency": "USD", "status": "delisted", "trading_disabled": True},
         {"base_currency": "SOL", "quote_currency": "USD", "status": "online", "trading_disabled": True},
         {"base_currency": "ADA", "quote_currency": "EUR", "status": "online", "trading_disabled": False}]
    assert A.usd_online(p) == ({"BTC"}, 1)
    assert A.usd_online({"message": "x"}) == (set(), 0)


def test_coverage_by_year():
    rows = [{"date": "2020-01-01", "n_valid": 0, "n_tradable": 0}, {"date": "2020-01-02", "n_valid": 20, "n_tradable": 16},
            {"date": "2021-01-01", "n_valid": 5, "n_tradable": 5}]
    c = A.coverage_by_year(rows)
    assert c["2020"] == {"days": 2, "days_nonempty": 1, "days_neff": 1, "valid_coin_days": 20}
    assert c["2021"]["days_neff"] == 0


def _panel(n, d, fx=1.002, prem=None, mismatch=()):
    up, bn, pm = {}, {}, {}
    for i in range(n):
        b = f"C{i:02d}"
        px = 1.0 + i
        e = (prem or {}).get(b, 0.0)
        mult = 1000.0 if b in mismatch else 1.0
        up[b] = {d: (px * fx * math.exp(e) * mult, 1e6)}
        bn[b] = {d: (px, 1e5), d - timedelta(days=1): (px * (1 + 0.01 * i), 1e5),
                 d - timedelta(days=5): (px, 1e5)}
        pm[b] = {A.month_key(d)}
    return up, bn, pm


def test_day_row_fx_cancels_and_mismatch():
    d = date(2021, 6, 1)
    up, bn, pm = _panel(20, d, prem={"C00": 0.1}, mismatch=("C19",))
    r = A.day_row(d, up, bn, pm)
    assert r["n_valid"] == 20 and r["n_mismatch"] == 1 and r["n_tradable"] == 19
    assert r["split"] == "dev" and r["rho_r1"] != "" and r["n_rho1"] == 19


def test_day_row_requires_perp_and_volume():
    d = date(2025, 6, 1)
    up, bn, pm = _panel(20, d)
    pm["C00"] = set()
    up["C01"][d] = (up["C01"][d][0], 0.0)
    r = A.day_row(d, up, bn, pm)
    assert r["n_valid"] == 19 and r["n_tradable"] == 18 and r["split"] == "holdout"


def test_day_row_below_min_has_no_rho():
    d = date(2021, 6, 1)
    up, bn, pm = _panel(10, d)
    r = A.day_row(d, up, bn, pm)
    assert r["n_tradable"] == 10 and r["rho_r1"] == ""


def _daily(n_dev, n_hold, trad=20, rho=0.1, mis=0):
    rows = [{"split": "dev", "n_valid": trad, "n_mismatch": mis, "n_tradable": trad, "rho_r1": rho, "rho_r5": rho}
            for _ in range(n_dev)]
    rows += [{"split": "holdout", "n_valid": trad, "n_mismatch": mis, "n_tradable": trad, "rho_r1": rho, "rho_r5": rho}
             for _ in range(n_hold)]
    return rows


def test_gates_order():
    assert A.gates(True, 200, 10, _daily(300, 75))["verdict"] == "GO_FREEZE_PROTOCOL"
    assert A.gates(False, 0, 10, _daily(300, 75))["verdict"] == "BLOCKER_ACCESS"
    assert A.gates(True, 99, 10, _daily(300, 75))["verdict"] == "BLOCKER_ACCESS"
    assert A.gates(True, 200, 4, _daily(300, 75))["verdict"] == "BLOCKER_SURVIVORSHIP"
    assert A.gates(True, 200, 10, _daily(300, 75, mis=2))["verdict"] == "DATA_NO-GO"
    assert A.gates(True, 200, 10, _daily(299, 75))["verdict"] == "POWER_NO-GO"
    assert A.gates(True, 200, 10, _daily(300, 74))["verdict"] == "POWER_NO-GO"
    assert A.gates(True, 200, 10, _daily(300, 75, rho=-0.5))["verdict"] == "OVERLAP_NO-GO"


def test_gates_neff_counts_only_tradable_days():
    rows = _daily(300, 75) + _daily(50, 0, trad=14)
    g = A.gates(True, 200, 10, rows)
    assert g["neff_dev"] == 300 and g["neff_holdout"] == 75
