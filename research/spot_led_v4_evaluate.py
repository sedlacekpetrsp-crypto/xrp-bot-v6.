"""Offline evaluator for SPOT-LED V4_ADAPTIVE_EXIT vs V3 (frozen protocol rev 3a, §5).

Read-only: consumes the per-leg event ledgers (SIGNAL / WINDOW / OPEN / CLOSE) of V3 and V4 and
returns the pre-registered metrics and the gate verdict. Never writes anything.

Usage (read-only DB):  python -m research.spot_led_v4_evaluate --db URL --phase F --start MS --end MS
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict

from research import spot_led_forward as v2

STEP = v2.STEP
V4_UNKNOWN_BPS = -150.        # stress scenario, not a bound (protocol §5)
V3_UNKNOWN_NO_OBS_BPS = 50.
MIN_BLOCKS, MIN_SIGNALS = 20, 100
DAY = 86_400_000


def net_bps(close, mult=1.):
    """Net bp on entry notional at cost multiplier `mult` (fees and adverse slippage scaled).
    Entry/exit prices in events already include 1x adverse slippage (2 bp per fill)."""
    e, x, side = float(close['entry']), float(close['exit']), int(close['side'])
    gross = side*(x-e)/e
    extra_slip = (mult-1.)*2*v2.ADVERSE
    return 1e4*(gross-mult*v2.FEE*(1+x/e)-extra_slip)


def leg_results(events, start, end, mult=1.):
    """signal_id -> (status, bps, provisional_bps, day). status: CLOSED / NO_FILL / UNKNOWN."""
    sig, opens, closes = {}, {}, {}
    for e in events:
        k = e.get('kind')
        if k == 'SIGNAL': sig[e['signal_id']] = e
        elif k == 'OPEN': opens[e['symbol']+':'+str(e['signal_close'])] = e
        elif k == 'CLOSE': closes[e['symbol']+':'+str(e['signal_close'])] = e
    out = {}
    for sid, e in sig.items():
        close_t = int(sid.rsplit(':', 1)[1])
        if not start <= close_t < end: continue
        day = close_t//DAY
        if sid in opens:
            c = closes.get(sid)
            if c is None: out[sid] = ('UNKNOWN', None, None, day)                       # still open / carry-out
            elif c.get('cost_complete'): out[sid] = ('CLOSED', net_bps(c, mult), net_bps(c, mult), day)
            else: out[sid] = ('UNKNOWN', None, net_bps(c, mult), day)                   # quarantine
        elif e.get('terminal'): out[sid] = ('NO_FILL', 0., 0., day)
        else: out[sid] = ('UNKNOWN', None, None, day)                                  # never resolved
    return out


def missing_windows(events, start, end):
    seen = {int(e['window']) for e in events if e.get('kind') == 'WINDOW'}
    first = -(-start//STEP)*STEP
    return [w for w in range(first, end, STEP) if w not in seen]


def impute(leg, r):
    status, bps, prov, _ = r
    if status != 'UNKNOWN': return bps
    if leg == 'V4': return V4_UNKNOWN_BPS
    return max(prov, 0.) if prov is not None else V3_UNKNOWN_NO_OBS_BPS


def block_bootstrap_ci(by_day, n=2000, seed=7):
    days = sorted(by_day)
    if not days: return None
    rng = random.Random(seed); means = []
    for _ in range(n):
        vals = []
        for _ in days: vals.extend(by_day[rng.choice(days)])
        means.append(sum(vals)/len(vals))
    means.sort()
    return means[int(.025*n)], means[int(.975*n)-1]


def portfolio(events, start, end, mult=1., leg='V4'):
    """B: realized P/L path (USDT) of a leg from CLOSE events in the phase; quarantined closes are
    imputed like A (V4 -150 bp, V3 max(provisional, 0)) so uncertainty never flatters V4."""
    pnl, path = 0., [0.]
    for c in sorted((e for e in events if e.get('kind') == 'CLOSE' and start <= int(e['signal_close']) < end), key=lambda e: e['at']):
        notional = float(c['entry'])*float(c['qty']); bps = net_bps(c, mult)
        if not c.get('cost_complete'): bps = V4_UNKNOWN_BPS if leg == 'V4' else max(bps, 0.)
        pnl += notional*bps/1e4; path.append(pnl)
    peak, dd = 0., 0.
    for x in path: peak = max(peak, x); dd = max(dd, peak-x)
    return dict(net=pnl, max_dd=dd, trades=len(path)-1)


def evaluate(v3_events, v4_events, start, end, phase='F'):
    v3w = missing_windows(v3_events, start, end)
    report = dict(phase=phase, start=start, end=end, missing_v3_windows=len(v3w), by_cost={})
    for mult in (1., 2., 3.):
        r3, r4 = leg_results(v3_events, start, end, mult), leg_results(v4_events, start, end, mult)
        ids = sorted(r3)                                   # D = V3 durable PIT stream
        extra_v4 = sorted(set(r4)-set(r3))
        unknown4 = [i for i in ids if i not in r4 or r4[i][0] == 'UNKNOWN']
        unknown3 = [i for i in ids if r3[i][0] == 'UNKNOWN']
        by_day = defaultdict(list)
        for i in ids:
            a4 = impute('V4', r4.get(i, ('UNKNOWN', None, None, r3[i][3])))
            a3 = impute('V3', r3[i])
            by_day[r3[i][3]].append(a4-a3)
        diffs = [x for v in by_day.values() for x in v]
        report['by_cost'][f'x{int(mult)}'] = dict(
            signals=len(ids), blocks=len(by_day), extra_v4_ids=len(extra_v4),
            unknown_v4=len(unknown4), unknown_v3=len(unknown3),
            unknown_share=(len(set(unknown4) | set(unknown3))/len(ids)) if ids else None,
            a_all_mean_imputed=(sum(diffs)/len(diffs)) if diffs else None,
            a_all_ci95=block_bootstrap_ci(by_day),
            b_v3=portfolio(v3_events, start, end, mult, 'V3'), b_v4=portfolio(v4_events, start, end, mult, 'V4'))
    x1, x2 = report['by_cost']['x1'], report['by_cost']['x2']
    reasons = []
    if phase != 'F': reasons.append('phase P: no performance verdict')
    if x1['blocks'] < MIN_BLOCKS or x1['signals'] < MIN_SIGNALS: reasons.append('insufficient power')
    if report['missing_v3_windows']: reasons.append('missing V3 windows (incomplete PIT stream)')
    if x1['unknown_v4'] or x1['unknown_v3'] or x1['extra_v4_ids']: reasons.append('UNKNOWN outcomes without a documented adverse bound')
    if reasons:
        report['verdict'] = 'UNKNOWN'
    else:
        ok = all(c['a_all_ci95'] and c['a_all_ci95'][0] > 0 for c in (x1, x2)) and x2['b_v4']['net'] > 0 \
             and x1['b_v4']['max_dd'] <= x1['b_v3']['max_dd']
        report['verdict'] = 'GO' if ok else 'NO-GO'
    report['reasons'] = reasons
    return report


def load(url, table):
    with v2.connect(url) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        return [r[0] for r in conn.execute(f"SELECT event FROM {table} WHERE event->>'kind' IN ('SIGNAL','WINDOW','OPEN','CLOSE')").fetchall()]


if __name__ == '__main__':
    from research import spot_led_forward_v3 as v3, spot_led_forward_v4 as v4
    ap = argparse.ArgumentParser(); ap.add_argument('--db', required=True); ap.add_argument('--phase', default='P')
    ap.add_argument('--start', type=int, required=True); ap.add_argument('--end', type=int, required=True)
    a = ap.parse_args()
    print(json.dumps(evaluate(load(a.db, v3.EVENT_TABLE), load(a.db, v4.EVENT_TABLE), a.start, a.end, a.phase), indent=2))
