"""USDT_TRON_FLOW_1D krok 0: PIT oběh USDT na Tronu — mapa + power + překryv (PROTOCOL.md, FROZEN).

PAPER research only. Offline: znovupoužije frozen jádro research/usdt_mint_flow_step0b/audit.py (SHA ověřena) a uložená
surová data z 0b. Žádné budoucí výnosy, žádný P&L, žádná síť, žádné objednávky.
Použití (z kořene repozitáře):  python3 -I research/usdt_tron_flow_step0/audit_tron.py --outdir research/usdt_tron_flow_step0/run
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORE = 'research/usdt_mint_flow_step0b/audit.py'
CORE_FROZEN = 'research/usdt_mint_flow_step0b/FROZEN.sha256'
EVENTS = ('research/usdt_mint_flow_step0b/run/events_tron.json.gz',
          'f797b86d87e176b60d5c1b15f5d422f6409688a0a454dcbbbe47f667b9f15de1')
LLAMA = ('research/usdt_mint_flow_step0b/run/llama_tron.json.gz',   # SHA rozbalené odpovědi
         '71eb0cd18ce913e640208b3a45ba4c2ab10670543343052912c46159be5672c7')
TREASURY = ['TKHuVq1oKVruCGLvqVexFs6dawKv6fQgFs', 'TBPxhVAsuzoFnKyXtc1o2UySEydPHgATto']
MAX_REL_ERR, MIN_MONTHS = 0.10, 60


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load_core():
    want = {}
    for line in open(os.path.join(ROOT, CORE_FROZEN)):
        h, p = line.split()
        want[p] = h
    raw = open(os.path.join(ROOT, CORE), 'rb').read()
    if sha(raw) != want[CORE]:
        raise RuntimeError('INVALID_RUN: frozen jádro 0b změněno')
    spec = importlib.util.spec_from_file_location('usdt0b_core', os.path.join(ROOT, CORE))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def gate(res, core):
    """Pořadí PROTOCOL §4 (bod 1 INVALID_RUN řeší SHA kontroly a recount_tron.py)."""
    if res['coverage'] < core.MIN_COVERAGE or res['n_rho'] < core.MIN_NRHO_SHARE * res['valid']:
        return 'DATA_BLOCKED'
    m = (res.get('mapping') or {}).get('TRON') or {}
    if m.get('corr') is None or m['corr'] < core.MIN_MAP_CORR or m.get('rel_err') is None \
            or abs(m['rel_err']) > MAX_REL_ERR or m.get('months', 0) < MIN_MONTHS:
        return 'MAPPING_SUSPECT'
    if res['episodes'] < core.GATE_EPI_TOTAL or res['episodes_hold'] < core.GATE_EPI_HOLD:
        return 'POWER_NO-GO'
    if max(abs(res['rho_r1']), abs(res['rho_r7'])) >= core.RHO_MAX:
        return 'NO-GO_OVERLAP'
    return 'GO_PERF_PROTOCOL'


def identity_stats(events):
    per_tx, keys = {}, {}
    for e in events:
        tx = e.get('tx')
        per_tx[tx] = per_tx.get(tx, 0) + 1
        k = (tx, e.get('from'), e.get('to'), e.get('amount'), e.get('kind'))
        keys[k] = keys.get(k, 0) + 1
    return {'events': len(events), 'tx_with_multi_events': sum(1 for v in per_tx.values() if v > 1),
            'duplicate_key_events': sum(v - 1 for v in keys.values() if v > 1),
            'events_without_tx': per_tx.get(None, 0)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    out = ap.parse_args(argv).outdir
    os.chdir(ROOT)
    core = load_core()
    ev_raw = open(EVENTS[0], 'rb').read()
    ll_raw = gzip.decompress(open(LLAMA[0], 'rb').read())
    if sha(ev_raw) != EVENTS[1] or sha(ll_raw) != LLAMA[1]:
        raise RuntimeError('INVALID_RUN: SHA vstupních dat nesouhlasí')
    events = json.loads(gzip.decompress(ev_raw))
    x = core.daily(events, set(TREASURY), core.TRON_ZERO)
    llama = {'TRON': core.parse_llama(json.loads(ll_raw))}
    res, _ = core.analyze({'TRON': x}, core.load_btc(), llama, core.step0_true_days())
    res['verdict_core0b_gate'] = res.pop('verdict')       # 0b gate jen pro srovnání; rozhoduje gate() níže
    res['verdict'] = gate(res, core)
    res['identity'] = identity_stats(events)
    res['inputs'] = {'events_tron': EVENTS[1], 'llama_tron_raw': LLAMA[1], 'btc': core.BTC_SHA,
                     'core_audit_py': sha(open(CORE, 'rb').read())}
    os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, 'step0.json'), 'w'), indent=1, ensure_ascii=False, default=str)
    print(json.dumps(res, ensure_ascii=False, default=str))
    return 0


if __name__ == '__main__':
    sys.exit(main())
