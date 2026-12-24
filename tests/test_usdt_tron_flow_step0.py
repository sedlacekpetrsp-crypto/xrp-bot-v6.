"""Offline testy USDT_TRON_FLOW_1D krok 0 (research/usdt_tron_flow_step0/PROTOCOL.md). Syntetika, bez sítě, bez výnosů."""
import importlib.util
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'research', 'usdt_tron_flow_step0')


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(D, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


A = _load('usdt_tron_audit', 'audit_tron.py')
R = _load('usdt_tron_recount', 'recount_tron.py')
C = A.load_core()
TR = list(R.T)


def _res(**kw):
    base = {'coverage': 1.0, 'valid': 2000, 'n_rho': 2000, 'episodes': 400, 'episodes_hold': 100,
            'rho_r1': 0.1, 'rho_r7': 0.2, 'mapping': {'TRON': {'corr': 0.95, 'rel_err': 0.02, 'months': 90}}}
    base.update(kw)
    return base


def test_core_frozen_sha_checked():
    assert C.GATE_EPI_TOTAL == 300 and C.GATE_EPI_HOLD == 75 and C.RHO_MAX == 0.5 and C.MIN_MAP_CORR == 0.80


def test_gate_order_and_thresholds():
    assert A.gate(_res(), C) == 'GO_PERF_PROTOCOL'
    assert A.gate(_res(coverage=0.89), C) == 'DATA_BLOCKED'
    assert A.gate(_res(n_rho=1799), C) == 'DATA_BLOCKED'
    assert A.gate(_res(mapping={'TRON': {'corr': 0.79, 'rel_err': 0.0, 'months': 90}}), C) == 'MAPPING_SUSPECT'
    assert A.gate(_res(mapping={'TRON': {'corr': 0.99, 'rel_err': -0.11, 'months': 90}}), C) == 'MAPPING_SUSPECT'
    assert A.gate(_res(mapping={'TRON': {'corr': 0.99, 'rel_err': 0.10, 'months': 90}}), C) == 'GO_PERF_PROTOCOL'
    assert A.gate(_res(mapping={'TRON': {'corr': 0.99, 'rel_err': 0.0, 'months': 59}}), C) == 'MAPPING_SUSPECT'
    assert A.gate(_res(mapping={'TRON': {'corr': None, 'rel_err': 0.0, 'months': 90}}), C) == 'MAPPING_SUSPECT'
    # mapa má přednost před silou, síla před překryvem
    assert A.gate(_res(episodes=10, mapping={'TRON': {'corr': 0.5, 'rel_err': 0, 'months': 90}}), C) == 'MAPPING_SUSPECT'
    assert A.gate(_res(episodes=299), C) == 'POWER_NO-GO'
    assert A.gate(_res(episodes_hold=74), C) == 'POWER_NO-GO'
    assert A.gate(_res(episodes=10, rho_r1=0.9), C) == 'POWER_NO-GO'
    assert A.gate(_res(rho_r7=-0.5), C) == 'NO-GO_OVERLAP'


def test_recount_flows_equal_core_on_random_events():
    rnd = random.Random(7)
    addrs = TR + [R.ZERO, 'TA', 'TB', 'TC']
    evs = []
    for i in range(3000):
        ts = rnd.randint(1_546_300_000, 1_764_400_000)
        if rnd.random() < 0.1:
            evs.append({'kind': 'dbf', 'user': rnd.choice(addrs), 'amount': str(rnd.randint(1, 10**12)), 'ts': ts, 'tx': f't{i}'})
        else:
            evs.append({'kind': 'transfer', 'from': rnd.choice(addrs), 'to': rnd.choice(addrs),
                        'amount': str(rnd.randint(1, 10**12)), 'ts': ts, 'tx': f't{i}'})
    core = C.daily(evs, set(TR), C.TRON_ZERO)
    rec = R.net_flows(evs)
    assert len(core) == len(rec)
    for d, v in core.items():
        assert abs(rec[d.toordinal()] - v) < 1e-6


def test_treasury_transfer_semantics():
    t, o = TR
    ts = 1_600_000_000
    evs = [{'kind': 'transfer', 'from': R.ZERO, 'to': t, 'amount': '5000000', 'ts': ts, 'tx': 'a'},   # mint do T: 0
           {'kind': 'transfer', 'from': t, 'to': 'TX', 'amount': '3000000', 'ts': ts, 'tx': 'b'},     # T → klient: +3
           {'kind': 'transfer', 'from': 'TY', 'to': o, 'amount': '1000000', 'ts': ts, 'tx': 'c'},     # klient → T: −1
           {'kind': 'transfer', 'from': t, 'to': o, 'amount': '9000000', 'ts': ts, 'tx': 'd'},        # T ↔ T: 0
           {'kind': 'dbf', 'user': 'TZ', 'amount': '500000', 'ts': ts, 'tx': 'e'}]                    # DBF mimo T: −0,5
    day = R.datetime.fromtimestamp(ts + 1800, tz=R.timezone.utc).date().toordinal()
    assert abs(R.net_flows(evs)[day] - 1.5) < 1e-9


def test_quantile_matches_core():
    rnd = random.Random(3)
    for _ in range(50):
        v = [rnd.gauss(0, 1) for _ in range(rnd.randint(300, 365))]
        assert abs(R.quant(v, 80.0) - C.pct_linear(v, 80.0)) < 1e-12


def test_identity_stats_counts_collisions():
    evs = [{'tx': 'a', 'from': 'x', 'to': 'y', 'amount': '1', 'kind': 'transfer'},
           {'tx': 'a', 'from': 'x', 'to': 'y', 'amount': '1', 'kind': 'transfer'},
           {'tx': 'a', 'from': 'x', 'to': 'z', 'amount': '1', 'kind': 'transfer'},
           {'tx': 'b', 'from': 'x', 'to': 'y', 'amount': '1', 'kind': 'transfer'}]
    s = A.identity_stats(evs)
    assert s == {'events': 4, 'tx_with_multi_events': 1, 'duplicate_key_events': 1, 'events_without_tx': 0}
