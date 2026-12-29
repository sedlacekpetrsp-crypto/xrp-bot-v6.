"""Fake-clock tests for the bounded B3 side log and #162 shadow tracker (PAPER, no network, not wired)."""
from research.capture_telemetry.b3_log import (AttemptLog, make_record, capacity_budget, bar_status_okx,
                                               UNKNOWN, ENTRY_WINDOW_MS)
from research.capture_telemetry.xf_tracker import new_shadow, observe, close_diag, exit_fill, pnl

E = 1_767_000_000_000 // 300_000 * 300_000


def spot(t): return [t, '1', '1', '1', '1', '1', t + 299_999]
def okx(t, c='1'): return [str(t), '1', '1', '1', '1', '1', '1', '1', c]
FULL_SPOT = [spot(E - 600_000), spot(E - 300_000)]
FULL_OKX = [okx(E - 300_000), okx(E - 600_000)]


def rec(**kw):
    base = dict(instance='i', run_id='r', leg='v3', E=E, symbol='XUSDT', attempt_no=1, rank=0, gate_wait_ns=0,
                dispatch_ms=E + 5_000, receive_spot_ms=E + 7_000, receive_perp_ms=E + 8_000,
                spot_rows=FULL_SPOT, okx_raw=FULL_OKX)
    base.update(kw)
    return make_record(**base)


def test_ok_and_deadline_from_expected_E_only():
    assert rec()['reason'] == 'ok'
    # exactly on the deadline is in-window; one ms after is late
    assert rec(receive_perp_ms=E + ENTRY_WINDOW_MS)['reason'] == 'ok'
    assert rec(receive_perp_ms=E + ENTRY_WINDOW_MS + 1)['reason'] == 'LATE_WINDOW'


def test_missing_bar_E_is_source_absent_not_late():
    # bar E-300 s absent in spot: must NOT turn into LATE via the older E-600 s close time
    r = rec(spot_rows=[spot(E - 600_000)])
    assert r['reason'] == 'SOURCE_ABSENT:spot'


def test_okx_confirm_exact_and_malformed_unknown():
    assert bar_status_okx([okx(E, '0')], E) == ('present', False)
    assert bar_status_okx([okx(E, 'x')], E) == (UNKNOWN, UNKNOWN)
    assert bar_status_okx([okx(E), okx(E)], E) == (UNKNOWN, UNKNOWN)
    r = rec(okx_raw=[okx(E - 300_000, '0'), okx(E - 600_000)])
    assert r['reason'] == 'NOT_FINAL:perp'


def test_combination_kept_and_no_response():
    r = rec(receive_perp_ms=E + 90_000, spot_rows=[spot(E - 600_000)])
    assert r['reason'] == 'LATE_WINDOW+SOURCE_ABSENT:spot'
    assert rec(receive_spot_ms=None)['reason'].startswith('NO_RESPONSE')


def test_log_idempotent_first_receive_kept_and_loss_counted():
    lines = []
    log = AttemptLog(lines.append)
    assert log.append(rec()) and not log.append(rec(receive_perp_ms=E + 60_000))
    assert len(lines) == 1 and '"first_receive_ms":%d' % (E + 8_000) in lines[0]

    def broken(_): raise OSError('disk')
    bad = AttemptLog(broken)
    assert bad.append(rec()) is False      # never raises into the tick
    assert bad.counters() == dict(written=0, duplicates=0, lost_events=1)


def test_capacity_budget_no_extra_requests():
    b = capacity_budget(symbols=60, legs=2)
    assert b['records_per_day'] == 60 * 2 * 288 and b['extra_http_requests'] == 0 and b['extra_binance_weight'] == 0
    assert b['mb_per_day'] < 200


P = dict(entry=100.0, qty=1.0, side=1, filled_at=E)


def q(at, bid, ask=None, qid=None, depth=10.0):
    return dict(at=at, bid=bid, ask=ask or bid + .01, bidqty=depth, askqty=depth, id=qid if qid is not None else at)


def test_xf_net_matches_existing_cost_model():
    s = observe(new_shadow(E), P, E + 5_000, q(E + 4_000, 101.0), funding_ok_now=False)
    px = exit_fill(q(0, 101.0), 1)
    assert abs(s['xf_mfe_bps'] - 10000 * pnl(P, px) / 100.0) < 1e-9
    assert s['gross_mfe_bps'] > s['xf_mfe_bps']                     # fees only in net


def test_xf_updates_despite_sticky_gap_and_denominator_before_gate():
    s = new_shadow(E)
    observe(s, P, E + 5_000, q(E + 4_000, 100.5), funding_ok_now=True)
    observe(s, P, E + 10_000, q(E + 9_000, 100.4), funding_ok_now=False)      # gap starts, sticky
    observe(s, P, E + 15_000, q(E + 14_000, 100.9), funding_ok_now=True)      # funding back, sticky stays
    observe(s, P, E + 20_000, None, funding_ok_now=True)                       # no price: still counted
    observe(s, P, E + 25_000, q(E + 14_000, 100.9), funding_ok_now=True)      # same quote id: rejected
    assert s['ticks_total'] == 5 and s['xf_ticks_valid'] == 3
    assert s['funding_sticky_bad'] and s['first_gap_ms'] == E + 10_000
    assert s['xf_r2_would_arm_ms'] == E + 15_000                               # diagnostic only
    assert s['reject'] == {'no_quote': 1, 'same_quote': 1}
    d = close_diag(s)
    assert d['diag.coverage'] == 0.6 and all(k.startswith('diag.') for k in d)


def test_xf_gates_fill_time_staleness_depth_and_missing_time():
    s = new_shadow(E)
    observe(s, P, E + 5_000, q(E, 101.0), True)                   # q.at == filled_at
    observe(s, P, E + 60_000, q(E + 30_000, 101.0), True)         # stale 30 s > 25 s
    observe(s, P, E + 65_000, q(E + 64_000, 101.0, depth=.5), True)
    assert s['xf_ticks_valid'] == 0 and s['xf_mfe_bps'] is None
    assert s['reject'] == {'not_after_fill': 1, 'stale': 1, 'depth': 1}
    assert s['missing_time_ms'] == 55_000 - 5_000
