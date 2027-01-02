"""Offline testy USDT_TRON_FLOW_1D krok 0c (research/usdt_tron_flow_step0c/PROTOCOL_0C.md). Bez sítě, bez výnosů."""
import gzip
import importlib.util
import json
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'research', 'usdt_tron_flow_step0c')


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(D, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


A = _load('usdt_tron_0c_audit', 'audit_0c.py')
R = _load('usdt_tron_0c_recount', 'recount_0c.py')
S0, C = A.load_step0()
T0, T1 = A.BASE_T
OLD = 'TOLDOWNERxxxxxxxxxxxxxxxxxxxxxxxxx'


def test_issuer_first_seen_pit():
    fs = A.issuer_first_seen([{'ts': 200, 'caller': OLD}, {'ts': 100, 'caller': OLD}, {'ts': 50, 'caller': T1},
                              {'ts': 300, 'caller': None}])
    assert fs == {T0: 0, T1: 0, OLD: 100}
    assert A.treasury_at(fs, 99) == {T0, T1}
    assert A.treasury_at(fs, 100) == {T0, T1, OLD}


def test_old_owner_to_treasury_not_counted_after_first_issue():
    fs = {T0: 0, T1: 0, OLD: 1_600_000_000}
    ts0, ts1 = 1_599_000_000, 1_600_100_000
    evs = [{'kind': 'transfer', 'from': OLD, 'to': T0, 'amount': '7000000', 'ts': ts0, 'tx': 'a'},   # před PIT: −7
           {'kind': 'transfer', 'from': OLD, 'to': T0, 'amount': '5000000', 'ts': ts1, 'tx': 'b'},   # po: T↔T 0
           {'kind': 'transfer', 'from': OLD, 'to': 'TX', 'amount': '2000000', 'ts': ts1, 'tx': 'c'}]  # po: +2
    x = A.daily_pit(C, evs, fs)
    d0, d1 = C.day_of(ts0), C.day_of(ts1)
    assert abs(x[d0] + 7.0) < 1e-9 and abs(x[d1] - 2.0) < 1e-9
    r = R.net_flows_pit(evs, fs)
    assert abs(r[d0.toordinal()] + 7.0) < 1e-9 and abs(r[d1.toordinal()] - 2.0) < 1e-9


def test_daily_pit_equals_recount_on_random_events():
    rnd = random.Random(11)
    addrs = [T0, T1, OLD, 'TNEW2', R.R.ZERO, 'TA', 'TB']
    fs = {T0: 0, T1: 0, OLD: 1_580_000_000, 'TNEW2': 1_700_000_000}
    evs = []
    for i in range(3000):
        ts = rnd.randint(1_546_300_000, 1_764_400_000)
        if rnd.random() < 0.1:
            evs.append({'kind': 'dbf', 'user': rnd.choice(addrs), 'amount': str(rnd.randint(1, 10**12)), 'ts': ts, 'tx': f't{i}'})
        else:
            evs.append({'kind': 'transfer', 'from': rnd.choice(addrs), 'to': rnd.choice(addrs),
                        'amount': str(rnd.randint(1, 10**12)), 'ts': ts, 'tx': f't{i}'})
    a = A.daily_pit(C, A.merge_events(evs, evs[:500]), fs)        # duplicity se počítají jednou
    r = R.net_flows_pit(evs + evs[:500], fs)
    assert len(a) == len(r)
    for d, v in a.items():
        assert abs(r[d.toordinal()] - v) < 1e-6


def test_daily_pit_with_base_equals_frozen_core_daily():
    rnd = random.Random(5)
    evs = [{'kind': 'transfer', 'from': rnd.choice([T0, T1, 'TA', C.TRON_ZERO]), 'to': rnd.choice([T0, T1, 'TB', C.TRON_ZERO]),
            'amount': str(rnd.randint(1, 10**10)), 'ts': rnd.randint(1_546_300_000, 1_764_400_000), 'tx': f'u{i}'}
           for i in range(1000)]
    fs = {T0: 0, T1: 0}
    assert A.daily_pit(C, evs, fs) == C.daily(evs, set(A.BASE_T), C.TRON_ZERO)


def test_pregate():
    ok = {'n_issue_events': 5, 'callers_unresolved': 0}
    assert A.pregate(ok, {'gap_months': []}) is None
    assert A.pregate({'n_issue_events': 0, 'callers_unresolved': 0}, {'gap_months': []}) == 'DATA_BLOCKED'
    assert A.pregate({'n_issue_events': 5, 'callers_unresolved': 1}, {'gap_months': []}) == 'DATA_BLOCKED'
    assert A.pregate(ok, {'gap_months': [f'{T0}:2019-05']}) == 'DATA_BLOCKED'
    assert A.pregate({}, {}) == 'DATA_BLOCKED'


def test_reproduces_step0_with_base_mapping():
    """Se základní mapou a bez extra událostí musí 0c stroj dát přesně výsledek kroku 0 (frozen run/step0.json)."""
    ev = json.loads(gzip.decompress(open(os.path.join(ROOT, S0.EVENTS[0]), 'rb').read()))
    x = A.daily_pit(C, A.merge_events(ev, []), {T0: 0, T1: 0})
    ll = {'TRON': C.parse_llama(json.loads(gzip.decompress(open(os.path.join(ROOT, S0.LLAMA[0]), 'rb').read())))}
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        res, _ = C.analyze({'TRON': x}, C.load_btc(), ll, C.step0_true_days())
    finally:
        os.chdir(cwd)
    ref = json.load(open(os.path.join(ROOT, 'research', 'usdt_tron_flow_step0', 'run', 'step0.json')))
    for k in ('episodes', 'episodes_hold', 'true', 'valid', 'rho_r1', 'rho_r7'):
        assert res[k] == ref[k], k
    assert res['mapping']['TRON'] == {k: ref['mapping']['TRON'][k] for k in res['mapping']['TRON']}
