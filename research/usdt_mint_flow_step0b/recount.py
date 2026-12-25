"""USDT_MINT_FLOW krok 0b: nezávislý přepočet (bez numpy, bez importu audit.py) z uložených surových událostí.

Použití: python -I recount.py --outdir DIR   → DIR/recount.json, MATCH/MISMATCH proti DIR/step0b.json.
"""
import argparse
import gzip
import hashlib
import json
from datetime import date, datetime, timezone
from math import log, sqrt, floor

ZERO = {'ETH': '0x' + '0' * 40, 'TRON': 'T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb'}
D0 = date(2019, 1, 1).toordinal()
D1 = date(2026, 11, 30).toordinal()
P0, P1, DEV = date(2020, 1, 1).toordinal(), date(2026, 11, 30).toordinal(), date(2024, 12, 31).toordinal()


def flows(events, T, zero):
    net = {o: 0 for o in range(D0, D1 + 1)}
    for e in events:
        o = datetime.fromtimestamp(int(e['ts']) + 1800, tz=timezone.utc).date().toordinal()
        if o not in net:
            continue
        a = int(e['amount'])
        if e['kind'] == 'dbf':
            net[o] -= 0 if e.get('user') in T else a
            continue
        src_t, dst_t = e['from'] in T, e['to'] in T
        if e['from'] == zero:
            net[o] += 0 if dst_t else a
        elif e['to'] == zero:
            net[o] -= 0 if src_t else a
        elif src_t != dst_t:
            net[o] += a if src_t else -a
    return net


def state_flows(rows):
    """DODATEK 2: den o = oběh(hranice o+1) − oběh(hranice o); oběh = total − Σ bal. Chybí-li hranice ⇒ KeyError
    (recount nesmí tiše doplnit 0)."""
    circ = {date.fromisoformat(k).toordinal(): int(v['total']) - sum(int(b) for b in v['bal']) for k, v in rows.items()}
    return {o: circ[o + 1] - circ[o] for o in range(D0, D1 + 1)}


def q80(v, q):
    v = sorted(v)
    pos = (len(v) - 1) * q / 100.0
    i = floor(pos)
    j = i + 1 if i + 1 < len(v) else i
    return v[i] * (1 - (pos - i)) + v[j] * (pos - i)


def ranks(a):
    order = sorted(range(len(a)), key=a.__getitem__)
    r = [0.0] * len(a)
    k = 0
    while k < len(order):
        m = k
        while m + 1 < len(order) and a[order[m + 1]] == a[order[k]]:
            m += 1
        for t in order[k:m + 1]:
            r[t] = (k + m) / 2 + 1
        k = m + 1
    return r


def corr(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((p - ma) * (q - mb) for p, q in zip(a, b))
    return sab / sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    out = ap.parse_args(argv).outdir
    src = json.load(open(f'{out}/sources.json'))
    tot = {o: 0 for o in range(D0, D1 + 1)}
    for ch in ('ETH', 'TRON'):
        if src[ch].get('source') == 'archive_state':        # DODATEK 2: stav v hraničních blocích
            raw = open(f'{out}/state_eth.json.gz', 'rb').read()
            assert hashlib.sha256(raw).hexdigest() == src[ch]['sha256']
            for o, v in state_flows(json.loads(gzip.decompress(raw))).items():
                tot[o] += v
            continue
        raw = open(f'{out}/events_{ch.lower()}.json.gz', 'rb').read()
        assert hashlib.sha256(raw).hexdigest() == src[ch]['sha256']
        for o, v in flows(json.loads(gzip.decompress(raw)), set(src[ch]['treasury']), ZERO[ch]).items():
            tot[o] += v
    x = {o: v / 1e6 for o, v in tot.items()}
    braw = open(src['btc']['file'], 'rb').read()
    assert hashlib.sha256(braw).hexdigest() == src['btc']['sha256']
    c = {date.fromisoformat(l.split(',')[0]).toordinal(): float(l.split(',')[1])
         for l in gzip.decompress(braw).decode().splitlines()}
    st = {}
    for o in range(P0, P1 + 1):
        if o - 1 not in x:
            st[o] = None
            continue
        h = [x[o - k] for k in range(2, 367) if o - k in x]
        st[o] = None if len(h) < 300 else (x[o - 1] > 0 and x[o - 1] >= q80(h, 80.0))
    ep = eph = 0
    last = None
    for o in range(P0, P1 + 1):
        if st[o] is None:
            continue
        if st[o] and last is False:
            ep += 1
            eph += o > DEV
        last = st[o]
    a, b1, b7 = [], [], []
    for o in range(P0, P1 + 1):
        if st[o] is None or not all(k in c for k in (o - 1, o - 2, o - 8)):
            continue
        a.append(x[o - 1])
        b1.append(log(c[o - 1] / c[o - 2]))
        b7.append(log(c[o - 1] / c[o - 8]))
    ra = ranks(a)
    rec = {'valid': sum(1 for s in st.values() if s is not None), 'true': sum(1 for s in st.values() if s),
           'episodes': ep, 'episodes_hold': eph, 'n_rho': len(a),
           'rho_r1': round(corr(ra, ranks(b1)), 9), 'rho_r7': round(corr(ra, ranks(b7)), 9)}
    main_res = json.load(open(f'{out}/step0b.json'))
    ok = all(rec[k] == main_res.get(k) for k in ('valid', 'true', 'episodes', 'episodes_hold', 'n_rho')) and \
        all(abs(rec[k] - main_res.get(k, 9)) <= 1e-9 for k in ('rho_r1', 'rho_r7'))
    rec['match'] = 'MATCH' if ok else 'MISMATCH'
    json.dump(rec, open(f'{out}/recount.json', 'w'), indent=1)
    print(json.dumps(rec))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
