"""Fake-clock tests for research/capture_telemetry/exit_wait.py r2 (Dot DOT-20261230-1230-EXIT-WAIT-R1). Synthetic only."""
import random
import sys, pathlib
from datetime import datetime, timezone
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'research' / 'capture_telemetry'))
import exit_wait as ew  # noqa: E402

FILL = 1_000_000
DUE = FILL + 900_000
P = dict(side=1, qty=10., filled_at=FILL, exit_due=DUE)
ID = ('V3', 'ATUSDT', 'ATUSDT:1', FILL)


def q(t, bid=1.0, ask=1.001, bq=100., aq=100., **kw):
    d = dict(time=t, bidPrice=bid, askPrice=ask, bidQty=bq, askQty=aq); d.update(kw); return d


def ms(s): return int(datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(timezone.utc).timestamp() * 1000)


def total(r): return sum(sum(b.values()) for b in r['ms'].values())


def reg(tr, key='A', leg='V3', ident=ID, **kw):
    bot, sym, fid, fill = ident
    return tr.register(key, bot=bot, symbol=sym, fill_id=fid, filled_at=fill, qty=10., side=1, leg=leg,
                       exit_due=(fill + 900_000 if leg == 'V3' else None), **kw)


def test_first_regression_real_AT_V4_before_due_gap():
    """MAJOR 1: V4 fill 06:00:15.533Z, R3 close 06:45:17.310Z, 16m59s gap — measured from the fill, no due."""
    fill, close = ms('2026-12-30T06:00:15.533Z'), ms('2026-12-30T06:45:17.310Z')
    g0 = close - (16 * 60 + 59) * 1000
    ident = ('V4', 'ATUSDT', 'ATUSDT:v4', fill)
    tr = ew.ExitWaitTracker(); reg(tr, 'AT', 'V4', ident)
    t = fill + 5_000; recs = []
    while t < g0: recs.append(t); t += 5_000
    recs += [g0, close]
    for r_ms in recs:
        assert tr.observe('AT', ident, q(r_ms - 300), r_ms, commit_ms=r_ms + 2) == 'accepted'
    r = tr.finalize('AT', close)
    assert r is not None and list(r['ms']) == ['post_fill'] and r['exit_due'] is None
    assert r['total_ms'] == close - fill == 2_701_777 and total(r) == r['total_ms']
    assert r['max_gap_ms'] == 1_019_000
    b = r['ms']['post_fill']
    assert b['gap_unknown'] == 1_019_000 - ew.CAP_MS and b['loop_delay'] == 0     # no dispatch time -> UNKNOWN, not stall
    assert b['awaiting_first_tick'] == 5_000 and r['incomplete']


def test_zero_attempts_stay_in_denominator():
    """MAJOR 2: registered position without any receipt is not None and its time is unknown."""
    tr = ew.ExitWaitTracker(); reg(tr)
    r = tr.finalize('A', DUE + 900_000)
    assert r['attempts'] == 0 and r['incomplete'] and total(r) == r['total_ms'] == 1_800_000
    assert r['ms']['pre_due']['awaiting_first_tick'] == ew.CAP_MS
    assert r['ms']['pre_due']['unobserved'] == 900_000 - ew.CAP_MS and r['ms']['post_due']['unobserved'] == 900_000
    agg = tr.aggregate([r], DUE + 900_000)
    assert agg['legs']['V3']['positions'] == 1 and agg['legs']['V3']['never_accepted'] == 1


def test_capacity_loss_in_positions_and_time():
    tr = ew.ExitWaitTracker(max_positions=2)
    for i, k in enumerate('ABC'):
        reg(tr, k, ident=('V3', k, f'{k}:1', FILL + i))
    assert len(tr.pos) == 2 and tr.lost_positions == 1
    cohort = tr.finalize_all(FILL + 10_000)
    assert {r['status'] for r in cohort} == {'open_at_cut'} and all(r['incomplete'] for r in cohort)
    agg = tr.aggregate(cohort, FILL + 10_000)
    assert agg['lost_positions'] == 1 and agg['lost_ms_upper_bound'] == 10_000 - 2
    assert agg['legs']['V3']['positions'] == 2


def test_carry_in_after_restart():
    tr = ew.ExitWaitTracker(); reg(tr, start_ms=FILL + 60_000)
    tr.observe('A', ID, q(FILL + 64_000), FILL + 65_000, commit_ms=FILL + 65_001)
    r = tr.finalize('A', FILL + 65_000)
    assert r['carry_in'] and r['incomplete'] and r['ms']['pre_due']['carry_in_unknown'] == 60_000
    assert total(r) == r['total_ms'] == 65_000


def test_cut_before_last_receipt_rejected_and_kept():
    tr = ew.ExitWaitTracker(); reg(tr)
    tr.observe('A', ID, q(FILL + 9_000), FILL + 10_000)
    with pytest.raises(ValueError): tr.finalize('A', FILL + 9_999)
    with pytest.raises(ValueError): tr.finalize_all(FILL + 9_999)
    assert 'A' in tr.pos and tr.cut_rejected == 2
    assert tr.finalize('A', FILL + 10_000)['total_ms'] == 10_000


def test_identity_validated():
    tr = ew.ExitWaitTracker(); reg(tr)
    assert tr.observe('A', ('V3', 'ATUSDT', 'ATUSDT:2', FILL), q(FILL + 4_000), FILL + 5_000) is None
    assert reg(tr, ident=('V3', 'ATUSDT', 'ATUSDT:2', FILL)) is False
    assert tr.identity_mismatch == 2 and tr.pos['A']['attempts'] == 0


def test_quote_ok_is_not_accepted_exit():
    """MAJOR 3: due gate on source ts and commit-time revalidation."""
    E = DUE
    assert ew.classify(P, q(E - 1), E + 1, commit_ms=E + 2) == 'accepted_src_before_due'   # live needs q.at >= due
    assert ew.classify(P, q(E), E + 1, commit_ms=E + 2) == 'accepted'
    assert ew.classify(P, q(E - 23_999), E + 1_000) == 'quote_ok_commit_unknown'
    assert ew.classify(P, q(E - 23_999), E + 1_000, commit_ms=E + 1_002) == 'commit_rejected'  # age 25 001 at commit
    assert ew.classify(P, q(E + 100), E + 1_000, commit_ms=E + 1_000 + ew.STALE_EXIT_MS + 1) == 'commit_rejected'
    assert ew.classify(P, q(E - 1), E + 1, commit_ms=E + 2, leg='V4') == 'accepted'        # V4: no due gate


def test_classify_observation_classes():
    now = FILL + 1000
    assert ew.classify(P, None, now) == 'no_quote'
    assert ew.classify(P, q(now), now, fetch_ok=False) == 'transport'
    assert ew.classify(P, q(now + 1), now) == 'future'
    assert ew.classify(P, q(now - ew.MAX_QUOTE_AGE - 1), now) == 'stale'
    assert ew.classify(P, q(now, bid=1.002, ask=1.001), now) == 'malformed'
    assert ew.classify(P, q(now, bid=float('nan')), now) == 'malformed'
    assert ew.classify(P, q(now, bq=5.), now) == 'depth'
    assert ew.classify(dict(P, side=-1), q(now, bq=5.), now) == 'quote_ok_commit_unknown'
    assert ew.classify(P, q(FILL), FILL + 10) == 'pre_fill'
    assert ew.classify(P, q(now, ct=1, lot=0, min=1), now) == 'malformed'


def test_60s_gap_unknown_without_dispatch_split_with_dispatch():
    IB = ('V3', 'B', 'B:1', FILL)
    tr = ew.ExitWaitTracker(); reg(tr); reg(tr, 'B', ident=IB)
    tr.observe('A', ID, q(FILL + 4_000), FILL + 5_000); tr.observe('B', IB, q(FILL + 4_000), FILL + 5_000)
    tr.observe('A', ID, q(FILL + 64_000), FILL + 65_000)
    tr.observe('B', IB, q(FILL + 64_000), FILL + 65_000, dispatch_ms=FILL + 40_000)
    a = tr.finalize('A', FILL + 65_000)['ms']['pre_due']; b = tr.finalize('B', FILL + 65_000)['ms']['pre_due']
    assert a['gap_unknown'] == 52_500 and a['loop_delay'] == 0
    assert b['gap_unknown'] == 0 and b['loop_delay'] == 40_000 - 5_000 - 7_500 and b['request_wait'] == 25_000


def test_invalid_quote_15m_after_due_never_accepted():
    tr = ew.ExitWaitTracker(); reg(tr)
    t = FILL
    while t < DUE + 15 * 60_000:
        t += 5_000
        assert tr.observe('A', ID, q(t + 1), t, commit_ms=t + 1) == 'future'
    r = tr.finalize('A', t)
    assert r['first_accepted_ms'] is None and r['wait_after_due_to_accepted_ms'] is None
    assert r['ms']['post_due']['future'] == 15 * 60_000 and total(r) == r['total_ms']


def test_delayed_valid_quote_counts_from_receipt_and_due_split():
    tr = ew.ExitWaitTracker(); reg(tr)
    for t in range(FILL + 5_000, DUE + 20_000, 5_000):
        tr.observe('A', ID, q(t - 30_000), t)                              # stale everywhere
    assert tr.observe('A', ID, q(DUE + 1_000), DUE + 20_000, commit_ms=DUE + 20_001) == 'accepted'
    r = tr.finalize('A', DUE + 20_000)
    assert r['wait_after_due_to_accepted_ms'] == 20_000 and r['ms']['post_due']['stale'] == 20_000
    assert r['ms']['post_due']['accepted'] == 0 and total(r) == r['total_ms']


def test_clock_regression_ignored_and_counted():
    tr = ew.ExitWaitTracker(); reg(tr)
    tr.observe('A', ID, q(FILL + 5_000), FILL + 6_000)
    assert tr.observe('A', ID, q(FILL + 4_000), FILL + 4_000) is None
    assert tr.observe('A', ID, q(FILL + 6_000), FILL + 6_000) is None
    r = tr.finalize('A', FILL + 6_000)
    assert r['clock_regressions'] == 2 and r['attempts'] == 1 and total(r) == r['total_ms']


def test_random_sequences_partition_exactly():
    rng = random.Random(7)
    tr = ew.ExitWaitTracker()
    for i in range(300):
        leg = rng.choice(ew.LEGS); ident = (leg, f'S{i}', f'S{i}:1', FILL); key = f'S{i}'
        reg(tr, key, leg, ident, start_ms=FILL + rng.choice((0, 0, 30_000)))
        t = tr.pos[key]['start_ms']
        for _ in range(rng.randint(0, 400)):
            t += rng.choice((1, 4_000, 5_000, 6_000, 9_000, 60_000))
            src = t + rng.choice((-40_000, -1_000, 0, 1))
            tr.observe(key, ident, rng.choice((None, q(src), q(src, bq=1.))), t, fetch_ok=rng.random() > .1,
                       commit_ms=rng.choice((None, t + 1, t + 6_000)), dispatch_ms=rng.choice((None, t - 2_000)))
        r = tr.finalize(key, t + rng.randint(0, 100_000))
        assert total(r) == r['total_ms'] and all(v >= 0 for b in r['ms'].values() for v in b.values())
        if leg == 'V3':
            assert sum(r['ms']['pre_due'].values()) == min(r['total_ms'], 900_000)
    assert tr.pos == {}
