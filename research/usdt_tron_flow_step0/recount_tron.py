"""USDT_TRON_FLOW_1D krok 0: nezávislý přepočet (bez numpy, bez importu audit.py/audit_tron.py) z uložených surových dat.

Použití: python3 -I research/usdt_tron_flow_step0/recount_tron.py --outdir DIR → DIR/recount.json; MISMATCH ⇒ exit 1.
"""
import argparse
import gzip
import hashlib
import json
import os
import sys
from datetime import date, datetime, timezone
from math import floor, log, sqrt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EV = 'research/usdt_mint_flow_step0b/run/events_tron.json.gz'
LL = 'research/usdt_mint_flow_step0b/run/llama_tron.json.gz'
BTC = 'research/usdt_mint_flow_step0/run/btc_1d.csv.gz'
T = {'TKHuVq1oKVruCGLvqVexFs6dawKv6fQgFs', 'TBPxhVAsuzoFnKyXtc1o2UySEydPHgATto'}
ZERO = 'T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb'
D0, D1 = date(2019, 1, 1).toordinal(), date(2026, 11, 30).toordinal()
P0, P1, DEV = date(2020, 1, 1).toordinal(), date(2026, 11, 30).toordinal(), date(2024, 12, 31).toordinal()


def net_flows(events):
    net = dict.fromkeys(range(D0, D1 + 1), 0)
    for e in events:
        o = datetime.fromtimestamp(int(e['ts']) + 1800, tz=timezone.utc).date().toordinal()
        if o not in net:
            continue
        a = int(e['amount'])
        if e['kind'] == 'dbf':
            if e.get('user') not in T:
                net[o] -= a
            continue
        s, d = e['from'] in T, e['to'] in T
        if e['from'] == ZERO:
            net[o] += 0 if d else a
        elif e['to'] == ZERO:
            net[o] -= 0 if s else a
        elif s and not d:
            net[o] += a
        elif d and not s:
            net[o] -= a
    return {o: v / 1e6 for o, v in net.items()}


def quant(v, q):
    v = sorted(v)
    p = (len(v) - 1) * q / 100.0
    i = floor(p)
    j = min(i + 1, len(v) - 1)
    return v[i] + (p - i) * (v[j] - v[i])


def ranks(a):
    o = sorted(range(len(a)), key=a.__getitem__)
    r, k = [0.0] * len(a), 0
    while k < len(o):
        m = k
        while m + 1 < len(o) and a[o[m + 1]] == a[o[k]]:
            m += 1
        for t in o[k:m + 1]:
            r[t] = (k + m) / 2 + 1
        k = m + 1
    return r


def corr(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    return sum((p - ma) * (q - mb) for p, q in zip(a, b)) / sqrt(
        sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))


def months():
    y, m = 2019, 2
    while (y, m) <= (2026, 11):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    out = ap.parse_args(argv).outdir
    os.chdir(ROOT)
    main_res = json.load(open(os.path.join(out, 'step0.json')))
    inp = main_res['inputs']
    ev_raw, ll_raw, b_raw = open(EV, 'rb').read(), gzip.decompress(open(LL, 'rb').read()), open(BTC, 'rb').read()
    assert hashlib.sha256(ev_raw).hexdigest() == inp['events_tron']
    assert hashlib.sha256(ll_raw).hexdigest() == inp['llama_tron_raw']
    assert hashlib.sha256(b_raw).hexdigest() == inp['btc']
    x = net_flows(json.loads(gzip.decompress(ev_raw)))
    c = {}
    for ln in gzip.decompress(b_raw).decode().splitlines():
        d, v = ln.split(',')
        c[date.fromisoformat(d).toordinal()] = float(v)
    st = {}
    for o in range(P0, P1 + 1):
        h = [x[o - k] for k in range(2, 367) if o - k in x]
        st[o] = None if (o - 1 not in x or len(h) < 300) else (x[o - 1] > 0 and x[o - 1] >= quant(h, 80.0))
    ep = eph = 0
    prev = None
    for o in range(P0, P1 + 1):
        if st[o] is None:
            continue
        if st[o] and prev is False:
            ep += 1
            eph += o > DEV
        prev = st[o]
    a, b1, b7 = [], [], []
    for o in range(P0, P1 + 1):
        if st[o] is None or any(k not in c for k in (o - 1, o - 2, o - 8)):
            continue
        a.append(x[o - 1])
        b1.append(log(c[o - 1] / c[o - 2]))
        b7.append(log(c[o - 1] / c[o - 8]))
    ra = ranks(a)
    # mapa: měsíční změny on-chain vs DefiLlama (S(1. den dalšího měsíce) − S(1. den měsíce))
    lvl = {}
    for r in json.loads(ll_raw):
        try:
            lvl[datetime.fromtimestamp(int(r['date']), tz=timezone.utc).date()] = float(r['totalCirculating']['peggedUSD'])
        except (KeyError, TypeError, ValueError):
            pass
    on, ll = [], []
    for y, m in months():
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        s0, s1 = lvl.get(date(y, m, 1)), lvl.get(date(ny, nm, 1))
        if s0 is None or s1 is None:
            continue
        on.append(sum(x[o] for o in range(date(y, m, 1).toordinal(), date(ny, nm, 1).toordinal())))
        ll.append(s1 - s0)
    rec = {'valid': sum(1 for s in st.values() if s is not None), 'true': sum(1 for s in st.values() if s),
           'episodes': ep, 'episodes_hold': eph, 'n_rho': len(a),
           'rho_r1': round(corr(ra, ranks(b1)), 9), 'rho_r7': round(corr(ra, ranks(b7)), 9),
           'map_months': len(on), 'map_corr': round(corr(on, ll), 6),
           'map_rel_err': round((sum(on) - sum(ll)) / abs(sum(ll)), 6)}
    mp = main_res['mapping']['TRON']
    ok = all(rec[k] == main_res[k] for k in ('valid', 'true', 'episodes', 'episodes_hold', 'n_rho')) \
        and all(abs(rec[k] - main_res[k]) <= 1e-9 for k in ('rho_r1', 'rho_r7')) \
        and rec['map_months'] == mp['months'] and abs(rec['map_corr'] - mp['corr']) <= 1e-6 \
        and abs(rec['map_rel_err'] - mp['rel_err']) <= 1e-6
    rec['match'] = 'MATCH' if ok else 'MISMATCH'
    json.dump(rec, open(os.path.join(out, 'recount.json'), 'w'), indent=1)
    print(json.dumps(rec))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
