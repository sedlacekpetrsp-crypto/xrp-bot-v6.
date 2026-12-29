"""Synthetic fake-clock tests for research/capture_telemetry/slot_sim.py (no network, no bot)."""
from research.capture_telemetry.slot_sim import Model, attribution, run_window, sweep_latency, ENTRY_WINDOW_MS

U = [f'S{i:02d}' for i in range(60)]


def test_fast_identical_answers_no_missing():
    att = run_window(U, Model(default_latency_ms=3_000))
    assert all(a.reason == 'ok' for a in att) and len(att) == 60
    assert verdict(Model(default_latency_ms=3_000)) == 'NONE'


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
    assert r['verdict'] == 'QUEUE' and r['rate_by_slot_tercile'][0] == 0 and r['slot_gradient'] >= 0.2


def test_source_missingness_stays_with_symbol():
    r = attribution(U, Model(default_latency_ms=3_000, source_missing=frozenset(U[45:48])))
    assert r['verdict'] == 'SOURCE' and r['follows_symbol'] == 1.0


def test_mixed_case_is_not_forced_into_one_class():
    r = attribution(U, Model(default_latency_ms=10_000, source_missing=frozenset(U[2:5])))
    assert r['verdict'] == 'MIXED'


def test_one_slow_symbol_delays_followers_but_is_attributed_by_slot():
    lat = {U[0]: 80_000}
    att = run_window(U, Model(default_latency_ms=3_000, latency_ms=lat))
    assert att[0].reason == 'late_window' and att[0].receive_ms > ENTRY_WINDOW_MS
    assert all(a.reason == 'ok' for a in att[1:])     # one permit lost, 7 left suffice at 3 s


def verdict(m):
    return attribution(U, m, n_perm=20)['verdict']
