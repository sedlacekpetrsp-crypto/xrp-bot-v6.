"""Nezávislý přepočet USDT_TRON_FLOW_1D výkonnostního běhu z run/daily.csv.gz (PROTOCOL §7). MISMATCH ⇒ exit 1.

Neimportuje perf.py: pozici, vstupy/výstupy a čisté výnosy odvozuje znovu ze sloupců state/valid/ret/fund.
Použití:  python -I research/usdt_tron_flow_perf/recount_perf.py --outdir research/usdt_tron_flow_perf/run
"""
import argparse
import csv
import gzip
import json
import math
import os
import sys

SIDE, FB, TOL = 0.00115, 0.0003, 1e-9
DEV_END = '2024-12-31'


def load(path):
    rows = []
    with gzip.open(path, 'rt') as f:
        for r in csv.DictReader(f):
            valid = r['valid'] == '1'
            s = r['state']
            rows.append({'date': r['date'], 'valid': valid, 'state': s == '1',
                         'ret': float(r['ret']) if r['ret'] else None,
                         'fund': float(r['fund']) if r['fund'] else None})
    return rows


def recompute(rows):
    pos = [1 if (r['valid'] and r['state']) else 0 for r in rows]
    out = {}
    segs = {'dev': lambda d: d <= DEV_END, 'hold': lambda d: d > DEV_END}
    for name, f in segs.items():
        idx = [i for i, r in enumerate(rows) if f(r['date']) and r['valid']]
        if not idx:
            continue
        t = [rows[i]['ret'] for i in idx if pos[i]]
        a = [rows[i]['ret'] for i in idx]
        o = {'valid_days': len(idx), 'true_days': len(t), 'E_gross': sum(t) / len(t) - sum(a) / len(a)}
        for k in (1, 2, 3):
            s = 0.0
            for i in idx:
                if not pos[i]:
                    continue
                prev = pos[i - 1] if (i > 0 and rows[i]['date'] != '2025-01-01') else 0
                nxt = pos[i + 1] if (i + 1 < len(pos) and rows[i]['date'] != DEV_END) else 0
                sides = (0 if prev else 1) + (0 if nxt else 1)
                fu = FB if rows[i]['fund'] is None else rows[i]['fund']
                s += math.log1p(rows[i]['ret'] - fu - k * SIDE * sides)
            o[f'sumlog_net{k}'] = s
        out[name] = o
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    res = json.load(open(os.path.join(a.outdir, 'results.json')))
    rc = recompute(load(os.path.join(a.outdir, 'daily.csv.gz')))
    bad = []
    for seg, o in rc.items():
        ref = res['stats'].get(seg)
        if ref is None:
            bad.append(f'{seg}: chybí v results.json')
            continue
        for k, v in o.items():
            if abs(float(ref[k]) - v) > TOL:
                bad.append(f'{seg}.{k}: {ref[k]} vs {v}')
    if res['holdout_opened'] != ('hold' in rc):
        bad.append('holdout_opened nesouhlasí s daily.csv')
    out = {'status': 'MISMATCH' if bad else 'MATCH', 'diffs': bad, 'recount': rc}
    json.dump(out, open(os.path.join(a.outdir, 'recount.json'), 'w'), indent=1)
    print(out['status'], bad)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
