"""Offline testy USDT_PEG_PRESSURE_1D krok 0 (bez sítě, syntetická data, žádné výnosy)."""
import gzip
import hashlib
import json
import math
import random
import sys
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'research' / 'stable_peg_step0'))
import audit  # noqa: E402
import recount  # noqa: E402

D = timedelta(days=1)


def test_price_int_exact():
    assert audit.price_int('1.00010000') == 100010000
    assert audit.price_int('0.9998') == 99980000
    assert audit.price_int('1') == 100000000


def test_day_row_lower_median_and_csv_units():
    assert audit.day_row([3, 1, 2, 4]) == (4, 2)
    t_ms = 1577836800000            # 2020-01-01
    t_us = t_ms * 1000
    txt = f'{t_ms},1,1,1,0.99990000,5\n{t_us + 60_000_000},1,1,1,1.00000000,5\n'
    out = audit.daily_from_csv(txt)
    assert out == {date(2020, 1, 1): [99990000, 100000000]}


def test_deviation_needs_five_of_seven():
    x0 = date(2020, 1, 10)
    ys = {x0 - D * k: 100 for k in range(1, 5)}       # jen 4 dny historie
    ys[x0] = 200
    assert x0 not in audit.deviation({'P': ys})['P']
    ys[x0 - D * 6] = 100
    assert audit.deviation({'P': ys})['P'][x0] == Fraction(100)


def test_invalid_day_excluded():
    Y = audit.premium({'P': {date(2020, 1, 1): (1295, 99990000), date(2020, 1, 2): (1296, 99990000)}})
    assert Y == {'P': {date(2020, 1, 2): 10000}}


def _synthetic(seed=7):
    rnd = random.Random(seed)
    daily = {p: {} for p in ('USDCUSDT', 'BUSDUSDT')}
    d = date(2018, 12, 1)
    while d <= date(2026, 11, 30):
        for p in daily:
            if p == 'BUSDUSDT' and date(2022, 1, 1) <= d < date(2022, 6, 1):
                d_skip = True
            else:
                d_skip = False
            if not d_skip and rnd.random() > 0.02:
                daily[p][d] = (1440 if rnd.random() > 0.01 else 1000, 100000000 + rnd.randint(-30, 30) * 1000)
        d += D
    close, c, d = {}, 10000.0, date(2018, 12, 1)
    while d <= date(2026, 11, 30):
        c *= math.exp(rnd.gauss(0, 0.03))
        close[d] = c
        d += D
    return daily, close


def test_recount_matches_audit(tmp_path):
    daily, close = _synthetic()
    res = audit.analyze(daily, close)
    audit.write_daily(tmp_path / 'daily_pairs.csv.gz', daily)
    lines = '\n'.join(f'{d.isoformat()},{c!r}' for d, c in sorted(close.items())) + '\n'
    (tmp_path / 'btc_1d.csv.gz').write_bytes(gzip.compress(lines.encode(), mtime=0))
    src = {'daily_pairs_sha256': hashlib.sha256((tmp_path / 'daily_pairs.csv.gz').read_bytes()).hexdigest(),
           'btc_1d': {'sha256': hashlib.sha256((tmp_path / 'btc_1d.csv.gz').read_bytes()).hexdigest()}}
    (tmp_path / 'sources.json').write_text(json.dumps(src))
    (tmp_path / 'step0.json').write_text(json.dumps(res))
    assert recount.main(['--outdir', str(tmp_path)]) == 0
    rc = json.loads((tmp_path / 'recount.json').read_text())
    assert rc['match'] == 'MATCH' and rc['episodes'] == res['episodes'] > 0
    assert res['verdict'] in ('DATA_BLOCKED', 'POWER_NO-GO', 'NO-GO_OVERLAP', 'GO_PERF_PROTOCOL')


def test_recount_detects_tamper(tmp_path):
    daily, close = _synthetic(3)
    res = audit.analyze(daily, close)
    res['episodes'] += 1
    audit.write_daily(tmp_path / 'daily_pairs.csv.gz', daily)
    lines = '\n'.join(f'{d.isoformat()},{c!r}' for d, c in sorted(close.items())) + '\n'
    (tmp_path / 'btc_1d.csv.gz').write_bytes(gzip.compress(lines.encode(), mtime=0))
    src = {'daily_pairs_sha256': hashlib.sha256((tmp_path / 'daily_pairs.csv.gz').read_bytes()).hexdigest(),
           'btc_1d': {'sha256': hashlib.sha256((tmp_path / 'btc_1d.csv.gz').read_bytes()).hexdigest()}}
    (tmp_path / 'sources.json').write_text(json.dumps(src))
    (tmp_path / 'step0.json').write_text(json.dumps(res))
    assert recount.main(['--outdir', str(tmp_path)]) == 1


def test_gate_order():
    base = {'coverage': 0.95, 'n_rho': 1000, 'zero_share': 0.0, 'main_p80': {'valid': 1000},
            'episodes': 400, 'ep_hold': 80, 'rho_r1': 0.1, 'rho_r7': -0.2}
    assert audit.gate(base) == 'GO_PERF_PROTOCOL'
    assert audit.gate({**base, 'rho_r7': -0.5}) == 'NO-GO_OVERLAP'
    assert audit.gate({**base, 'ep_hold': 74, 'rho_r7': -0.9}) == 'POWER_NO-GO'
    assert audit.gate({**base, 'zero_share': 0.2, 'episodes': 1}) == 'DATA_BLOCKED'
    assert audit.gate({**base, 'coverage': 0.89}) == 'DATA_BLOCKED'
