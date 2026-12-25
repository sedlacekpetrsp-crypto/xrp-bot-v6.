"""USDT_TRON_FLOW_1D krok 0c: nezávislý přepočet (bez numpy, bez importu audit.py / audit_tron.py / audit_0c.py).

Statistické pomocné funkce bere z frozen recount_tron.py kroku 0 (SHA ověřena; ten sám jádro 0b neimportuje).
Použití: python3 -I research/usdt_tron_flow_step0c/recount_0c.py --outdir DIR → DIR/recount.json; MISMATCH ⇒ exit 1.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import os
import sys
from datetime import date, datetime, timezone
from math import log

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RT = 'research/usdt_tron_flow_step0/recount_tron.py'
RT_SHA = 'ea4b070a40ddf9f18570b32f4271ae9dded487bead613e6630b82b5edafe4e56'


def load_rt():
    raw = open(os.path.join(ROOT, RT), 'rb').read()
    assert hashlib.sha256(raw).hexdigest() == RT_SHA, 'INVALID_RUN: recount_tron.py změněn'
    spec = importlib.util.spec_from_file_location('rt0', os.path.join(ROOT, RT))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


R = load_rt()


def net_flows_pit(events, first_seen):
    """Denní ΔC s dobovou množinou T(ts) = {a: first_seen[a] ≤ ts}; duplicitní klíče se počítají jednou."""
    net = dict.fromkeys(range(R.D0, R.D1 + 1), 0)
    seen = set()
    for e in events:
        k = (e.get('kind'), e.get('tx'), e.get('from'), e.get('to'), e.get('user'), str(e.get('amount')))
        if k in seen:
            continue
        seen.add(k)
        ts = int(e['ts'])
        o = datetime.fromtimestamp(ts + 1800, tz=timezone.utc).date().toordinal()
        if o not in net:
            continue
        a = int(e['amount'])

        def inT(addr):
            return addr in first_seen and first_seen[addr] <= ts
        if e['kind'] == 'dbf':
            if not inT(e.get('user')):
                net[o] -= a
            continue
        s, d = inT(e['from']), inT(e['to'])
        if e['from'] == R.ZERO:
            net[o] += 0 if d else a
        elif e['to'] == R.ZERO:
            net[o] -= 0 if s else a
        elif s and not d:
            net[o] += a
        elif d and not s:
            net[o] -= a
    return {o: v / 1e6 for o, v in net.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    out = ap.parse_args(argv).outdir
    os.chdir(ROOT)
    m = json.load(open(os.path.join(out, 'step0c.json')))
    inp = m['inputs']
    ev_raw, ll_raw, b_raw = open(R.EV, 'rb').read(), gzip.decompress(open(R.LL, 'rb').read()), open(R.BTC, 'rb').read()
    ex_raw = open(os.path.join(out, 'events_extra.json.gz'), 'rb').read()
    is_raw = open(os.path.join(out, 'issuers.json'), 'rb').read()
    for raw, key in ((ev_raw, 'events_tron'), (ll_raw, 'llama_tron_raw'), (b_raw, 'btc'), (ex_raw, 'events_extra'),
                     (is_raw, 'issuers_json')):
        assert hashlib.sha256(raw).hexdigest() == inp[key], key
    fs = {a: int(t) for a, t in json.loads(is_raw)['first_seen'].items()}
    x = net_flows_pit(json.loads(gzip.decompress(ev_raw)) + json.loads(gzip.decompress(ex_raw)), fs)
    c = {}
    for ln in gzip.decompress(b_raw).decode().splitlines():
        d, v = ln.split(',')
        c[date.fromisoformat(d).toordinal()] = float(v)
    st = {}
    for o in range(R.P0, R.P1 + 1):
        h = [x[o - k] for k in range(2, 367) if o - k in x]
        st[o] = None if (o - 1 not in x or len(h) < 300) else (x[o - 1] > 0 and x[o - 1] >= R.quant(h, 80.0))
    ep = eph = 0
    prev = None
    for o in range(R.P0, R.P1 + 1):
        if st[o] is None:
            continue
        if st[o] and prev is False:
            ep += 1
            eph += o > R.DEV
        prev = st[o]
    a, b1, b7 = [], [], []
    for o in range(R.P0, R.P1 + 1):
        if st[o] is None or any(k not in c for k in (o - 1, o - 2, o - 8)):
            continue
        a.append(x[o - 1])
        b1.append(log(c[o - 1] / c[o - 2]))
        b7.append(log(c[o - 1] / c[o - 8]))
    ra = R.ranks(a)
    lvl = {}
    for r in json.loads(ll_raw):
        try:
            lvl[datetime.fromtimestamp(int(r['date']), tz=timezone.utc).date()] = float(r['totalCirculating']['peggedUSD'])
        except (KeyError, TypeError, ValueError):
            pass
    on, ll = [], []
    for y, mo in R.months():
        ny, nm = (y + 1, 1) if mo == 12 else (y, mo + 1)
        s0, s1 = lvl.get(date(y, mo, 1)), lvl.get(date(ny, nm, 1))
        if s0 is None or s1 is None:
            continue
        on.append(sum(x[o] for o in range(date(y, mo, 1).toordinal(), date(ny, nm, 1).toordinal())))
        ll.append(s1 - s0)
    rec = {'valid': sum(1 for s in st.values() if s is not None), 'true': sum(1 for s in st.values() if s),
           'episodes': ep, 'episodes_hold': eph, 'n_rho': len(a),
           'rho_r1': round(R.corr(ra, R.ranks(b1)), 9), 'rho_r7': round(R.corr(ra, R.ranks(b7)), 9),
           'map_months': len(on), 'map_corr': round(R.corr(on, ll), 6),
           'map_rel_err': round((sum(on) - sum(ll)) / abs(sum(ll)), 6)}
    mp = m['mapping']['TRON']
    ok = all(rec[k] == m[k] for k in ('valid', 'true', 'episodes', 'episodes_hold', 'n_rho')) \
        and all(abs(rec[k] - m[k]) <= 1e-9 for k in ('rho_r1', 'rho_r7')) \
        and rec['map_months'] == mp['months'] and abs(rec['map_corr'] - mp['corr']) <= 1e-6 \
        and abs(rec['map_rel_err'] - mp['rel_err']) <= 1e-6
    rec['match'] = 'MATCH' if ok else 'MISMATCH'
    json.dump(rec, open(os.path.join(out, 'recount.json'), 'w'), indent=1)
    print(json.dumps(rec))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
