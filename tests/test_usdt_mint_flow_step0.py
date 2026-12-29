"""Syntetické testy kroku 0 USDT_MINT_FLOW_1D (bez sítě, bez reálných dat, bez výnosů)."""
import math
import random
from datetime import date, datetime, timedelta, timezone

import numpy as np

from research.usdt_mint_flow_step0 import audit as T

DAY = timedelta(days=1)


def _ts(d):
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def test_parse_supply_filters_invalid():
    d = date(2024, 1, 1)
    p = [{'date': str(_ts(d)), 'totalCirculating': {'peggedUSD': 1e9}},
         {'date': _ts(d + DAY), 'totalCirculating': {'peggedUSD': None}},
         {'date': _ts(d + 2 * DAY), 'totalCirculating': {}},
         {'date': _ts(d + 3 * DAY), 'totalCirculating': {'peggedUSD': -5}},
         {'date': _ts(d + 4 * DAY), 'totalCirculating': {'peggedUSD': True}}]
    assert T.parse_supply(p) == {d: 1e9}


def test_parse_1d_ms_and_us():
    t = "open_time,o,h,l,c\n1735689600000,1,3,0.5,2.5,1\n1735776000000000,1,4,2,3,1\n"
    assert T.parse_1d(t) == {date(2025, 1, 1): 2.5, date(2025, 1, 2): 3.0}


def test_growth_and_zero():
    d = date(2024, 1, 1)
    g, z = T.growth({d: 100.0, d + DAY: 110.0, d + 2 * DAY: 110.0, d + 4 * DAY: 120.0})
    assert abs(g[d + DAY] - 0.1) < 1e-15 and g[d + 2 * DAY] == 0.0 and d + 4 * DAY not in g
    assert z == {d + 2 * DAY}


def test_pct_linear_matches_numpy():
    rng = random.Random(1)
    for n in (1, 2, 7, 300, 365):
        v = [rng.gauss(0, 1) for _ in range(n)]
        for q in (0, 50, 70, 80, 90, 100):
            assert abs(T.pct_linear(v, q) - float(np.percentile(v, q))) < 1e-12


def test_state_uses_only_past_and_requires_history():
    d0 = date(2023, 1, 1)
    g = {d0 + DAY * i: 0.001 for i in range(400)}
    d = d0 + DAY * 380
    g[d - DAY] = 0.01                       # g(D−1) vysoké ⇒ TRUE
    assert T.state(g, d) is True
    g[d] = 99.0                             # budoucí hodnota (den D) nesmí ovlivnit stav D
    assert T.state(g, d) is True
    g[d - DAY] = -0.01                      # záporná emise nikdy TRUE
    assert T.state(g, d) is False
    assert T.state(g, d0 + DAY * 100) is None   # < 300 platných v historii
    del g[d - DAY]
    assert T.state(g, d) is None


def test_count_episodes_unknown_does_not_reset():
    d0 = date(2023, 1, 1)
    g = {d0 + DAY * i: 0.0001 * ((i * 7919) % 13) for i in range(420)}
    first = d0 + DAY * 370
    # vynutit TRUE, UNKNOWN, TRUE: epizoda jen jednou
    g[first - DAY] = 1.0
    g.pop(first, None)                      # stav first+1 dne UNKNOWN
    g[first + DAY] = 1.0
    c = T.count(g, 80.0, first, first + 2 * DAY)
    assert c['true'] == 2 and c['valid'] == 2 and c['episodes'] == 0   # první platný den není epizoda


def test_spearman_ties_matches_numpy_impl():
    rng = random.Random(3)
    a = [rng.choice([0.0, 1.0, 2.0, 3.5]) for _ in range(200)]
    b = [x + rng.gauss(0, 1) for x in a]
    assert abs(T.spearman(a, b) - T._numpy_spearman(a, b)) < 1e-12
    assert abs(T.spearman([1, 2, 3], [3, 2, 1]) + 1) < 1e-12


def test_gate_order():
    base = {'coverage': 0.99, 'zero_share': 0.01, 'n_eff': 400, 'n_holdout': 100, 'rho_r1': 0.1, 'rho_r7': -0.2}
    assert T.gate(base) == 'GO_STEP0B'
    assert T.gate({**base, 'coverage': 0.5}) == 'DATA_BLOCKED'
    assert T.gate({**base, 'zero_share': 0.2}) == 'DATA_BLOCKED'
    assert T.gate({**base, 'n_holdout': 74}) == 'POWER_NO-GO'
    assert T.gate({**base, 'n_eff': 299}) == 'POWER_NO-GO'
    assert T.gate({**base, 'rho_r7': 0.5}) == 'NO-GO_OVERLAP'
    assert T.gate({**base, 'rho_r1': float('nan')}) == 'NO-GO_OVERLAP'


def test_analyze_synthetic_end_to_end_and_recount_equivalence():
    rng = random.Random(7)
    d, s, supply, close, c = date(2018, 12, 1), 4e9, {}, {}, 4000.0
    while d <= T.END:
        s *= 1 + max(-0.002, rng.gauss(0.0008, 0.002))
        c *= math.exp(rng.gauss(0, 0.03))
        supply[d], close[d] = s, c
        d += DAY
    a = T.analyze(supply, close)
    b = T.analyze(supply, close, spear=T._numpy_spearman)
    assert a['n_eff'] == b['n_eff'] and abs(a['rho_r1'] - b['rho_r1']) < 1e-9
    assert a['coverage'] > 0.99 and a['n_holdout'] > 75 and abs(a['rho_r1']) < 0.2
    assert a['verdict'] == 'GO_STEP0B'
    # nezávislost na budoucích cenách: změna close po END nic nemění
    close2 = dict(close)
    close2[T.END + DAY] = 1.0
    assert T.analyze(supply, close2)['rho_r7'] == a['rho_r7']
