"""Offline testy USDT_TRON_FLOW_1D výkonnostního backtestu (research/usdt_tron_flow_perf/PROTOCOL.md).

Bez sítě a bez skutečných cen: jen syntetické řady. Skutečný signál 0c se jen reprodukuje (bez výnosů).
"""
import gzip
import importlib.util
import json
import math
import os
import random
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'research', 'usdt_tron_flow_perf')


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(D, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P = _load('usdt_tron_perf', 'perf.py')
R = _load('usdt_tron_perf_recount', 'recount_perf.py')
DAY = timedelta(days=1)


def _synth(seed=1, drift_true=0.0):
    rng = random.Random(seed)
    st, px, fund = {}, {}, {}
    d = P.START
    s = False
    while d <= P.END:
        s = (rng.random() < 0.5) if rng.random() < 0.7 else s
        st[d] = s
        r = rng.gauss(drift_true if s else 0.0, 0.03)
        o = 100.0
        px[d] = (o, o * (1 + r))
        fund[d] = 0.0001
        d += DAY
    return st, px, fund


def test_signal_reproduces_step0c():
    st, _ = P.signal_states()      # vyhodí INVALID_RUN při neshodě s step0c.json
    assert sum(1 for v in st.values() if v) == 617


def test_dot_day_boundary_and_finality():
    """Dot R1 bod 3/4: blok 23:29:59 UTC patří dni x, 23:30:00 už dni x+1; rozhodnutí D nečte x(D)."""
    a = P.load_0c()
    _, core = a.load_step0()
    t = int(datetime(2023, 5, 10, 23, 29, 59, tzinfo=timezone.utc).timestamp())
    assert core.day_of(t) == date(2023, 5, 10)
    assert core.day_of(t + 1) == date(2023, 5, 11)
    x = {date(2022, 1, 1) + DAY * k: float((k * 37) % 11) for k in range(800)}
    d = date(2023, 6, 1)
    s1 = core.state(x, d)
    x2 = dict(x)
    x2[d] = 1e12                       # budoucí/současný den nesmí rozhodnutí ovlivnit
    for k in range(1, 60):
        x2[d + DAY * k] = -1e12
    assert core.state(x2, d) == s1


def test_build_daily_costs_and_boundary():
    st = {P.START + DAY * k: v for k, v in enumerate([False, True, True, False, True])}
    px = {d: (100.0, 101.0) for d in st}
    rows = P.build_daily(st, px, {d: 0.0002 for d in st})[:5]
    assert [r['pos'] for r in rows] == [0, 1, 1, 0, 1]
    assert [(r['entry'], r['exit']) for r in rows[:4]] == [(0, 0), (1, 0), (0, 1), (0, 0)]
    assert math.isclose(P.net(rows[1], 1), 0.01 - 0.0002 - 0.00115)
    assert math.isclose(P.net(rows[2], 3), 0.01 - 0.0002 - 3 * 0.00115)
    assert P.net(rows[0], 2) == 0.0
    # hranice vývoj/holdout: povinný výstup a nový vstup
    st2 = {P.DEV_END: True, P.DEV_END + DAY: True}
    rows2 = {r['date']: r for r in P.build_daily(st2, {d: (1.0, 1.0) for d in st2}, {d: 0.0 for d in st2})}
    assert rows2[P.DEV_END]['exit'] == 1 and rows2[P.DEV_END + DAY]['entry'] == 1


def test_missing_price_is_flat_and_fallback():
    st = {P.START: True, P.START + DAY: True}
    rows = P.build_daily(st, {P.START + DAY: (1.0, 1.1)}, {P.START + DAY: None})
    assert rows[0]['valid'] is False and rows[0]['pos'] == 0
    assert rows[1]['entry'] == 1 and math.isclose(P.net(rows[1], 1), 0.1 - P.FUND_FALLBACK - 2 * P.SIDE_COST)


def test_funding_window_half_open():
    t0 = int(datetime(2021, 3, 5, tzinfo=timezone.utc).timestamp() * 1000)
    ev = [(t0, 1.0), (t0 + 8 * 3600_000, 0.1), (t0 + 86_400_000, 0.01), (t0 + 86_400_001, 5.0)]
    assert math.isclose(P.funding_day(ev, {'2021-03'}, date(2021, 3, 5)), 0.11)
    assert P.funding_day(ev, {'2021-02'}, date(2021, 3, 5)) is None


def test_parse_1d_and_microseconds():
    ms = int(datetime(2025, 2, 1, tzinfo=timezone.utc).timestamp() * 1000)
    txt = 'open_time,open,high,low,close\n' + f'{ms},100,110,90,105\n{ms * 1000 + 86_400_000_000},105,1,1,106\n{ms + 5},1,1,1,1\n'
    px = P.parse_1d(txt)
    assert px == {date(2025, 2, 1): (100.0, 105.0), date(2025, 2, 2): (105.0, 106.0)}


def test_ols_nw_slope_is_mean_difference():
    ind = [1, 0] * 200
    ret = [0.02 if i else 0.0 for i in ind]
    ret = [r + 0.001 * ((k * 7) % 5 - 2) for k, r in enumerate(ret)]
    _, b, tb, _ = P.ols_nw(ret, ind)
    t = [r for r, i in zip(ret, ind) if i]
    f = [r for r, i in zip(ret, ind) if not i]
    assert math.isclose(b, sum(t) / len(t) - sum(f) / len(f), rel_tol=1e-12) and tb > 10


def test_placebo_detects_signal_and_null():
    rng = random.Random(3)
    ind = [1 if rng.random() < 0.3 else 0 for _ in range(600)]
    strong = [rng.gauss(0.01 if i else 0.0, 0.01) for i in ind]
    null = [rng.gauss(0.0, 0.01) for _ in ind]
    assert P.shift_placebo(ind, strong)[1] < 0.01
    assert P.shift_placebo(ind, null)[1] > 0.01


def test_holdout_closed_when_g0_fails(tmp_path):
    st, px, fund = _synth(seed=5, drift_true=0.0)
    rows = P.build_daily(st, px, fund)
    res = P.evaluate(rows)
    assert res['gates']['G0'] is False and res['holdout_opened'] is False and 'hold' not in res['stats']
    assert res['verdict'] == 'NO-GO' and res['gates']['G6'] is None


def test_end_to_end_recount_match(tmp_path):
    st, px, fund = _synth(seed=7, drift_true=0.02)
    rows = P.build_daily(st, px, fund)
    res = P.evaluate(rows)
    assert res['holdout_opened'] is True
    P.write_daily(rows, str(tmp_path / 'daily.csv.gz'), P.END)
    json.dump(res, open(tmp_path / 'results.json', 'w'), default=str)
    assert R.main(['--outdir', str(tmp_path)]) == 0
    # manipulace jednoho výnosu ⇒ MISMATCH
    lines = gzip.open(tmp_path / 'daily.csv.gz', 'rt').read().splitlines()
    for i, ln in enumerate(lines[1:], 1):
        p = ln.split(',')
        if p[3] == '1':
            p[4] = repr(float(p[4]) + 0.001)
            lines[i] = ','.join(p)
            break
    with gzip.open(tmp_path / 'daily.csv.gz', 'wt') as f:
        f.write('\n'.join(lines) + '\n')
    assert R.main(['--outdir', str(tmp_path)]) == 1


def test_jump_months_frozen():
    assert len(P.JUMP_MONTHS) == 16 and P.N_TRIALS == 485
