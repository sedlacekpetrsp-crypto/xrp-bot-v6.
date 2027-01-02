"""Nezávislý přepočet kroku 0 z run/days.csv (jiná implementace percentilu, N_eff a Spearmana). MATCH ⇔ |Δ| ≤ 1e-9
u N_eff a ρ a shodné počty. Jen počty obchodů, žádné ceny.    python -I recount.py --outdir DIR"""
import argparse
import bisect
import csv
import json
import math
import os
import statistics
from fractions import Fraction


def _rank(v):
    s = sorted(v)
    return [(bisect.bisect_left(s, x) + bisect.bisect_right(s, x) + 1) / 2 for x in v]


def _rho(x, y):
    return statistics.correlation(_rank(x), _rank(y))


def _neff(x, K=10):
    n = len(x)
    if n <= K + 1:
        return 0.0
    m = statistics.fmean(x)
    d = [a - m for a in x]
    v = math.fsum(a * a for a in d)
    rk = [math.fsum(d[i] * d[i + k] for i in range(n - k)) / v if v else 0.0 for k in range(1, K + 1)]
    return n / (1 + 2 * math.fsum((1 - k / (K + 1)) * max(r, 0.0) for k, r in zip(range(1, K + 1), rk)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args()
    rows = list(csv.DictReader(open(os.path.join(a.outdir, 'days.csv'))))
    good = [r for r in rows if r['eligible'] == 'True' and r['content_ok'] == 'True' and r['S_den'] not in ('', '0')]
    hist, w = [], {'dev': [], 'hold': []}
    for r in good:
        s = Fraction(int(r['S_num']), int(r['S_den']))
        if len(hist) >= 180:
            win = sorted(hist[-180:])
            lt, le = bisect.bisect_left(win, s), bisect.bisect_right(win, s)
            w[r['segment']].append(float(1 - Fraction(lt + le, 360)))
        hist.append(s)
    dev = [r for r in good if r['segment'] == 'dev']
    S = [int(r['S_num']) / int(r['S_den']) for r in dev]
    rec = {
        'content_ok_with_S': len(good),
        'w_days_dev': len(w['dev']), 'w_days_hold': len(w['hold']),
        'n_eff_dev': _neff(w['dev']), 'n_eff_hold': _neff(w['hold']),
        'spearman_dev': {
            'S_vs_log_total_count': _rho(S, [math.log(int(r['total_count'])) for r in dev]),
            'S_vs_zero_share': _rho(S, [float(r['zero_share']) for r in dev]),
            'S_vs_fano_minute_counts': _rho(S, [float(r['fano']) for r in dev]),
        },
    }
    orig = json.load(open(os.path.join(a.outdir, 'step0.json')))['summary']
    ok = all(rec[k] == orig[k] for k in ('content_ok_with_S', 'w_days_dev', 'w_days_hold'))
    ok &= all(abs(rec[k] - orig[k]) <= 1e-9 for k in ('n_eff_dev', 'n_eff_hold'))
    ok &= all(abs(rec['spearman_dev'][k] - orig['spearman_dev'][k]) <= 1e-9 for k in rec['spearman_dev'])
    rec['recount'] = 'MATCH' if ok else 'MISMATCH'
    json.dump(rec, open(os.path.join(a.outdir, 'recount.json'), 'w'), indent=1)
    print(json.dumps(rec, indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
