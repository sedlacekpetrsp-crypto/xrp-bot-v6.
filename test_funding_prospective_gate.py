import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'research' / 'funding_prospective_gate'))
import gate  # noqa: E402

H = 3_600_000
M = gate.MARGIN_MS
I = 'MMT-USDT-SWAP'


def rd(t, recs, sha='x'):
    return dict(retrieved_at_ms=t, sha256=sha, records=[dict(instId=I, fundingTime=ft, realizedRate=r) for ft, r in recs])


BASE = [(0, '0.0001'), (8 * H, '0.0002'), (16 * H, '-0.0003'), (24 * H, '0.0001')]
TA, TB = 30 * H, 30 * H + gate.MIN_SEPARATION_MS


def pos(a, b, side=1, notional=None):
    return dict(instId=I, side=side, filled_at=a, closed_at=b, notional=notional)


def test_zero_when_bracketed_no_hit():
    r = gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, BASE))
    assert r['status'] == 'COMPLETE_ZERO' and r['reserve_usd'] == 0.0 and r['bracket_complete']


def test_hit_without_bracket_is_unknown_not_complete():   # Dot MINOR audit.py:53-61
    r = gate.evaluate(pos(23 * H, 25 * H), rd(TA, BASE), rd(TB, BASE))
    assert r['hit_count'] == 1 and not r['bracket_complete'] and r['status'] == 'UNKNOWN(NOT_BRACKETED)'


def test_invalid_rate_none_nan_rejected():                 # Dot MINOR audit.py:64-71
    for bad in (None, 'nan', 'inf', ''):
        recs = BASE[:1] + [(8 * H, bad)] + BASE[2:]
        assert gate.evaluate(pos(H, 2 * H), rd(TA, recs), rd(TB, BASE))['status'] == 'UNKNOWN(INVALID_RECORD)'


def test_adverse_only_reserve_long_short():
    n = {8 * H: 1000.0, 16 * H: 1000.0}
    long_ = gate.evaluate(pos(7 * H, 17 * H, 1, n), rd(TA, BASE), rd(TB, BASE))
    short = gate.evaluate(pos(7 * H, 17 * H, -1, n), rd(TA, BASE), rd(TB, BASE))
    assert long_['status'] == short['status'] == 'COMPLETE_RESERVED'
    assert abs(long_['reserve_usd'] - 0.2) < 1e-12      # pays +0.0002, credit -0.0003 ignored
    assert abs(short['reserve_usd'] - 0.3) < 1e-12


def test_missing_notional_unknown():
    r = gate.evaluate(pos(7 * H, 9 * H, 1, {}), rd(TA, BASE), rd(TB, BASE))
    assert r['status'] == 'UNKNOWN(NO_NOTIONAL)' and r['hit_count'] == 1


def test_margin_edges_inclusive():
    assert gate.evaluate(pos(8 * H + M, 9 * H, 1, {8 * H: 1.0}), rd(TA, BASE), rd(TB, BASE))['hit_count'] == 1
    assert gate.evaluate(pos(8 * H + M + 1, 9 * H), rd(TA, BASE), rd(TB, BASE))['hit_count'] == 0


def test_source_mismatch_and_disappearance():
    changed = [(0, '0.0001'), (8 * H, '0.0009')] + BASE[2:]
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, changed))['status'] == 'UNKNOWN(SOURCE_MISMATCH)'
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TB, BASE[1:]))['status'] == 'UNKNOWN(SOURCE_MISMATCH)'


def test_reads_must_be_separated_and_hashed():
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE), rd(TA + 1, BASE))['status'] == 'UNKNOWN(READS_NOT_SEPARATED)'
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE, sha=''), rd(TB, BASE))['status'] == 'UNKNOWN(READ_MISSING)'


def test_window_not_yet_published():
    r = gate.evaluate(pos(25 * H, TA - 1), rd(TA, BASE), rd(TB, BASE))
    assert r['status'] == 'UNKNOWN(WINDOW_NOT_PUBLISHED)'


def test_duplicate_and_wrong_inst():
    assert gate.evaluate(pos(H, 2 * H), rd(TA, BASE + [(0, '0.0001')]), rd(TB, BASE))['status'] == 'UNKNOWN(DUPLICATE_IDENTITY)'
    bad = rd(TA, BASE)
    bad['records'][0]['instId'] = 'BABY-USDT-SWAP'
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
    assert s['counts'] == {'COMPLETE_ZERO': 1, 'UNKNOWN': 1} and s['unknown_share'] == 0.5
