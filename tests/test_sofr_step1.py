"""Syntetické testy kroku 1 SOFR (bez sítě, bez skutečných cen). Signál = zmrazená raw CSV kroku 0 (jen sazby)."""
import gzip
import hashlib
import io
import json
import math
import os
import sys
import zipfile
from datetime import date, timedelta
from fractions import Fraction

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from research.sofr_step1 import bt  # noqa: E402


def _dec(*rows):
    return [(date.fromisoformat(a), b, c) for a, b, c in rows]


def test_signal_reproduces_step0_counts():
    inn = bt.signal()
    assert len(inn) == 1866
    dec = bt.decisions(inn)
    assert len(dec) == 1866 - 180
    assert dec[0][0] == date(2019, 12, 24) and dec[-1][0] == date(2026, 10, 1)
    assert sum(d < bt.CUT for d, _, _ in dec) == 1217 and sum(d >= bt.CUT for d, _, _ in dec) == 469
    assert all(0 <= w <= 1 and 0 <= wr <= 1 for _, w, wr in dec)


def test_source_mismatch_raises(tmp_path):
    for f in os.listdir(bt.RAW_DIR):
        (tmp_path / f).write_bytes(open(os.path.join(bt.RAW_DIR, f), 'rb').read())
    (tmp_path / 'SOFR_2021.csv').write_bytes(b'period_start_date,SOFR,realtime_start_date\n')
    with pytest.raises(ValueError):
        bt.load_raw(str(tmp_path))


def test_rate_change_weights_midrank_and_warmup():
    inn = [{'dmed_bps': v} for v in [0] * 180 + [5, 0, -5]]
    bt.rate_change_weights(inn)
    assert inn[179]['w_rc'] is None
    assert inn[180]['w_rc'] == 0                      # větší než všech 180 nul ⇒ 1 − 180/180
    assert inn[181]['w_rc'] == 1 - Fraction(179, 360)  # okno 179 nul + 5; x=0: lt 0, le 179 ⇒ midrank 179/2
    assert float(inn[182]['w_rc']) == 1.0             # menší než vše ⇒ 1


def test_plan_days_hold_stale_and_purge():
    dec = _dec(('2022-12-28', 0.2, 0.4), ('2022-12-30', 0.6, 0.3), ('2023-01-04', 0.9, 0.1),
               ('2023-01-12', 0.5, 0.5))
    days = bt.plan_days(dec, end=date(2023, 1, 13))
    by = {d['D']: d for d in days}
    assert by[date(2022, 12, 29)]['t']['primary'] == 0.2 and by[date(2022, 12, 29)]['seg'] == 'lad'
    assert by[date(2022, 12, 31)]['t']['primary'] == 0.6
    # 2023-01-01..03 řídí ladicí rozhodnutí 12-30 ⇒ purge; 01-03 = 4 dny ⇒ ještě ne stale
    assert [by[date(2023, 1, i)]['seg'] for i in (1, 2, 3)] == ['purge'] * 3
    assert not by[date(2023, 1, 3)]['stale']
    # 01-04 rozhodnutí; 01-09 = 5 dní ⇒ stale ⇒ hotovost (kalendář se nemění)
    assert by[date(2023, 1, 8)]['t']['primary'] == 0.9 and not by[date(2023, 1, 8)]['stale']
    assert by[date(2023, 1, 9)]['stale'] and by[date(2023, 1, 9)]['t']['primary'] == 0.0
    assert by[date(2023, 1, 9)]['t']['rate_change'] == 0.0 and by[date(2023, 1, 9)]['seg'] == 'val'
    assert by[date(2023, 1, 12)]['t']['primary'] == 0.5 and not by[date(2023, 1, 12)]['stale']
    assert len(days) == (date(2023, 1, 13) - date(2022, 12, 28)).days + 1


def test_period_end_window_precomputed_calendar():
    assert bt.period_end_window(date(2023, 1, 31)) and bt.period_end_window(date(2023, 1, 30))
    assert not bt.period_end_window(date(2023, 1, 29))
    assert bt.period_end_window(date(2023, 2, 1)) and bt.period_end_window(date(2023, 2, 2))
    assert not bt.period_end_window(date(2023, 2, 3))
    assert bt.period_end_window(date(2023, 3, 28)) and not bt.period_end_window(date(2023, 3, 27))  # čtvrtletí 4 dny
    assert bt.period_end_window(date(2024, 2, 29)) and bt.period_end_window(date(2024, 2, 28))


def _ms(d, h):
    return ((d - date(1970, 1, 1)).days * 86400 + h * 3600) * 1000


def test_parse_1h_us_and_exec_price_never_before_0600():
    d = date(2025, 3, 1)
    text = '\n'.join([f'{_ms(d, 5) * 1000},100,1,1,1', f'{_ms(d, 7) * 1000},107,1,1,1', 'open_time,open'])
    bars = bt.parse_1h(text)
    assert bars == {_ms(d, 5): 100.0, _ms(d, 7): 107.0}
    assert bt.exec_price(bars, d) == (107.0, True)        # 06:00 chybí ⇒ první po 06:00, nikdy 05:00
    bars[_ms(d, 6)] = 106.0
    assert bt.exec_price(bars, d) == (106.0, False)
    assert bt.exec_price({_ms(d, 5): 1.0}, d) == (None, False)


def _days(ts, seg='lad', d0=date(2021, 1, 1)):
    return [{'D': d0 + timedelta(days=i), 'dec': d0, 'seg': seg, 'stale': False,
             't': {'primary': t, 'rate_change': t, 'calendar': t}} for i, t in enumerate(ts)]


def test_simulate_drift_turnover_costs():
    days = _days([0.5, 0.5, 0.0])
    px = {date(2021, 1, 1): 100.0, date(2021, 1, 2): 110.0, date(2021, 1, 3): 99.0, date(2021, 1, 4): 99.0}
    r = bt.simulate(days, px, 'primary', k=2)
    c = bt.SIDE_COST * 2
    assert r[0]['turn'] == pytest.approx(0.5) and r[0]['gross'] == pytest.approx(0.05)
    assert r[0]['net'] == pytest.approx((1 - 0.5 * c) * 1.05 - 1)
    drift = 0.5 * 1.1 / 1.05
    assert r[1]['drift_in'] == pytest.approx(drift) and r[1]['turn'] == pytest.approx(abs(0.5 - drift))
    assert r[1]['gross'] == pytest.approx(0.5 * (99 / 110 - 1))
    assert r[2]['gross'] == 0.0 and r[2]['turn'] == pytest.approx(r[2]['drift_in'])


def test_simulate_noprice_keeps_weight_without_pl():
    days = _days([1.0, 0.0, 0.0])
    px = {date(2021, 1, 1): 100.0, date(2021, 1, 2): 120.0, date(2021, 1, 4): 120.0}
    r = bt.simulate(days, px, 'primary')
    assert r[1]['noprice'] and r[1]['net'] == 0.0 and r[1]['turn'] == 0.0
    assert r[2]['noprice']   # chybí cena 01-03 ⇒ i den 01-03 bez P/L


def test_exposure_matched_tv_zero_for_constant_target():
    ts = [0.5] * 40
    days = _days(ts)
    px = {date(2021, 1, 1) + timedelta(days=i): 100 * (1.01 if i % 2 else 0.99) ** i for i in range(41)}
    sim = bt.run_all(days, px)
    ev = bt.seg_eval(sim, days, 'lad')
    assert ev['primary']['wbar'] == 0.5
    assert abs(ev['primary']['tv_gross_mean']) < 1e-15
    # jediný rozdíl = otevření strategie z hotovosti (exposure-matched startuje z w̄)
    assert ev['primary']['x1']['tv_net_mean'] == pytest.approx(-0.5 * bt.SIDE_COST / 40, rel=1e-2)


def test_stats_helpers():
    assert bt.newey_west_t([1.0] * 10) == 0.0
    assert bt.max_dd([0.1, -0.5, 0.2]) == pytest.approx(0.5)
    assert 0 <= bt.dsr([0.01, -0.005, 0.002, 0.003] * 50) <= 1
    a, t = bt.ols_alpha([2 + 0.5 * x for x in range(10)], list(range(10)))
    assert a == pytest.approx(2.0)
    p1 = bt.block_boot_p([0.01, -0.002] * 100, 5)
    assert p1 == bt.block_boot_p([0.01, -0.002] * 100, 5) and p1 <= 0.05
    assert bt.block_boot_p([0.001, -0.001] * 100, 10) > 0.05


def test_verdict_order():
    g1 = {'a': True}
    g0 = {'G0_edge_ge_3cost': True, 'G0_edge_pos': True, 'G0_nw_t_ge_2': True}
    g0r = {f'G0R_{x}_{b}': True for x in ('net1_gt', 'alpha_ok') for b in ('rate_change', 'calendar')}
    assert bt.verdict({'a': False}, g0, g0r, None) == 'INCONCLUSIVE'
    assert bt.verdict(g1, {**g0, 'G0_nw_t_ge_2': False}, g0r, None) == 'NO-GO'
    assert bt.verdict(g1, g0, {**g0r, 'G0R_alpha_ok_calendar': False}, None) == 'NO-GO'
    assert bt.verdict(g1, g0, g0r, None) == 'PHASE2_PENDING'
    later = {k: True for k in bt.LATER_KEYS}
    assert bt.verdict(g1, g0, g0r, later) == 'GO_FORWARD_PAPER_ONLY'
    assert bt.verdict(g1, g0, g0r, {**later, 'G8_ok': False}) == 'NO-GO'


class FakeVision:
    """Syntetická náhodná procházka BTC 1h (deterministická), zip + .CHECKSUM; eviduje stažené měsíce."""

    def __init__(self, bad=None):
        self.months, self.bad = [], bad or set()

    def __call__(self, url):
        ym = url.split('BTCUSDT-1h-')[1][:7]
        y, m = int(ym[:4]), int(ym[5:])
        d, lines, p = date(y, m, 1), [], 30000.0 + 100 * m
        while d.month == m:
            for h in range(24):
                p *= 1 + 0.004 * math.sin(d.toordinal() * 7 + h)
                t = _ms(d, h) * (1000 if y >= 2025 else 1)
                lines.append(f'{t},{p:.2f},{p:.2f},{p:.2f},{p:.2f},1,0,1,1,0,0,0')
            d += timedelta(days=1)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr(f'BTCUSDT-1h-{ym}.csv', '\n'.join(lines))
        blob = buf.getvalue()
        if url.endswith('.CHECKSUM'):
            sha = 'bad' if ym in self.bad else hashlib.sha256(blob).hexdigest()
            return 200, f'{sha}  BTCUSDT-1h-{ym}.zip\n'.encode()
        self.months.append(ym)
        return 200, blob


def test_run_phase1_only_when_g0_fails_and_recount_matches(tmp_path):
    fv = FakeVision()
    res = bt.run(str(tmp_path), getter=fv)
    assert res['status'] in ('NO-GO', 'INCONCLUSIVE')
    assert max(fv.months) == '2023-01'             # ceny validace/holdoutu nestaženy
    assert res['later'] is None and set(res['segments_eval']) == {'lad'}
    assert bt.recount(str(tmp_path)) == 0
    assert json.load(open(tmp_path / 'recount.json'))['match']
    with gzip.open(tmp_path / 'trades.csv.gz', 'rt') as f:
        assert max(line.split(',')[2] for line in list(f)[1:]) < '2023-01-01'


def test_run_checksum_mismatch_inconclusive(tmp_path):
    res = bt.run(str(tmp_path), getter=FakeVision(bad={'2021-06'}))
    assert res['status'] == 'INCONCLUSIVE' and not res['G1']['checksum_all']


def test_phase2_runs_when_gates_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(bt, 'verdict', lambda g1, g0, g0r, later: 'PHASE2_PENDING' if later is None else 'X')
    fv = FakeVision()
    res = bt.run(str(tmp_path), getter=fv)
    assert res['status'] == 'X' and max(fv.months) == '2026-10'
    assert set(res['segments_eval']) == {'lad', 'val', 'hold'}
    assert set(res['later']['G8_boot_p']) == {'5', '10', '20'}
    assert bt.recount(str(tmp_path)) == 0
