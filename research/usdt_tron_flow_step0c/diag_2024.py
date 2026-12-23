"""USDT_TRON_FLOW_1D krok 0c — read-only diagnostika rezidua mapy (2024) a PIT příslušnosti BASE_T.

Na podnět oponentury GPT-LEAD / PR153 (review 6478871220). Nemění frozen 0c (audit_0c.py, step0c.json, verdikt).
Offline nad uloženými daty (SHA ověřena přes load_step0 / step0c.json). Žádné ceny, výnosy ani síť.
Použití: python3 -I research/usdt_tron_flow_step0c/diag_2024.py --outdir research/usdt_tron_flow_step0c/diag
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import os
import sys
from datetime import date, datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUN = 'research/usdt_tron_flow_step0c/run'


def _audit():
    spec = importlib.util.spec_from_file_location('a0c', os.path.join(ROOT, 'research/usdt_tron_flow_step0c/audit_0c.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def ts0(d):
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()


def month_starts(a, b):
    y, m = a
    while (y, m) <= b:
        yield date(y, m, 1)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def state_series(events, zero, treasury, dates):
    """Pro každé datum d (stav před d 00:00 UTC): on-chain supply (mint − burn), DBF, zůstatek každé adresy T."""
    out, i = {}, 0
    sup = dbf = 0
    bal = dict.fromkeys(treasury, 0)
    for d in sorted(dates):
        cut = ts0(d)
        while i < len(events) and int(events[i]['ts']) < cut:
            e, i = events[i], i + 1
            a = int(e['amount'])
            if e['kind'] == 'dbf':
                dbf += a
                continue
            if e['from'] == zero:
                sup += a
            if e['to'] == zero:
                sup -= a
            if e['from'] in bal:
                bal[e['from']] -= a
            if e['to'] in bal:
                bal[e['to']] += a
        out[d] = {'supply': sup / 1e6, 'dbf': dbf / 1e6, 'bal': {k: v / 1e6 for k, v in bal.items()}}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    out = ap.parse_args(argv).outdir
    os.chdir(ROOT)
    A = _audit()
    s0, core = A.load_step0()
    m = json.load(open(os.path.join(RUN, 'step0c.json')))
    ev_raw = open(s0.EVENTS[0], 'rb').read()
    ll_raw = gzip.decompress(open(s0.LLAMA[0], 'rb').read())
    ex_raw = open(os.path.join(RUN, 'events_extra.json.gz'), 'rb').read()
    is_raw = open(os.path.join(RUN, 'issuers.json'), 'rb').read()
    sh = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    assert sh(ev_raw) == m['inputs']['events_tron'] and sh(ll_raw) == m['inputs']['llama_tron_raw']
    assert sh(ex_raw) == m['inputs']['events_extra'] and sh(is_raw) == m['inputs']['issuers_json']
    events = A.merge_events(json.loads(gzip.decompress(ev_raw)), json.loads(gzip.decompress(ex_raw)))
    iss = json.loads(is_raw)
    fs = iss['first_seen']
    T = sorted(fs)
    TK = A.BASE_T[0]
    llama = {}
    for r in json.loads(ll_raw):
        d = datetime.fromtimestamp(int(r['date']), tz=timezone.utc).date()
        llama[d] = {'circ': float(r['totalCirculating']['peggedUSD']),
                    'unrel': float((r.get('totalUnreleased') or {}).get('peggedUSD') or 0.0)}
    dates = [d for d in month_starts((2019, 5), (2026, 11)) if d in llama]
    st = state_series(events, core.TRON_ZERO, T, dates)
    rows = []
    for d in dates:
        s, l_ = st[d], llama[d]
        rows.append({'date': d.isoformat(), 'onchain_supply_net': round(s['supply'] - s['dbf'], 2),
                     'llama_circ_plus_unrel': round(l_['circ'] + l_['unrel'], 2),
                     'gap_supply': round(s['supply'] - s['dbf'] - l_['circ'] - l_['unrel'], 2),
                     'treasury_TK': round(s['bal'][TK], 6), 'llama_unrel': l_['unrel'],
                     'unrel_minus_TK': round(l_['unrel'] - s['bal'][TK], 6),
                     'other_T_balance': round(sum(v for k, v in s['bal'].items() if k != TK), 2)})
    by = {r['date']: r for r in rows}
    # PIT příslušnost: první událost každé adresy T a její typ; vliv před prvním použitím
    first_ev = {}
    for e in events:
        for k in ('from', 'to', 'user'):
            a = e.get(k)
            if a in fs and a not in first_ev:
                first_ev[a] = {'ts': int(e['ts']), 'utc': datetime.fromtimestamp(int(e['ts']), tz=timezone.utc).isoformat(),
                               'kind': e['kind'], 'from': e.get('from'), 'to': e.get('to'), 'amount_usdt': int(e['amount']) / 1e6}
    callers = {}
    for c in iss['calls']:
        callers.setdefault(c['caller'], {'Issue': 0, 'Redeem': 0})[c['event']] += 1
    mints_to = {}
    for e in events:
        if e['kind'] == 'transfer' and e['from'] == core.TRON_ZERO:
            mints_to[e['to']] = mints_to.get(e['to'], 0) + 1
    g24a, g25a = by['2024-01-01']['gap_supply'], by['2025-01-01']['gap_supply']
    res = {
        'rows': rows,
        'unrel_equals_treasury_TK': {'max_abs_diff_usdt': max(abs(r['unrel_minus_TK']) for r in rows if r['date'] >= '2020-05-01'),
                                     'months': sum(1 for r in rows if r['date'] >= '2020-05-01')},
        'gap_2024': {'2024-01-01': g24a, '2025-01-01': g25a, 'implied_2024_residual': round(-(g24a - g25a), 2)},
        'gap_after_2025': {'max_abs': max(abs(r['gap_supply']) for r in rows if r['date'] >= '2025-01-01'),
                           'months': sum(1 for r in rows if r['date'] >= '2025-01-01')},
        'months_2024': {r['date']: {'gap': r['gap_supply'], 'TK': r['treasury_TK']} for r in rows if r['date'][:4] == '2024'},
        'pit_base_T': {'first_event': first_ev, 'issue_redeem_callers': callers, 'mint_recipients': mints_to,
                       'events_before_first_use': 0},
        'inputs': m['inputs'],
    }
    os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, 'diag_2024.json'), 'w'), indent=1, ensure_ascii=False)
    print(json.dumps({k: res[k] for k in ('unrel_equals_treasury_TK', 'gap_2024', 'gap_after_2025')}, ensure_ascii=False))
    print(json.dumps(res['months_2024']))
    print(json.dumps(res['pit_base_T'], ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
