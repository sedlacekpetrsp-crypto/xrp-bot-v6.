"""Offline evaluator for SPOT-LED V4_ADAPTIVE_EXIT vs V3 (frozen protocol rev 3a, §5).

Read-only: consumes the per-leg event ledgers (SIGNAL / WINDOW / OPEN / CLOSE) of V3 and V4 and
returns the pre-registered metrics and the gate verdict. Never writes anything.

Fixed calendar (Dot DOT-20261226-1530-V4-EVALUATOR MAJOR 2): only the pilot start is an input;
P = [start, start+14 d), F = [start+14 d, start+42 d). A verdict for F requires as_of >= F end +
grace; earlier calls are refused (no interim decisions).

The pilot start is NOT a user input: it is read from the V4 state (`pilot_start`, set once when V4
adopted the V3 universe, aligned to the next UTC midnight; immutable).

Usage (read-only DB):  python -m research.spot_led_v4_evaluate --db URL --phase F
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import defaultdict

from research import spot_led_forward as v2

STEP = v2.STEP
DAY = 86_400_000
P_DAYS, F_DAYS = 14, 28
AS_OF_GRACE_MS = 6*3600_000       # >= R5 fuse (4 h) after F end, so in-phase trades can terminate
V4_UNKNOWN_BPS = -150.            # stress scenario, not a bound (protocol §5)
V3_UNKNOWN_NO_OBS_BPS = 50.
MIN_BLOCKS, MIN_SIGNALS = 20, 100


def phase_bounds(pilot_start, phase):
    p0 = pilot_start; f0 = p0+P_DAYS*DAY; f1 = f0+F_DAYS*DAY
    if phase == 'P': return p0, f0
    if phase == 'F': return f0, f1
    raise ValueError('phase must be P or F')


def net_bps(close, mult=1.):
    """Net bp on entry notional at cost multiplier `mult` (fees and adverse slippage scaled).
    Entry/exit prices in events already include 1x adverse slippage (2 bp per fill)."""
    e, x, side = float(close['entry']), float(close['exit']), int(close['side'])
    return 1e4*(side*(x-e)/e-mult*v2.FEE*(1+x/e)-(mult-1.)*2*v2.ADVERSE)


def _sid(e): return f"{e['symbol']}:{int(e['signal_close'])}"


def leg_results(events, start, end, mult=1.):
    """signal_id -> (status, bps, provisional_bps, day) plus integrity issues.
    status: CLOSED / NO_FILL / UNKNOWN. Fail-closed on ledger mismatch/orphans."""
    sig, opens, closes = {}, {}, {}
    for e in events:
        k = e.get('kind')
        if k == 'SIGNAL': sig[e['signal_id']] = e
        elif k == 'OPEN': opens[_sid(e)] = e
        elif k == 'CLOSE': closes[_sid(e)] = e
    issues = dict(orphan_open=sorted(i for i in opens if i not in sig and start <= int(i.rsplit(':', 1)[1]) < end),
                  opened_without_open=[], close_after_end=[])
    out = {}
    for sid, e in sig.items():
        close_t = int(sid.rsplit(':', 1)[1])
        if not start <= close_t < end: continue
        day = close_t//DAY
        if sid in opens:
            c = closes.get(sid)
            if c is None: out[sid] = ('UNKNOWN', None, None, day)                       # still open
            elif int(c['at']) >= end:                                                    # carry-out: no boundary mark per trade
                issues['close_after_end'].append(sid); out[sid] = ('UNKNOWN', None, net_bps(c, mult), day)
            elif c.get('cost_complete'): out[sid] = ('CLOSED', net_bps(c, mult), net_bps(c, mult), day)
            else: out[sid] = ('UNKNOWN', None, net_bps(c, mult), day)                   # quarantine
        elif e.get('opened'):
            issues['opened_without_open'].append(sid); out[sid] = ('UNKNOWN', None, None, day)
        elif e.get('terminal'): out[sid] = ('NO_FILL', 0., 0., day)
        else: out[sid] = ('UNKNOWN', None, None, day)                                  # never resolved
    return out, issues


def window_completeness(events, start, end):
    """Every 5m entry window must have a WINDOW row whose confirmed symbol:bar union covers the
    expected universe; otherwise the PIT stream is incomplete for that window."""
    w = {int(e['window']): e for e in events if e.get('kind') == 'WINDOW'}
    first = -(-start//STEP)*STEP
    missing, partial = [], []
    for t in range(first, end, STEP):
        e = w.get(t)
        if e is None: missing.append(t)
        elif len(set(e.get('observed') or [])) < int(e.get('expected') or 0): partial.append(t)
    return dict(missing=len(missing), partial=len(partial), first_missing=missing[:5], first_partial=partial[:5])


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


def portfolio(events, start, end, mult=1.):
    """B (Dot MAJOR 3): time-ordered NAV path from WINDOW marks (equity at the first full tick of
    every 5m window). Boundary marks = first window mark at/after start and at/after end
    (carry-in/out valued at the first reachable mark, never a later better price). Extra costs at
    x2/x3 are charged on closes and on carry-in/out notional crossing the boundary. Any missing or
    incomplete (None) mark in the phase -> net/DD UNKNOWN."""
    marks = sorted((int(e['window']), e.get('equity')) for e in events if e.get('kind') == 'WINDOW' and start <= int(e['window']) <= end)
    in_phase = [m for m in marks if m[0] < end]
    end_mark = next((m for m in marks if m[0] >= end), None)
    first = -(-start//STEP)*STEP
    expected = len(range(first, end, STEP))
    if len(in_phase) < expected or end_mark is None or any(v is None for _, v in in_phase) or end_mark[1] is None:
        return dict(net=None, max_dd=None, max_dd_pct=None, turnover=None, status='UNKNOWN_MARKS')
    closes = [e for e in events if e.get('kind') == 'CLOSE' and start <= int(e['at']) < end]
    extra = sum(float(c['entry'])*float(c['qty'])*((mult-1.)*(v2.FEE*(1+float(c['exit'])/float(c['entry']))+2*v2.ADVERSE)) for c in closes)
    path = [v for _, v in in_phase]+[end_mark[1]]
    peak, dd, ddp = path[0], 0., 0.
    for x in path:
        peak = max(peak, x); dd = max(dd, peak-x); ddp = max(ddp, (peak-x)/peak if peak > 0 else 0.)
    turnover = sum(float(c['entry'])*float(c['qty']) for c in closes)
    return dict(net=end_mark[1]-path[0]-extra, max_dd=dd, max_dd_pct=ddp, turnover=turnover, trades=len(closes), status='OK')


def evaluate(v3_events, v4_events, pilot_start, phase='F', as_of=None):
    start, end = phase_bounds(pilot_start, phase)
    as_of = int(time.time()*1000) if as_of is None else as_of
    if as_of < end+AS_OF_GRACE_MS:
        return dict(phase=phase, start=start, end=end, verdict='REFUSED', reasons=['phase not finished: no interim decision'])
    comp3, comp4 = window_completeness(v3_events, start, end), window_completeness(v4_events, start, end)
    report = dict(phase=phase, start=start, end=end, as_of=as_of, windows_v3=comp3, windows_v4=comp4, by_cost={})
    for mult in (1., 2., 3.):
        (r3, i3), (r4, i4) = leg_results(v3_events, start, end, mult), leg_results(v4_events, start, end, mult)
        ids = sorted(r3)                                   # D = V3 durable PIT stream
        extra_v4 = sorted(set(r4)-set(r3))
        unknown4 = [i for i in ids if i not in r4 or r4[i][0] == 'UNKNOWN']
        unknown3 = [i for i in ids if r3[i][0] == 'UNKNOWN']
        by_day = defaultdict(list); matched = []
        for i in ids:
            a4 = impute('V4', r4.get(i, ('UNKNOWN', None, None, r3[i][3]))); a3 = impute('V3', r3[i])
            by_day[r3[i][3]].append(a4-a3)
            if r3[i][0] == 'CLOSED' and i in r4 and r4[i][0] == 'CLOSED': matched.append(r4[i][1]-r3[i][1])
        diffs = [x for v in by_day.values() for x in v]
        report['by_cost'][f'x{int(mult)}'] = dict(
            signals=len(ids), blocks=len(by_day), extra_v4_ids=len(extra_v4), integrity_v3=i3, integrity_v4=i4,
            unknown_v4=len(unknown4), unknown_v3=len(unknown3),
            unknown_share=(len(set(unknown4) | set(unknown3))/len(ids)) if ids else None,
            a_all_mean_imputed=(sum(diffs)/len(diffs)) if diffs else None, a_all_ci95=block_bootstrap_ci(by_day),
            a_matched_n=len(matched), a_matched_mean=(sum(matched)/len(matched)) if matched else None,
            b_v3=portfolio(v3_events, start, end, mult), b_v4=portfolio(v4_events, start, end, mult))
    x1, x2 = report['by_cost']['x1'], report['by_cost']['x2']
    reasons = []
    if phase != 'F': reasons.append('phase P: no performance verdict')
    if x1['blocks'] < MIN_BLOCKS or x1['signals'] < MIN_SIGNALS: reasons.append('insufficient power')
    if comp3['missing'] or comp3['partial']: reasons.append('incomplete V3 PIT stream (missing/partial windows)')
    if x1['unknown_v4'] or x1['unknown_v3'] or x1['extra_v4_ids']: reasons.append('UNKNOWN outcomes without a documented adverse bound')
    if any(v for k, v in x1['integrity_v3'].items()) or any(v for k, v in x1['integrity_v4'].items()): reasons.append('ledger integrity issues')
    if any(x[b]['status'] != 'OK' for x in (x1, x2) for b in ('b_v3', 'b_v4')): reasons.append('B marks incomplete')
    if reasons:
        report['verdict'] = 'UNKNOWN'
    else:
        ok = all(c['a_all_ci95'] and c['a_all_ci95'][0] > 0 for c in (x1, x2)) and x2['b_v4']['net'] > 0 \
             and x1['b_v4']['max_dd_pct'] <= x1['b_v3']['max_dd_pct']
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
    a = ap.parse_args()
    with v2.connect(a.db) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        pilot_start = conn.execute(f'SELECT state FROM {v4.STATE_TABLE} WHERE id=1').fetchone()[0]['pilot_start']
    print(json.dumps(evaluate(load(a.db, v3.EVENT_TABLE), load(a.db, v4.EVENT_TABLE), int(pilot_start), a.phase), indent=2))
