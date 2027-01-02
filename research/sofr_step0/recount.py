"""Nezávislý přepočet kroku 0 SOFR z run/days.csv (vlastní inovace, percentil, N_eff, Spearman jinou implementací).
MATCH ⇔ shodné počty a |Δ| ≤ 1e-9 u N_eff, variance w a ρ. Jen sazby, žádné ceny.   python -I recount.py --outdir DIR"""
import argparse
import csv
import json
import math
import os
from datetime import date, timedelta
from fractions import Fraction

CUT = date(2024, 11, 14)


def frac(s):
    n, _, d = s.partition('/')
    return Fraction(int(n), int(d or 1))


def avg_rank(v):
    # průměrné pořadí přes slovník hodnot (jiná implementace než step0._ranks)
    pos = {}
    for i, x in enumerate(sorted(v), 1):
        pos.setdefault(x, []).append(i)
    return [sum(pos[x]) / len(pos[x]) for x in v]


def pearson(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(saa * sbb) if saa and sbb else 0.0


def neff(x, K=10):
    n = len(x)
    if n <= K + 1:
        return 0.0
    m = sum(x) / n
    d = [a - m for a in x]
    v = sum(a * a for a in d)
    if not v:
        return 0.0
    tot = 0.0
    for k in range(1, K + 1):
        tot += (1 - k / (K + 1)) * max(sum(d[i] * d[i + k] for i in range(n - k)) / v, 0.0)
    return n / (1 + 2 * tot)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args()
    rows = list(csv.DictReader(open(os.path.join(a.outdir, 'days.csv'))))
    inn = []
    for prev, cur in zip(rows, rows[1:]):
        if cur['valid'] == 'True' and prev['valid'] == 'True' and prev['release'] < cur['release']:
            x = frac(cur['spread_bps']) - frac(prev['spread_bps'])
            dec = date.fromisoformat(cur['release']) + timedelta(days=1)
            inn.append((dec, x, cur))
    w = {'dev': [], 'hold': []}
    xs = {'dev': [], 'hold': []}
    for i, (dec, x, cur) in enumerate(inn):
        if i < 180:
            continue
        win = [e[1] for e in inn[i - 180:i]]
        below = sum(1 for p in win if p < x)
        eq = sum(1 for p in win if p == x)
        seg = 'dev' if dec < CUT else 'hold'
        w[seg].append(float(1 - (below + Fraction(eq, 2)) / 180))
        xs[seg].append((float(x), cur))

    def var(v):
        m = sum(v) / len(v)
        return sum((a - m) ** 2 for a in v) / len(v)

    xd = [t[0] for t in xs['dev']]
    feat = {'median_level': lambda r: float(frac(r['med'])), 'spread_level_bps': lambda r: float(frac(r['spread_bps'])),
            'dmedian_bps': lambda r: float(frac(r['dmed_bps']))}
    rec = {'innovations': len(inn), 'w_days_dev': len(w['dev']), 'w_days_hold': len(w['hold']),
           'n_eff_dev': neff(w['dev']), 'n_eff_hold': neff(w['hold']),
           'w_var_dev': var(w['dev']), 'w_var_hold': var(w['hold']),
           'spearman_x_dev': {k: pearson(avg_rank(xd), avg_rank([f(t[1]) for t in xs['dev']])) for k, f in feat.items()}}
    orig = json.load(open(os.path.join(a.outdir, 'step0.json')))['summary']
    ok = all(rec[k] == orig[k] for k in ('innovations', 'w_days_dev', 'w_days_hold'))
    ok &= all(abs(rec[k] - orig[k]) <= 1e-9 for k in ('n_eff_dev', 'n_eff_hold', 'w_var_dev', 'w_var_hold'))
    ok &= all(abs(rec['spearman_x_dev'][k] - orig['spearman_x_dev'][k]) <= 1e-9 for k in feat)
    rec['recount'] = 'MATCH' if ok else 'MISMATCH'
    json.dump(rec, open(os.path.join(a.outdir, 'recount.json'), 'w'), indent=1)
    print(json.dumps(rec, indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
