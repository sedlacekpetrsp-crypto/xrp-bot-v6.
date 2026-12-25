"""USDT_PEG_PRESSURE_1D krok 0 — nezávislý přepočet (PROTOCOL.md §4.1) z uloženého daily_pairs.csv.gz.

Jiná implementace než audit.py (ordinální dny, vlastní pořadí, vlastní percentil); exaktní Fraction.
    python -I recount.py --outdir DIR   → recount.json, exit 1 při MISMATCH
"""
import argparse
import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import date
from fractions import Fraction

S0, S1, DEV = date(2020, 1, 1).toordinal(), date(2026, 11, 30).toordinal(), date(2024, 12, 31).toordinal()


def load(outdir):
    src = json.load(open(f'{outdir}/sources.json'))
    raw = open(f'{outdir}/daily_pairs.csv.gz', 'rb').read()
    if hashlib.sha256(raw).hexdigest() != src['daily_pairs_sha256']:
        raise SystemExit('daily_pairs SHA mismatch')
    braw = open(f'{outdir}/btc_1d.csv.gz', 'rb').read()
    if hashlib.sha256(braw).hexdigest() != src['btc_1d']['sha256']:
        raise SystemExit('btc SHA mismatch')
    Y = defaultdict(dict)
    for line in gzip.decompress(raw).decode().splitlines()[1:]:
        p, d, n, c = line.split(',')
        if int(n) >= 1296:
            Y[p][date.fromisoformat(d).toordinal()] = 100000000 - int(c)
    btc = {}
    for line in gzip.decompress(braw).decode().splitlines():
        d, c = line.split(',')
        btc[date.fromisoformat(d).toordinal()] = float(c)
    return Y, btc


def build_signal(Y):
    per_day = defaultdict(list)
    for ys in Y.values():
        for t, y in ys.items():
            b = [ys[t - k] for k in range(1, 8) if t - k in ys]
            if len(b) >= 5:
                per_day[t].append(y - Fraction(sum(b), len(b)))
    sig = {}
    for t, v in per_day.items():
        v.sort()
        m = len(v)
        sig[t] = v[m // 2] if m % 2 == 1 else (v[m // 2 - 1] + v[m // 2]) / 2
    return sig


def thr(hist, q):
    hist.sort()
    pos = Fraction((len(hist) - 1) * q, 100)
    i = pos.numerator // pos.denominator
    j = i + 1 if i + 1 < len(hist) else i
    return hist[i] + (pos - i) * (hist[j] - hist[i])


def states(sig, q):
    st = {}
    for t in range(S0, S1 + 1):
        if t - 1 not in sig:
            continue
        hist = [sig[t - k] for k in range(2, 367) if t - k in sig]
        if len(hist) >= 300:
            st[t] = sig[t - 1] > 0 and sig[t - 1] >= thr(hist, q)
    return st


def avg_ranks(v):
    order = sorted(set(v))
    pos, first = {}, 1
    cnt = defaultdict(int)
    for x in v:
        cnt[x] += 1
    for x in order:
        pos[x] = first + (cnt[x] - 1) / 2.0
        first += cnt[x]
    return [pos[x] for x in v]


def rho(a, b):
    ra, rb = avg_ranks(a), avg_ranks(b)
    n = len(ra)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((p - ma) * (q - mb) for p, q in zip(ra, rb))
    return num / math.sqrt(sum((p - ma) ** 2 for p in ra) * sum((q - mb) ** 2 for q in rb))


def recount(outdir):
    Y, btc = load(outdir)
    sig = build_signal(Y)
    st = states(sig, 80)
    ts = sorted(st)
    eps = [t for i, t in enumerate(ts) if st[t] and i > 0 and st[ts[i - 1]] is False]
    xs, a1, a7 = [], [], []
    for t in ts:
        if all(t - k in btc for k in (1, 2, 8)):
            xs.append(sig[t - 1])
            a1.append(math.log(btc[t - 1] / btc[t - 2]))
            a7.append(math.log(btc[t - 1] / btc[t - 8]))
    return {'valid': len(st), 'true': sum(st.values()), 'episodes': len(eps),
            'ep_dev': sum(t <= DEV for t in eps), 'ep_hold': sum(t > DEV for t in eps),
            'n_rho': len(xs), 'rho_r1': rho(xs, a1), 'rho_r7': rho(xs, a7)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    orig = json.load(open(f'{a.outdir}/step0.json'))
    rc = recount(a.outdir)
    m = orig['main_p80']
    ok = (rc['valid'] == m['valid'] and rc['true'] == m['true'] and rc['episodes'] == orig['episodes']
          and rc['ep_dev'] == orig['ep_dev'] and rc['ep_hold'] == orig['ep_hold'] and rc['n_rho'] == orig['n_rho']
          and abs(rc['rho_r1'] - orig['rho_r1']) <= 1e-9 and abs(rc['rho_r7'] - orig['rho_r7']) <= 1e-9)
    out = {'match': 'MATCH' if ok else 'MISMATCH', **rc}
    json.dump(out, open(f'{a.outdir}/recount.json', 'w'), indent=1)
    print(json.dumps(out))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
