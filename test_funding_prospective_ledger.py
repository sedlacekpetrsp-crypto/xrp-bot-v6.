import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

D = Path(__file__).parent / 'research' / 'funding_prospective_gate'
sys.path.insert(0, str(D))
import collector  # noqa: E402
import gate  # noqa: E402
import ledger  # noqa: E402

H = 3_600_000


def ev(kind, tid, ts, side=1, qty=1.0, bot='v3', sym='ICPUSDT', eid=None, **kw):
    return dict(kind=kind, event_id=eid or f'{kind}-{tid}-{ts}', bot=bot, symbol=sym, trade_id=tid,
                side=side, qty_base=qty, ts_ms=ts, **kw)


def classes(rec):
    return {r['trade_id']: r['lifecycle'] for r in rec['rows']}


def test_replay_frozen_22_r3_unchanged():
    """A6.1: frozen cohort + stored raws of run 52360007085 -> exactly 18 ZERO / 4 UNKNOWN(NO_NOTIONAL)."""
    run = D / 'run' / '52360007085'
    reads = {'A': {}, 'B': {}}
    for m in run.glob('*.meta.json'):
        meta = json.loads(m.read_text())
        raw = (run / (m.name[:-len('.meta.json')] + '.raw')).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == meta['sha256']
        iid = meta['fetch_id'][2:].rsplit('-', 1)[0]
        reads[meta['fetch_id'][0]][iid] = dict(meta, raw=raw)
    events = []
    with open(D / 'cohort_filled_since_20261227T2005Z.csv', newline='') as f:
        for i, r in enumerate(csv.DictReader(f)):
            events += [ev('OPEN', f't{i}', int(r['filled_at_ms']), int(r['side']), bot=r['bot'], sym=r['symbol']),
                       ev('CLOSE', f't{i}', int(r['closed_at_ms']), int(r['side']), bot=r['bot'], sym=r['symbol'])]
    rec = ledger.reconcile(events, collector.NEW_FROM_MS, 1798462800000, 22, [])
    rows = ledger.evaluate(rec, collector.inst_id, reads['A'], reads['B'])
    c = {}
    for r in rows:
        c[r['status']] = c.get(r['status'], 0) + 1
    assert c == {'FUNDING_COMPLETE_ZERO': 18, 'UNKNOWN(NO_NOTIONAL)': 4}
    s = ledger.coverage(rec, rows)
    assert s['rules'] == 'FPG-1r3' and gate.MARGIN_MS == 5 * 60_000      # A3 not applied
    assert s['buckets'] == dict(stable_zero=18, reserve_bound=0, scenario_only=0, unknown=4)
    assert s['uncertain_share_notional'] is None                         # notional not in extract -> not imputed


def test_lifecycle_classes():
    e = [ev('OPEN', 'ok', 2 * H), ev('CLOSE', 'ok', 3 * H),
         ev('OPEN', 'dupo', 2 * H), ev('OPEN', 'dupo', 2 * H + 1), ev('CLOSE', 'dupo', 3 * H),
         ev('OPEN', 'side', 2 * H), ev('CLOSE', 'side', 3 * H, side=-1),
         ev('OPEN', 'qty', 2 * H), ev('CLOSE', 'qty', 3 * H, qty=2.0),
         ev('OPEN', 'late', 2 * H), ev('CLOSE', 'late', 11 * H),
         ev('OPEN', 'carry', 0), ev('CLOSE', 'carry', 3 * H),
         ev('OPEN', 'cens', 4 * H), ev('OPEN', 'orph', 4 * H), ev('CLOSE', 'orphc', 4 * H),
         ev('OPEN', 'badq', 2 * H, qty=True), ev('CLOSE', 'badq', 3 * H),
         ev('OPEN', 'nans', 2 * H, qty=float('nan')), ev('OPEN', 'bside', 2 * H, side=0)]
    closes = sum(1 for x in e if x['kind'] == 'CLOSE')
    rec = ledger.reconcile(e, H, 10 * H, closes, [('v3', 'ICPUSDT', 'cens')])
    c = classes(rec)
    assert c['ok'] == 'MATURE' and c['carry'] == 'CARRY_IN' and c['cens'] == 'RIGHT_CENSORED'
    assert c['orph'] == 'ORPHAN_OPEN' and c['orphc'] == 'ORPHAN_CLOSE'
    assert c['dupo'] == 'BAD_LIFECYCLE:DUP_OPEN' and c['side'] == 'BAD_LIFECYCLE:SIDE_MISMATCH'
    assert c['qty'] == 'BAD_LIFECYCLE:QTY_MISMATCH' and c['late'] == 'BAD_LIFECYCLE:CLOSE_AFTER_CUT'
    assert c['badq'] == c['nans'] == 'BAD_LIFECYCLE:INVALID_QTY' and c['bside'] == 'BAD_LIFECYCLE:INVALID_SIDE'
    assert rec['cohort_valid']


def test_orphan_open_not_fake_zero():
    """Dot MAJOR 2: 4 valid ZERO + orphan OPEN must not give 0 % UNKNOWN."""
    e = []
    for i in range(4):
        e += [ev('OPEN', f'z{i}', 2 * H), ev('CLOSE', f'z{i}', 3 * H)]
    e.append(ev('OPEN', 'orph', 4 * H))
    rec = ledger.reconcile(e, H, 10 * H, 4, [])
    rows = [dict(r, in_denominator=r['lifecycle'] in ('MATURE', 'ORPHAN_OPEN'),
                 status='FUNDING_COMPLETE_ZERO' if r['lifecycle'] == 'MATURE' else 'UNKNOWN(ORPHAN_OPEN)')
            for r in rec['rows']]
    s = ledger.coverage(rec, rows)
    assert s['n_denominator'] == 5 and s['unknown_share_count'] == 0.2
    assert s['verdict'] == 'INSUFFICIENT' and 'MATURE<20' in s['reasons']


def test_close_count_mismatch_invalidates():
    rec = ledger.reconcile([ev('OPEN', 'a', 2 * H), ev('CLOSE', 'a', 3 * H)], H, 10 * H, 2, [])
    assert not rec['cohort_valid']
    s = ledger.coverage(rec, ledger.evaluate(rec, collector.inst_id, {}, {}))
    assert 'CLOSE_COUNT_MISMATCH' in s['reasons'] and s['verdict'] == 'INSUFFICIENT'


def test_missing_reads_are_unknown_not_zero():
    e = []
    for i in range(25):
        e += [ev('OPEN', f'm{i}', 2 * H), ev('CLOSE', f'm{i}', 3 * H)]
    rec = ledger.reconcile(e, H, 10 * H, 25, [])
    rows = ledger.evaluate(rec, collector.inst_id, {}, {})
    assert all(r['status'].startswith('UNKNOWN') for r in rows)
    s = ledger.coverage(rec, rows)
    assert s['buckets']['unknown'] == 25 and s['verdict'] == 'INSUFFICIENT'


def test_scenario_counts_as_uncertain():
    rec = dict(cohort_valid=True, raw_counts={}, independent_close_count=0, bad_events_invalid=False)
    rows = [dict(lifecycle='MATURE', in_denominator=True, status='FUNDING_COMPLETE_ZERO', filled_at=0,
                 closed_at=10, entry_notional_usd=1.0) for _ in range(8)]
    rows += [dict(lifecycle='MATURE', in_denominator=True, status='FUNDING_RESERVE_SCENARIO', filled_at=0,
                  closed_at=10, entry_notional_usd=10_000.0) for _ in range(2)]
    s = ledger.coverage(rec, rows)
    assert s['unknown_share_count'] == 0 and s['uncertain_share_count'] == 0.2
    assert s['uncertain_share_notional'] > 0.99                     # 8x $1 known, 2x $10k uncertain


def test_ledger_append_only(tmp_path):
    rec = ledger.reconcile([ev('OPEN', 'a', 2 * H), ev('CLOSE', 'a', 3 * H)], H, 10 * H, 1, [])
    rows = ledger.evaluate(rec, collector.inst_id, {}, {})
    s = ledger.coverage(rec, rows)
    p = ledger.write_ledger(tmp_path, 'abc', 'run1', rec, rows, s)
    lines = p.read_text().splitlines()
    assert len(lines) == 2 and json.loads(lines[0])['cohort_sha'] == 'abc'
    with pytest.raises(FileExistsError):
        ledger.write_ledger(tmp_path, 'abc', 'run1', rec, rows, s)
    assert ledger.write_ledger(tmp_path, 'abc', 'run2', rec, rows, s) != p


# --- FPG-L1r2 regressions (Dot DOT-20261228-2200-FPG-LEDGER-R2) ---
def _mature_rows(n, status, bot='V3'):
    return [dict(bot=bot, lifecycle='MATURE', in_denominator=True, status=status, filled_at=0, closed_at=10,
                 entry_notional_usd=1.0) for _ in range(n)]


def test_r2_major1_null_trade_id_open_blocks_measurable():
    rec = dict(cohort_valid=True, raw_counts={}, independent_close_count=20, bad_events_invalid=False)
    good = ledger.coverage(rec, _mature_rows(20, 'FUNDING_COMPLETE_ZERO'))
    assert good['verdict'] == 'MEASURABLE'
    e = []
    for i in range(20):
        e += [ev('OPEN', f'm{i}', 2 * H), ev('CLOSE', f'm{i}', 3 * H)]
    bad = ev('OPEN', 'x', 2 * H)
    bad['trade_id'] = None
    rec = ledger.reconcile(e + [bad], H, 10 * H, 20, [])
    assert rec['cohort_valid'] and rec['bad_events_invalid']
    s = ledger.coverage(rec, [dict(r, status='FUNDING_COMPLETE_ZERO', in_denominator=True)
                              for r in ledger.evaluate(rec, collector.inst_id, {}, {})])
    assert s['verdict'] != 'MEASURABLE' and 'BAD_EVENTS' in s['reasons']


def test_r2_major1_dup_event_id_scoped_per_bot_and_blocks():
    a, b = ev('OPEN', 'a', 2 * H), ev('CLOSE', 'a', 3 * H)
    dup = dict(a)
    rec = ledger.reconcile([a, b, dup], H, 10 * H, 1, [])
    assert rec['bad_events_invalid'] and rec['rows'][0]['lifecycle'].startswith('BAD_LIFECYCLE')
    other = dict(a, bot='V4', trade_id='a4')                          # same event_id, other bot table -> OK
    other_c = dict(b, bot='V4', trade_id='a4')
    rec2 = ledger.reconcile([a, b, other, other_c], H, 10 * H, 2, [])
    assert not rec2['bad_events_invalid']


def test_r2_major1_open_count_and_both_legs():
    rec = ledger.reconcile([ev('OPEN', 'a', 2 * H), ev('CLOSE', 'a', 3 * H)], H, 10 * H, 1, [], independent_open_count=2)
    assert not rec['open_count_valid']
    rec_ok = dict(cohort_valid=True, raw_counts={}, independent_close_count=20, bad_events_invalid=False)
    s = ledger.coverage(rec_ok, _mature_rows(20, 'FUNDING_COMPLETE_ZERO', 'V3'), required_bots={'V3', 'V4'})
    assert s['verdict'] == 'INSUFFICIENT' and 'MISSING_LEG:V4' in s['reasons']


def test_r2_major2_scenario_only_not_measurable():
    rec = dict(cohort_valid=True, raw_counts={}, independent_close_count=20, bad_events_invalid=False)
    s = ledger.coverage(rec, _mature_rows(20, 'FUNDING_RESERVE_SCENARIO'))
    assert s['unknown_share_count'] == 0 and s['uncertain_share_count'] == 1.0
    assert s['verdict'] == 'INSUFFICIENT' and 'UNCERTAIN_SHARE' in s['reasons']
    s2 = ledger.coverage(rec, _mature_rows(20, 'FUNDING_RESERVE_BOUND'))
    assert s2['buckets']['reserve_bound'] == 20 and 'exact_verified' not in s2['buckets']
