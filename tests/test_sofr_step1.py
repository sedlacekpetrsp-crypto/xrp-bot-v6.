"""Syntetické testy kroku 1 SOFR (bez sítě, bez skutečných cen). Signál = zmrazená raw CSV kroku 0 (jen sazby)."""
import csv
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


def test_parse_1h_us_and_exec_mark_never_before_0600():
    d = date(2025, 3, 1)
    text = '\n'.join([f'{_ms(d, 5) * 1000},100,1,1,1', f'{_ms(d, 7) * 1000},107,1,1,1', 'open_time,open'])
    bars = bt.parse_1h(text)
    assert bars == {_ms(d, 5): 100.0, _ms(d, 7): 107.0}
    assert bt.exec_mark(bars, d) == (107.0, _ms(d, 7), True)   # 06:00 chybí ⇒ první po 06:00 (čas v knize)
    bars[_ms(d, 6)] = 106.0
    assert bt.exec_mark(bars, d) == (106.0, _ms(d, 6), False)
    assert bt.exec_mark({_ms(d, 5): 1.0}, d) is None
    with pytest.raises(ValueError):
        bt.parse_1h(f'{_ms(d, 6)},1,1,1,1\n{_ms(d, 6)},2,1,1,1')


def _days(ts, seg='lad', d0=date(2021, 1, 1)):
    return [{'D': d0 + timedelta(days=i), 'dec': d0, 'seg': seg, 'stale': False,
             't': {'primary': t, 'rate_change': t, 'calendar': t}} for i, t in enumerate(ts)]


def _px(prices, d0=date(2021, 1, 1)):
    return {d0 + timedelta(days=i): (p, _ms(d0 + timedelta(days=i), 6), False) for i, p in enumerate(prices)}


def test_simulate_drift_turnover_costs():
    days = _days([0.5, 0.5, 0.0])
    r = bt.simulate(days, _px([100.0, 110.0, 99.0, 99.0]), 'primary', k=2)
    c = bt.SIDE_COST * 2
    assert r[0]['turn'] == pytest.approx(0.5) and r[0]['gross'] == pytest.approx(0.05)
    assert r[0]['net'] == pytest.approx((1 - 0.5 * c) * 1.05 - 1)
    drift = 0.5 * 1.1 / 1.05
    assert r[1]['drift_in'] == pytest.approx(drift) and r[1]['turn'] == pytest.approx(abs(0.5 - drift))
    assert r[1]['gross'] == pytest.approx(0.5 * (99 / 110 - 1))
    assert r[2]['gross'] == 0.0 and r[2]['turn'] == pytest.approx(r[2]['drift_in'])


def test_missing_mark_never_skipped_or_zeroed():
    """Dot R1 BLOCKER 2: D1 t=1 p=100, D2 t=0 p=120, D3 bez značky, D4 p=60 ⇒ žádný P/L ani skip, fáze INCONCLUSIVE."""
    days = _days([1.0, 0.0, 0.0])
    px = _px([100.0, 120.0, None, 60.0])
    del px[date(2021, 1, 3)]
    with pytest.raises(KeyError):
        bt.simulate(days, px, 'primary')
    bars = {ts: p for p, ts, _ in px.values()}
    _, missing = bt.build_px(bars, days)
    assert missing == ['2021-01-03']


def test_exposure_matched_tv_zero_for_constant_target():
    days = _days([0.5] * 40)
    px = _px([100 * (1.01 if i % 2 else 0.99) ** i for i in range(41)])
    sim = bt.run_all(days, px)
    ev = bt.seg_eval(sim, days, 'lad', px)
    assert ev['primary']['wbar'] == 0.5
    assert abs(ev['primary']['tv_gross_mean']) < 1e-15
    # jediný rozdíl = otevření strategie z hotovosti (exposure-matched startuje z w̄)
    assert ev['primary']['x1']['tv_net_mean'] == pytest.approx(-0.5 * bt.SIDE_COST / 40, rel=1e-2)


def test_hac_alpha_reference_fixture_dot_r1():
    """Dot R1 BLOCKER 1: x=10+i, y=−0,10+0,80x+[1,−1,0,2,−2][i%5]; nezávislý HAC sandwich α 0,251879699248,
    t 0,636503589 (staré NW z y−bx dávalo 1,97 ⇒ falešný průchod 1,65)."""
    from research.sofr_step1 import recount as rc
    x = [10 + i for i in range(20)]
    y = [-0.10 + 0.80 * v + [1, -1, 0, 2, -2][i % 5] for i, v in enumerate(x)]
    for f in (bt.ols_alpha, rc.hac_alpha):
        a, t = f(y, x)
        assert a == pytest.approx(0.251879699248, abs=1e-9)
        assert t == pytest.approx(0.636503589, abs=1e-6)
    assert bt.ols_alpha([1.0, 2.0, 3.0], [5.0, 5.0, 5.0]) == (0.0, 0.0)   # degenerace ⇒ fail-closed
    assert rc.hac_alpha([1.0, 2.0, 3.0], [5.0, 5.0, 5.0]) == (0.0, 0.0)


def test_stats_helpers():
    assert bt.newey_west_t([1.0] * 10) == 0.0
    assert bt.max_dd([0.1, -0.5, 0.2]) == pytest.approx(0.5)
    assert 0 <= bt.dsr([0.01, -0.005, 0.002, 0.003] * 50) <= 1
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
    later = {k: True for k in bt.LATER_KEYS + bt.G9_KEYS}
    assert bt.verdict(g1, g0, g0r, later) == 'GO_FORWARD_PAPER_ONLY'
    assert bt.verdict(g1, g0, g0r, {**later, 'G8_ok': False}) == 'NO-GO'
    assert bt.verdict(g1, g0, g0r, {**later, 'G9_hold_net_cum_log_x2_pos': False}) == 'OVERLAY_ONLY_NOT_PROFIT'


class FakeVision:
    """Syntetická procházka BTC 1h (deterministická), zip + .CHECKSUM; eviduje stažené měsíce. drop = {(den, hodina)}."""

    def __init__(self, bad=None, drop=None):
        self.months, self.bad, self.drop = [], bad or set(), drop or set()

    def __call__(self, url):
        ym = url.split('BTCUSDT-1h-')[1][:7]
        y, m = int(ym[:4]), int(ym[5:])
        d, lines, p = date(y, m, 1), [], 30000.0 + 100 * m
        while d.month == m:
            for h in range(24):
                p *= 1 + 0.004 * math.sin(d.toordinal() * 7 + h)
                if (d, h) in self.drop:
                    continue
                t = _ms(d, h) * (1000 if y >= 2025 else 1)
                lines.append(f'{t},{p:.2f},{p:.2f},{p:.2f},{p:.2f},1,0,1,1,0,0,0')
            d += timedelta(days=1)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr(zipfile.ZipInfo(f'BTCUSDT-1h-{ym}.csv', (2020, 1, 1, 0, 0, 0)), '\n'.join(lines))  # deterministické bajty
        blob = buf.getvalue()
        if url.endswith('.CHECKSUM'):
            sha = 'bad' if ym in self.bad else hashlib.sha256(blob).hexdigest()
            return 200, f'{sha}  BTCUSDT-1h-{ym}.zip\n'.encode()
        self.months.append(ym)
        return 200, blob


def _rc():
    from research.sofr_step1 import recount as rc
    return rc


def test_run_phase1_only_when_g0_fails_and_recount_matches(tmp_path):
    fv = FakeVision(drop={(date(2021, 3, 10), 6)})
    res = bt.run(str(tmp_path), getter=fv)
    assert res['status'] in ('NO-GO', 'INCONCLUSIVE') and res['G0'] is not None
    assert max(fv.months) == '2023-01' and len(fv.months) == len(set(fv.months))   # val/hold nestaženy
    assert res['later'] is None and set(res['segments_eval']) == {'lad'}
    assert _rc().recount(str(tmp_path)) == 0
    assert json.load(open(tmp_path / 'recount.json'))['match']
    with gzip.open(tmp_path / 'trades.csv.gz', 'rt') as f:
        rows = list(f)[1:]
    assert max(line.split(',')[2] for line in rows) < '2023-01-01'
    forced = [line for line in rows if line.split(',')[2] == '2021-03-10' and line.startswith('primary,1,')]
    assert forced and forced[0].split(',')[8] == 'True' and forced[0].split(',')[6] == str(_ms(date(2021, 3, 10), 7))


def test_recount_detects_tampered_gate_and_ledger(tmp_path):
    bt.run(str(tmp_path), getter=FakeVision())
    rj = tmp_path / 'results.json'
    orig = rj.read_text()
    res = json.loads(orig)
    res['G0']['tv_gross_mean'] += 1e-6
    rj.write_text(json.dumps(res))
    assert _rc().recount(str(tmp_path)) == 1
    rj.write_text(orig)
    res['G0R']['G0R_alpha_ok_calendar'] = not json.loads(orig)['G0R']['G0R_alpha_ok_calendar']
    rj.write_text(json.dumps({**json.loads(orig), 'G0R': res['G0R']}))
    assert _rc().recount(str(tmp_path)) == 1
    rj.write_text(orig)
    tp = tmp_path / 'trades.csv.gz'
    with gzip.open(tp, 'rt') as f:
        lines = f.read().splitlines()
    parts = lines[5].split(',')
    parts[-1] = repr(float(parts[-1]) + 1e-6)
    lines[5] = ','.join(parts)
    with gzip.open(tp, 'wt') as f:
        f.write('\n'.join(lines) + '\n')
    assert _rc().recount(str(tmp_path)) == 1


def test_run_missing_mark_inconclusive_without_measurement(tmp_path):
    d = date(2021, 3, 10)
    res = bt.run(str(tmp_path), getter=FakeVision(drop={(d, h) for h in range(6, 24)}))
    assert res['status'] == 'INCONCLUSIVE' and res['missing_marks'] == ['2021-03-10']
    assert res['G0'] is None and res['segments_eval'] == {} and not (tmp_path / 'trades.csv.gz').exists()
    assert _rc().recount(str(tmp_path)) == 0


def test_run_checksum_mismatch_inconclusive(tmp_path):
    res = bt.run(str(tmp_path), getter=FakeVision(bad={'2021-06'}))
    assert res['status'] == 'INCONCLUSIVE' and not res['G1']['checksum_all'] and res['G0'] is None


def test_phase2_runs_once_per_month_and_is_consistent(tmp_path, monkeypatch):
    real = bt.verdict
    monkeypatch.setattr(bt, 'verdict', lambda g1, g0, g0r, later: 'PHASE2_PENDING' if later is None
                        else real(g1, g0, g0r, later))
    fv = FakeVision()
    res = bt.run(str(tmp_path), getter=fv)
    assert max(fv.months) == '2026-10' and len(fv.months) == len(set(fv.months))
    assert set(res['segments_eval']) == {'lad', 'val', 'hold'} and res['G1']['phase_consistent']
    assert set(res['later']['G8_boot_p']) == {'5', '10', '20'}
    assert _rc().recount(str(tmp_path)) == 0


def _ledger_edit(tmp_path, fn):
    tp = tmp_path / 'trades.csv.gz'
    with gzip.open(tp, 'rt') as f:
        rows = list(csv.reader(f))
    rows = fn(rows)
    with gzip.open(tp, 'wt', newline='') as f:
        csv.writer(f).writerows(rows)


@pytest.mark.parametrize('case', ['nan_cost', 'scaled_marks', 'dropped_row', 'ts_30s', 'dup_day'])
def test_recount_r3_integrity_fixtures_fail(tmp_path, case):
    """Dot R2 (8310825324): (a) cost=nan v primary×2, (b) značky ×2 v rate_change×3 (stejné R), (c) vynechaný poslední
    řádek calendar×2, (d) čas 06:00:30 — plný recount musí FAIL; navíc duplicitní den v days.csv."""
    bt.run(str(tmp_path), getter=FakeVision())
    assert _rc().recount(str(tmp_path)) == 0
    H = bt.LEDGER_COLS
    if case == 'nan_cost':
        def fn(rows):
            i = next(i for i, r in enumerate(rows) if r[:2] == ['primary', '2'])
            rows[i][H.index('cost')] = 'nan'
            return rows
        _ledger_edit(tmp_path, fn)
    elif case == 'scaled_marks':
        def fn(rows):
            for r in rows[1:]:
                if r[:2] == ['rate_change', '3']:
                    r[H.index('p0')] = repr(float(r[H.index('p0')]) * 2)
                    r[H.index('p1')] = repr(float(r[H.index('p1')]) * 2)
            return rows
        _ledger_edit(tmp_path, fn)
    elif case == 'dropped_row':
        def fn(rows):
            i = max(i for i, r in enumerate(rows) if r[:2] == ['calendar', '2'])
            return rows[:i] + rows[i + 1:]
        _ledger_edit(tmp_path, fn)
    elif case == 'ts_30s':
        mp = tmp_path / 'marks.csv'
        rows = list(csv.reader(open(mp)))
        rows[3][1] = str(int(rows[3][1]) + 30_000)
        with open(mp, 'w', newline='') as f:
            csv.writer(f).writerows(rows)
        def fn(rows2):
            for r in rows2[1:]:
                if r[H.index('D')] == rows[3][0]:
                    r[H.index('ts0')] = rows[3][1]
            return rows2
        _ledger_edit(tmp_path, fn)
    else:
        dp = tmp_path / 'days.csv'
        lines = dp.read_text().splitlines()
        dp.write_text('\n'.join(lines[:10] + [lines[9]] + lines[10:]) + '\n')
    assert _rc().recount(str(tmp_path)) == 1
    assert not json.load(open(tmp_path / 'recount.json'))['match']


def test_recount_sources_manifest_and_verify_sources(tmp_path):
    fv = FakeVision()
    bt.run(str(tmp_path), getter=fv)
    assert _rc().verify_sources(str(tmp_path), getter=FakeVision()) == 0
    assert json.load(open(tmp_path / 'source_recount.json'))['marks_checked'] > 1000
    rj = tmp_path / 'results.json'
    res = json.loads(rj.read_text())
    res['sources'] = res['sources'][:-1]          # chybí měsíc v manifestu
    rj.write_text(json.dumps(res))
    assert _rc().recount(str(tmp_path)) == 1
    mp = tmp_path / 'marks.csv'
    rows = list(csv.reader(open(mp)))
    rows[5][2] = repr(float(rows[5][2]) * 1.01)
    with open(mp, 'w', newline='') as f:
        csv.writer(f).writerows(rows)
    assert _rc().verify_sources(str(tmp_path), getter=FakeVision()) == 1
