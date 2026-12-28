import hashlib
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'research' / 'funding_prospective_gate'))
import gate  # noqa: E402

H = 3_600_000
M = gate.MARGIN_MS
I = 'MMT-USDT-SWAP'


_ids = itertools.count()


def rd(t, recs, sha=None, fid=None, sd=None, raw=None):
    if raw is None:
        raw = json.dumps(dict(code='0', msg='', data=[dict(instId=I, fundingTime=str(ft), realizedRate=r)
                                                    for ft, r in recs])).encode()
    return dict(fetch_id=fid or f'f{next(_ids)}', retrieved_at_ms=t, server_date_ms=t if sd is None else sd,
                http_status=200, raw=raw, sha256=hashlib.sha256(raw).hexdigest() if sha is None else sha)


def ev(usd, basis='MARK_PIT', mark_ts=0):
    return dict(usd=usd, basis=basis, instId=I, mark_ts=mark_ts)


BASE = [(0, '0.0001'), (8 * H, '0.0002'), (16 * H, '-0.0003'), (24 * H, '0.0001')]
TA, TB = 30 * H, 30 * H + gate.MIN_SEPARATION_MS


def pos(a, b, side=1, notional=None):
    return dict(instId=I, side=side, filled_at=a, closed_at=b, notional=notional)


def test_zero_when_bracketed_no_hit():
    r = gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, BASE))
    assert r['status'] == 'FUNDING_COMPLETE_ZERO' and r['reserve_usd'] == 0.0 and r['bracket_complete']


def test_hit_without_bracket_is_unknown_not_complete():   # Dot MINOR audit.py:53-61
    r = gate.evaluate(pos(23 * H, 25 * H), rd(TA, BASE), rd(TB, BASE))
    assert r['hit_count'] == 1 and not r['bracket_complete'] and r['status'] == 'UNKNOWN(NOT_BRACKETED)'


def test_invalid_rate_none_nan_rejected():                 # Dot MINOR audit.py:64-71
    for bad in (None, 'nan', 'inf', ''):
        recs = BASE[:1] + [(8 * H, bad)] + BASE[2:]
        assert gate.evaluate(pos(H, 2 * H), rd(TA, recs), rd(TB, BASE))['status'] == 'UNKNOWN(INVALID_RECORD)'


def test_adverse_only_reserve_long_short():
    n = {8 * H: ev(1000.0, mark_ts=8 * H), 16 * H: ev(1000.0, mark_ts=16 * H)}
    long_ = gate.evaluate(pos(7 * H, 17 * H, 1, n), rd(TA, BASE), rd(TB, BASE))
    short = gate.evaluate(pos(7 * H, 17 * H, -1, n), rd(TA, BASE), rd(TB, BASE))
    assert long_['status'] == short['status'] == 'FUNDING_RESERVE_SCENARIO'
    assert abs(long_['reserve_usd'] - 0.2) < 1e-12      # pays +0.0002, credit -0.0003 ignored
    assert abs(short['reserve_usd'] - 0.3) < 1e-12


def test_missing_notional_unknown():
    r = gate.evaluate(pos(7 * H, 9 * H, 1, {}), rd(TA, BASE), rd(TB, BASE))
    assert r['status'] == 'UNKNOWN(NO_NOTIONAL)' and r['hit_count'] == 1


def test_margin_edges_inclusive():
    assert gate.evaluate(pos(8 * H + M, 9 * H, 1, {8 * H: ev(1.0)}), rd(TA, BASE), rd(TB, BASE))['hit_count'] == 1
    assert gate.evaluate(pos(8 * H + M + 1, 9 * H), rd(TA, BASE), rd(TB, BASE))['hit_count'] == 0


def test_source_mismatch_and_disappearance():
    changed = [(0, '0.0001'), (8 * H, '0.0009')] + BASE[2:]
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, changed))['status'] == 'UNKNOWN(UNSTABLE_IN_RANGE)'
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, BASE[1:]))['status'] == 'UNKNOWN(NOT_BRACKETED)'


def test_reads_must_be_separated_and_hashed():
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TA + 1, BASE))['status'] == 'UNKNOWN(READS_NOT_SEPARATED)'
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE, sha='x'), rd(TB, BASE))['status'] == 'UNKNOWN(HASH_MISMATCH)'


def test_window_not_yet_published():
    r = gate.evaluate(pos(25 * H, TA - 1), rd(TA, BASE), rd(TB, BASE))
    assert r['status'] == 'UNKNOWN(WINDOW_NOT_PUBLISHED)'


def test_duplicate_and_wrong_inst():
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE + [(0, '0.0001')]), rd(TB, BASE))['status'] == 'UNKNOWN(DUPLICATE_IDENTITY)'
    raw = json.dumps(dict(code='0', data=[dict(instId='BABY-USDT-SWAP', fundingTime='0', realizedRate='0.1')])).encode()
    bad = rd(TA, [], raw=raw)
    assert gate.evaluate(pos(H, 2 * H), bad, rd(TB, BASE))['status'] == 'UNKNOWN(INVALID_RECORD)'


def test_point_in_time_usable():
    r = gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, BASE))
    assert not gate.usable(r, TB - 1) and gate.usable(r, TB)
    u = gate.evaluate(pos(23 * H, 25 * H), rd(TA, BASE), rd(TB, BASE))
    assert not gate.usable(u, TB + H)


def test_summary_unknown_share():
    rs = [gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, BASE)),
          gate.evaluate(pos(23 * H, 25 * H), rd(TA, BASE), rd(TB, BASE))]
    s = gate.summarize(rs)
    assert s['counts'] == {'FUNDING_COMPLETE_ZERO': 1, 'UNKNOWN': 1} and s['unknown_share'] == 0.5


# --- r2: Dot DOT-20261228-0900-FPG-1-R1 (#188 8143604161) synthetic cases ---

def test_major1_future_bracket_rejected():               # pos [1h,2h], A 3h, B 3h10m, records 0h and 8h
    recs = [(0, '0.0001'), (8 * H, '0.0002')]
    r = gate.evaluate(pos(H, 2 * H), rd(3 * H, recs), rd(3 * H + gate.MIN_SEPARATION_MS, recs))
    assert r['status'] == 'UNKNOWN(INVALID_RECORD)' and not gate.usable(r, 10 * H)


def test_major1_evidence_object_required():
    a, b = rd(TA, BASE), rd(TB, BASE)
    assert a['sha256'] == b['sha256']                       # identical bytes allowed
    assert gate.evaluate(pos(H, 2 * H), a, b)['status'] == 'FUNDING_COMPLETE_ZERO'
    assert gate.evaluate(pos(H, 2 * H), a, rd(TB, BASE, fid=a['fetch_id']))['status'] == 'UNKNOWN(SAME_FETCH)'
    assert gate.evaluate(pos(H, 2 * H), a, rd(TB, BASE, sd=TA + 1))['status'] == 'UNKNOWN(BAD_RESPONSE_META)'
    assert gate.evaluate(pos(H, 2 * H), a, rd(TB, BASE, sd=TB - 60_000))['status'] == 'UNKNOWN(READS_NOT_SEPARATED)'
    no_raw = dict(a, raw=None)
    assert gate.evaluate(pos(H, 2 * H), no_raw, b)['status'] == 'UNKNOWN(READ_MISSING)'
    for body in (b'{"code":"51000","data":[]}', b'not json'):
        assert gate.evaluate(pos(H, 2 * H), rd(TA, [], raw=body), b)['status'] == 'UNKNOWN(BAD_PAYLOAD)'
    assert gate.evaluate(pos(H, 2 * H), dict(a, http_status=500), b)['status'] == 'UNKNOWN(BAD_RESPONSE_META)'


def test_major2_novel_publication_in_range():           # A [0,16], B [0,8,16], pos [7h,9h]
    a = rd(TA, [(0, '0.0001'), (16 * H, '0.0001'), (24 * H, '0.0001')])
    b = rd(TB, [(0, '0.0001'), (8 * H, '0.0002'), (16 * H, '0.0001'), (24 * H, '0.0001')])
    r = gate.evaluate(pos(7 * H, 9 * H, 1, {8 * H: ev(1000.0)}), a, b)
    assert r['status'] == 'UNKNOWN(UNSTABLE_IN_RANGE)' and not gate.usable(r, TB + H)


def test_major2_rolling_history_outside_range_ignored():
    old = [(-8 * H, '0.0005')] + BASE                       # A still has an old row, B rolled it out
    r = gate.evaluate(pos(H, 2 * H), rd(TA, old), rd(TB, BASE))
    assert r['status'] == 'FUNDING_COMPLETE_ZERO'
    changed_out = BASE[:3] + [(24 * H, '0.0099')]           # change beyond upper bracket 8h -> irrelevant
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, changed_out))['status'] == 'FUNDING_COMPLETE_ZERO'


def test_major3_notional_validation():
    p = lambda n: gate.evaluate(pos(7 * H, 9 * H, 1, {8 * H: n}), rd(TA, BASE), rd(TB, BASE))['status']
    for bad in (ev(0), ev(-1), ev('abc'), ev(True), ev(float('nan')), ev(float('inf')),  
                1000.0, dict(ev(1.0), basis='FILL'), dict(ev(1.0), instId='X')):
        assert p(bad) == 'UNKNOWN(NO_NOTIONAL)', bad
    assert p(ev(1.0, mark_ts=8 * H + 1)) == 'UNKNOWN(NOTIONAL_NOT_PIT)'
    big = [(0, '1e308')] + [(8 * H, '1e308')] + BASE[2:]
    r = gate.evaluate(pos(7 * H, 9 * H, 1, {8 * H: ev(1e308)}), rd(TA, big), rd(TB, big))
    assert r['status'] == 'UNKNOWN(NON_FINITE_RESERVE)' and not gate.usable(r, TB)
    assert p(ev(1000.0, basis='BOUND')) == 'FUNDING_RESERVE_BOUND'


def test_usable_explicit_set_and_bad_position():
    assert not gate.usable(dict(status='WHATEVER', usable_from=0), 1)
    assert gate.evaluate(dict(instId=I, side=True, filled_at=H, closed_at=2 * H), rd(TA, BASE), rd(TB, BASE))['status'] \
        == 'UNKNOWN(BAD_POSITION)'
    assert gate.evaluate(dict(instId=I, side=1, filled_at='x', closed_at=2 * H), rd(TA, BASE), rd(TB, BASE))['status'] \
        == 'UNKNOWN(BAD_POSITION)'


def test_r3_bound_requires_all_adverse_hits_bound():      # Dot R2 MAJOR: ev(1000,BOUND) + ev(100,MARK_PIT, stale)
    recs = [(0, '0.0001'), (8 * H, '0.0002'), (16 * H, '0.0003'), (24 * H, '0.0001')]
    p = lambda n: gate.evaluate(pos(7 * H, 17 * H, 1, n), rd(TA, recs), rd(TB, recs))
    mixed = p({8 * H: ev(1000.0, basis='BOUND'), 16 * H: ev(100.0, mark_ts=16 * H - 24 * H)})
    assert mixed['status'] == 'FUNDING_RESERVE_SCENARIO'
    assert p({8 * H: ev(1000.0, basis='BOUND'), 16 * H: ev(100.0, basis='BOUND')})['status'] == 'FUNDING_RESERVE_BOUND'
    # non-adverse (credit) hit with MARK_PIT does not block BOUND of the adverse ones
    recs2 = [(0, '0.0001'), (8 * H, '0.0002'), (16 * H, '-0.0003'), (24 * H, '0.0001')]
    r = gate.evaluate(pos(7 * H, 17 * H, 1, {8 * H: ev(1000.0, basis='BOUND'), 16 * H: ev(100.0)}),
                      rd(TA, recs2), rd(TB, recs2))
    assert r['status'] == 'FUNDING_RESERVE_BOUND'
    # only credits -> no adverse hit -> SCENARIO (never BOUND by vacuous truth)
    r = gate.evaluate(pos(15 * H, 17 * H, 1, {16 * H: ev(100.0, basis='BOUND')}), rd(TA, recs2), rd(TB, recs2))
    assert r['status'] == 'FUNDING_RESERVE_SCENARIO' and r['reserve_usd'] == 0.0


def test_r3_malformed_input_is_unknown_not_exception():   # Dot R2 MINOR :119-137,165-168
    assert gate.evaluate(None, rd(TA, BASE), rd(TB, BASE))['status'] == 'UNKNOWN(BAD_POSITION)'
    assert gate.evaluate([1, 2], rd(TA, BASE), rd(TB, BASE))['status'] == 'UNKNOWN(BAD_POSITION)'
    assert gate.evaluate(dict(side=1, filled_at=7 * H, closed_at=9 * H), rd(TA, BASE), rd(TB, BASE))['status'] \
        == 'UNKNOWN(BAD_POSITION)'
    for n in ([1], 'x', 5):
        assert gate.evaluate(pos(7 * H, 9 * H, 1, n), rd(TA, BASE), rd(TB, BASE))['status'] == 'UNKNOWN(NO_NOTIONAL)'
    assert gate.evaluate(pos(7 * H, 9 * H), None, rd(TB, BASE))['status'] == 'UNKNOWN(READ_MISSING)'


def test_collector_offline_two_reads(tmp_path, monkeypatch):
    import collector
    import io

    class R(io.BytesIO):
        status = 200
        def __init__(self, body, date):
            super().__init__(body)
            self.headers = {'Date': date}
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
    clock = {'t': 1798500000.0}
    monkeypatch.setattr(collector.time, 'time', lambda: clock['t'])
    monkeypatch.setattr(collector.time, 'sleep', lambda s: None)
    monkeypatch.delenv('GITHUB_RUN_ID', raising=False)
    recs = [dict(instId='ICP-USDT-SWAP', fundingTime=str(t), realizedRate='0.0001')
            for t in (1798387200000, 1798416000000, 1798444800000)]
    body = json.dumps(dict(code='0', msg='', data=recs)).encode()

    def opener(req, timeout):
        import email.utils as eu
        return R(body, eu.formatdate(clock['t'], usegmt=True))
    csvp = tmp_path / 'c.csv'
    csvp.write_text('bot,symbol,side,filled_at_ms,closed_at_ms\nv4,ICPUSDT,1,1798401950000,1798402950000\n'
                    'v3,ICPUSDT,1,1798401000000,1798402960000\n')   # carry-in: filled before 20:05Z, closed after

    def adv(s):
        clock['t'] += s
    s = collector.run(csvp, tmp_path / 'run', opener=opener, sleep=adv)
    assert s['new_since_20261227T2005Z']['counts'] == {'FUNDING_COMPLETE_ZERO': 1}   # carry-in excluded (Dot MINOR)
    assert s['all']['n'] == 2
    assert s['separation']['ICP-USDT-SWAP']['same_hash'] and s['mark_qty_available'] is False
    assert len(list((tmp_path / 'run' / 'local').glob('*.raw'))) == 2
