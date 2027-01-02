"""Synthetic fake-clock tests for research/capture_telemetry/slot_sim.py (no network, no bot).
r2: Dot DOT-20261229-2030-PR196-R1 counterexamples (clean baseline, slow symbol != source absent)."""
from research.capture_telemetry.slot_sim import Model, attribution, run_window, sweep_latency, ENTRY_WINDOW_MS

U = [f'S{i:02d}' for i in range(60)]


def test_fast_identical_answers_no_missing_reports_zeros():
    att = run_window(U, Model(default_latency_ms=3_000))
    assert all(not a.missing for a in att) and len(att) == 60
    r = attribution(U, Model(default_latency_ms=3_000), n_perm=20)
    assert r['verdict'] == 'INCONCLUSIVE' and r['total_missing'] == 0
    assert r['missing_perm_max'] == 0 and r['share_perm_changed'] == 0.0


def test_fifo_order_and_gate_wait_monotone():
    att = run_window(U, Model(default_latency_ms=9_000))
    assert [a.slot for a in att] == list(range(60))
    waits = [a.gate_wait_ms for a in att]
    assert waits == sorted(waits) and waits[0] == 0 and waits[8] == 9_000


def test_slow_requests_cut_only_last_slots():
    rows = {r['latency_ms']: r for r in sweep_latency(U, 8)}
    assert rows[9_000]['late_by_tercile'] == [0, 0, 4]
    assert all(r['late_by_tercile'][0] == 0 for r in rows.values())


def test_queue_missingness_moves_with_slot():
    r = attribution(U, Model(default_latency_ms=11_000))
    assert r['verdict'] == 'QUEUE_WAIT' and r['rate_by_slot_tercile'][0] == 0 and r['slot_gradient'] >= 0.2


def test_source_absent_stays_with_symbol():
    r = attribution(U, Model(default_latency_ms=3_000, source_absent=frozenset(U[45:48])))
    assert r['verdict'] == 'SOURCE_ABSENT' and r['follows_symbol'] == 1.0


def test_mixed_case_keeps_combinations():
    r = attribution(U, Model(default_latency_ms=10_000, source_absent=frozenset(U[2:5])))
    assert r['verdict'] == 'MIXED' and 'QUEUE_WAIT+SOURCE_ABSENT' in r['cause_counts']


def test_dot_counterexample_clean_baseline_not_short_circuited():
    m = Model(default_latency_ms=3_000, latency_ms={'S00': 70_000})
    base = run_window(U, m)
    assert base[0].request_ms == 5_000 and base[0].receive_ms == 75_000 and not base[0].missing
    last = run_window(U[1:] + ['S00'], m)[-1]
    assert last.request_ms == 26_000 and last.receive_ms == 96_000 and last.label == 'QUEUE_WAIT'
    r = attribution(U, m)
    assert r['missing_base'] == 0 and r['missing_perm_max'] == 1 and r['share_perm_changed'] > 0
    assert r['verdict'] == 'QUEUE_WAIT'


def test_slow_symbol_with_present_bar_is_service_latency_not_source():
    r = attribution(U, Model(default_latency_ms=3_000, latency_ms={'S00': 80_000}))
    assert r['follows_symbol'] == 1.0 and r['verdict'] == 'SERVICE_LATENCY'
    assert 'SOURCE_ABSENT' not in r['cause_counts']
    assert run_window(U, Model(default_latency_ms=3_000, latency_ms={'S00': 80_000}))[0].receive_ms > ENTRY_WINDOW_MS
