"""Fake-clock tests for research/capture_telemetry/exit_wait.py (Dot DOT-20261230-0800-EXIT-QUOTE). Synthetic only."""
import random
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'research' / 'capture_telemetry'))
import exit_wait as ew  # noqa: E402

DUE = 1_000_000
P = dict(side=1, qty=10., entry=1., entry_at=DUE - 900_000, filled_at=DUE - 899_000, exit_due=DUE)


def q(t, bid=1.0, ask=1.001, bq=100., aq=100., **kw):
    d = dict(time=t, bidPrice=bid, askPrice=ask, bidQty=bq, askQty=aq); d.update(kw); return d


def total_ok(r): return sum(r[b] for b in ew.BUCKETS) == r['total_ms']


def test_classify_mirrors_gate():
    now = DUE + 1000
    assert ew.classify(P, q(now - 100), now) == 'eligible'
    assert ew.classify(P, None, now) == 'no_quote'
    assert ew.classify(P, q(now), now, fetch_ok=False) == 'transport'
    assert ew.classify(P, q(now + 1), now) == 'future'
    assert ew.classify(P, q(now - ew.MAX_QUOTE_AGE - 1), now) == 'stale'
    assert ew.classify(P, q(now, bid=1.002, ask=1.001), now) == 'malformed'
    assert ew.classify(P, q(now, bid=float('nan')), now) == 'malformed'
    assert ew.classify(P, q(now, bq=5.), now) == 'depth'           # long exits on bid
    assert ew.classify(dict(P, side=-1), q(now, bq=5.), now) == 'eligible'
    assert ew.classify(P, q(P['filled_at']), P['filled_at'] + 10) == 'pre_fill'
    assert ew.classify(P, q(now, ct=1, lot=0, min=1), now) == 'malformed'


def test_invalid_quote_after_15m_never_eligible():
    tr = ew.ExitWaitTracker()
    t = DUE
    while t <= DUE + 15 * 60_000:
        t += 5_000
        assert tr.observe('A', P, q(t + 1), t) == 'future'          # source ts always ahead of receipt
    r = tr.finalize('A', t)
    assert r['first_eligible_ms'] is None and r['eligible'] == 0 and total_ok(r)
    assert r['future'] == r['total_ms'] - 5_000 and r['loop_delay'] == 5_000


def test_delayed_valid_quote_counts_only_from_receipt():
    tr = ew.ExitWaitTracker()
    # source ts DUE+1000 but the payload only arrives at DUE+20000; earlier attempts saw stale quotes
    for t in (DUE + 5_000, DUE + 10_000, DUE + 15_000):
        assert tr.observe('A', P, q(t - 30_000), t) == 'stale'
    assert tr.observe('A', P, q(DUE + 1_000), DUE + 20_000) == 'eligible'
    r = tr.finalize('A', DUE + 20_000)
    assert r['first_eligible_ms'] == DUE + 20_000 and r['wait_to_first_eligible_ms'] == 20_000
    assert r['eligible'] == 0 and r['stale'] == 15_000 and r['loop_delay'] == 5_000 and total_ok(r)


def test_missing_time_stays_in_denominator_and_loop_delay():
    tr = ew.ExitWaitTracker()
    tr.observe('A', P, q(DUE + 5_000, bq=1.), DUE + 5_000)          # depth
    tr.observe('A', P, q(DUE + 65_000, bq=1.), DUE + 65_000)        # 60 s loop stall
    r = tr.finalize('A', DUE + 165_000)                              # 100 s unobserved tail to the cut
    assert r['depth'] == 2 * 7_500 and r['loop_delay'] == 5_000 + 52_500 and r['missing'] == 92_500
    assert r['total_ms'] == 165_000 and total_ok(r) and r['max_gap_ms'] == 100_000
    agg = tr.aggregate([r])
    assert agg['total_ms'] == 165_000 and abs(sum(agg['share'].values()) - 1) < 1e-12 and agg['never_eligible'] == 1


def test_clock_regression_ignored_and_counted():
    tr = ew.ExitWaitTracker()
    tr.observe('A', P, q(DUE + 5_000), DUE + 6_000)
    assert tr.observe('A', P, q(DUE + 4_000), DUE + 4_000) is None
    assert tr.observe('A', P, q(DUE + 6_000), DUE + 6_000) is None
    r = tr.finalize('A', DUE + 6_000)
    assert r['clock_regressions'] == 2 and r['attempts'] == 1 and total_ok(r)


def test_before_due_ignored_and_bounded_positions():
    tr = ew.ExitWaitTracker(max_positions=2)
    assert tr.observe('A', P, q(DUE - 1), DUE - 1) is None and 'A' not in tr.pos
    for k in 'ABC': tr.observe(k, P, q(DUE + 1), DUE + 1)
    assert len(tr.pos) == 2 and tr.lost_positions == 1


def test_random_sequences_partition_exactly():
    rng = random.Random(7)
    tr = ew.ExitWaitTracker()
    for i in range(300):
        t = DUE; key = f'S{i}'
        for _ in range(rng.randint(0, 40)):
            t += rng.choice((1, 4_000, 5_000, 6_000, 9_000, 60_000))
            src = t + rng.choice((-40_000, -1_000, 0, 1))
            tr.observe(key, P, rng.choice((None, q(src), q(src, bq=1.))), t, fetch_ok=rng.random() > .1)
        tr.observe(key, P, q(t), t)  # ensure a record exists
        r = tr.finalize(key, t + rng.randint(0, 100_000))
        assert total_ok(r) and all(r[b] >= 0 for b in ew.BUCKETS)
    assert tr.pos == {}
