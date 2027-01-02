"""Syntetické testy kroku 0 SOFR (bez sítě, bez cen)."""
import io
import json
import os
import subprocess
import sys
import zipfile
from datetime import date, timedelta
from fractions import Fraction

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'research', 'sofr_step0'))
import step0 as s0  # noqa: E402


def _csv(series, rows):
    return ('period_start_date,%s,realtime_start_date\n' % series + ''.join(f'{a},{b},{c}\n' for a, b, c in rows)).encode()


def test_parse_strict_header_and_values():
    assert s0.parse_csv(_csv('SOFR', [('2020-01-02', '1.55', '2020-01-03'), ('2020-01-03', '.', '2020-01-06'),
                                 ('2020-01-06', '', '2020-01-07')]), 'SOFR') \
        == [(date(2020, 1, 2), Fraction('1.55'), date(2020, 1, 3)), (date(2020, 1, 3), None, date(2020, 1, 6)),
            (date(2020, 1, 6), None, date(2020, 1, 7))]
    with pytest.raises(ValueError):
        s0.parse_csv(_csv('SOFR99', []), 'SOFR')
    with pytest.raises(ValueError):
        s0.parse_csv(_csv('SOFR', [('2020-01-02', '1,55', '2020-01-03')]), 'SOFR')
    with pytest.raises(ValueError):
        s0.parse_csv(_csv('SOFR', [('2020/01/02', '1.55', '2020-01-03')]), 'SOFR')


def test_extract_csv_zip_and_plain():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('obs._by_real-time_period.txt', 'x')
        z.writestr('obs.,_initial_release_only.csv', 'period_start_date,SOFR,realtime_start_date\n')
    assert s0.extract_csv(buf.getvalue())[0] == 'obs.,_initial_release_only.csv'
    assert s0.extract_csv(b'period_start_date,SOFR,realtime_start_date\n')[0] == '(plain)'
    with pytest.raises(ValueError):
        s0.extract_csv(b'<html>')


def test_vintage_parsing_and_form():
    html = ('<input type="hidden" name="form[_token]" value="abc"><select name="form[selected_vintage_dates][]">'
            '<option value="2021-01-04">a</option><option selected value="2021-01-05">b</option>'
            '<option value="2020-12-30">c</option></select>')
    v = s0.parse_vintages(html)
    assert v == ['2020-12-30', '2021-01-04', '2021-01-05']
    sel = s0.chunk_vintages(v, '2021-01-01', '2021-12-31')
    f = s0.form_fields(s0.hidden_fields(html), '2021-01-01', '2021-12-31', sel)
    assert ('form[_token]', 'abc') in f and ('form[obs_start_date]', '2020-12-25') in f
    assert [x for n, x in f if n == 'form[selected_vintage_dates][]'] == ['2021-01-04', '2021-01-05']
    with pytest.raises(ValueError):
        s0.chunk_vintages(['2021-01-%02d' % i for i in range(1, 29)] * 20, '2021-01-01', '2021-12-31')


def test_merge_takes_earliest_release_and_flags_conflict():
    a = [(date(2020, 12, 28), Fraction('1.6'), date(2020, 12, 29))]
    b = [(date(2020, 12, 28), Fraction('1.7'), date(2021, 1, 4)), (date(2020, 12, 31), Fraction(1), date(2021, 1, 4)),
         (date(2020, 12, 31), Fraction(2), date(2021, 1, 4))]
    m, d = s0.merge_rows([a, b])
    assert m[date(2020, 12, 28)] == (Fraction('1.6'), date(2020, 12, 29), False)
    assert m[date(2020, 12, 31)][2] is True and d['conflicts'] == 1


def _series(n, start=date(2019, 4, 1), p99=None, gap=None, multi=None):
    """n pracovních obs, release = obs + 1 den (pátek → pondělí)."""
    med, hi, d = {}, {}, start
    k = 0
    while k < n:
        if d.weekday() < 5:
            r = d + timedelta(days=1 if d.weekday() < 4 else 3)
            if multi and k in multi:
                r = multi[k]
            med[d] = (Fraction(150 + (k % 3), 100), r, False)
            hi[d] = (None, None, False) if gap and k in gap else \
                (Fraction(150 + (k % 3), 100) + Fraction(p99(k) if p99 else (k * k * 7919 + 13 * k) % 997, 100), r, False)
            k += 1
        d += timedelta(days=1)
    return hi, med


def test_pairs_multi_release_and_gap_break_adjacency():
    hi, med = _series(10, gap={3})
    obs = sorted(med)
    r_same = med[obs[6]][1]
    med[obs[5]] = (med[obs[5]][0], r_same, False)
    hi[obs[5]] = (hi[obs[5]][0], r_same, False)
    pairs = s0.build_pairs(hi, med)
    assert [p['reason'] for p in pairs][3] == 'missing_p99'
    assert pairs[5]['reason'] == pairs[6]['reason'] == 'multi_obs_release'
    inn = s0.innovations(pairs)
    # obs0 bez baseline; 3 chybí ⇒ 3 a 4 bez inovace; 5,6 invalid ⇒ 5,6,7 bez inovace
    assert [pairs.index(next(p for p in pairs if p['obs'] == e['obs'])) for e in inn] == [1, 2, 8, 9]


def test_clock_mismatch_and_vintage_range():
    hi, med = _series(3)
    o = sorted(med)
    med[o[1]] = (med[o[1]][0], o[1] - timedelta(days=1), False)
    hi[o[1]] = (hi[o[1]][0], o[1] - timedelta(days=1), False)
    pairs = s0.build_pairs(hi, med)
    assert pairs[1]['reason'] == 'clock_mismatch'
    hi2, med2 = _series(2, start=date(2026, 9, 29))
    assert [p['reason'] for p in s0.build_pairs(hi2, med2)] == ['', 'outside_vintage_range']


def test_weights_midrank_ties_exact():
    inn = [{'x': Fraction(i % 2), 'decision': date(2020, 1, 1)} for i in range(181)]
    s0.add_weights(inn)
    assert inn[179]['w'] is None and inn[180]['segment'] == 'dev'
    # x=0, okno 90×0, 90×1 ⇒ midrank (0+90)/360 = 1/4 ⇒ w = 3/4
    assert inn[180]['w'] == Fraction(3, 4)


def test_neff_constant_is_zero_and_iid_close_to_n():
    assert s0.neff([0.5] * 500) == 0.0
    import random
    rnd = random.Random(1)
    assert 380 < s0.neff([rnd.random() for _ in range(500)]) <= 500


def _full(n=1700, **kw):
    hi, med = _series(n, **kw)
    pairs = s0.build_pairs(hi, med)
    inn = s0.calendar_flags(pairs, s0.add_weights(s0.innovations(pairs)))
    return pairs, inn


def test_degenerate_constant_innovation_stops():
    pairs, inn = _full(700, p99=lambda k: 30)       # konstantní spread ⇒ x ≡ 0 ⇒ w ≡ 1/2
    s = s0.evaluate(pairs, inn, True)
    assert s['status'] == 'DEGENERATE_NO-GO' and s['w_distinct_dev'] == 1


def test_source_mismatch_precedes_everything():
    pairs, inn = _full(700)
    assert s0.evaluate(pairs, inn, False)['status'] == 'SOURCE_MISMATCH_STOP'


def test_pass_and_recount_match(tmp_path):
    pairs, inn = _full(1700)
    s = s0.evaluate(pairs, inn, True)
    assert s['w_days_dev'] > 0 and s['w_days_hold'] > 0 and s['pit'] == 'DATE_WITNESS_RECEIPT_UNPROVEN'
    assert s['status'] == 'STEP0_PASS_PIT_HOLD'
    s0._dump_days(str(tmp_path / 'days.csv'), pairs, inn)
    json.dump({'summary': s}, open(tmp_path / 'step0.json', 'w'), default=str)
    r = subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(s0.__file__), 'recount.py'),
                        '--outdir', str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.load(open(tmp_path / 'recount.json'))['recount'] == 'MATCH'


def test_no_price_fields_in_code():
    src = open(s0.__file__).read().lower()
    for bad in ('binance', 'btcusdt', 'close_price', 'ohlc', 'kline'):
        assert bad not in src


def test_calendar_overlap_gate():
    # spread vyskočí jen v den skoku mediánu o 20 bp (proxy politiky) ⇒ extrémní x = policy_move ⇒ OVERLAP_NO-GO
    hi, med = _series(1700, p99=lambda k: (k * k * 31 + 7 * k) % 13)
    for k, d in enumerate(sorted(med)):
        if k % 10 == 0:
            med[d] = (med[d][0] + Fraction(20, 100), med[d][1], False)
            hi[d] = (hi[d][0] + Fraction(100, 100), hi[d][1], False)
    pairs = s0.build_pairs(hi, med)
    inn = s0.calendar_flags(pairs, s0.add_weights(s0.innovations(pairs)))
    s = s0.evaluate(pairs, inn, True)
    assert s['status'] == 'OVERLAP_NO-GO' and s['extreme_dev_calendar_or_policy_share'] >= 0.5


def test_holiday_rows_do_not_break_adjacency():
    hi, med = _series(6)
    o = sorted(med)
    hi2, med2 = dict(hi), dict(med)
    d = date(2019, 4, 19)   # Velký pátek 2019 (řádek bez hodnot)
    hi2[d], med2[d] = (None, None, False), (None, None, False)
    pairs = s0.build_pairs(hi2, med2)
    assert d not in [p['obs'] for p in pairs] and len(s0.innovations(pairs)) == len(s0.innovations(s0.build_pairs(hi, med)))
    # chybí jen SOFR99 ⇒ obs zůstává a přerušuje adjacency
    hi3 = dict(hi); hi3[o[2]] = (None, None, False)
    p3 = s0.build_pairs(hi3, med)
    assert p3[2]['reason'] == 'missing_p99' and len(s0.innovations(p3)) == 5 - 2
