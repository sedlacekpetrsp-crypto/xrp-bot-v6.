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
NAV_MAX_GAP_MS = v2.MAX_FUNDING_GAP   # same continuity bound as funding observation (60 s)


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
        elif not isinstance(e.get('expected'), int) or e['expected'] <= 0 or len(set(e.get('observed') or [])) < e['expected']:
            partial.append(t)       # frozen identity required: absent/zero expected = incomplete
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


def nav_path(events, start, end):
    """Tick-resolution NAV path [(t, equity)] from NAV buckets in [start, end] plus the first point
    at/after end (boundary mark). Returns (path, problem) - problem != None means UNKNOWN."""
    buckets = {int(e['bucket']): e for e in events if e.get('kind') == 'NAV'}
    first = -(-start//STEP)*STEP
    pts = []
    for b in range(first, end+STEP, STEP):
        e = buckets.get(b)
        if e is None:
            if b < end: return None, f'missing NAV bucket {b}'
            continue
        if b < end and int(e.get('incomplete') or 0): return None, f'incomplete mark in bucket {b}'
        pts.extend((int(t), eq) for t, eq, *_ in e.get('points') or [])
    pts.sort()
    # Cadence (Dot R3): while positions are open, consecutive audit points must be <= NAV_MAX_GAP_MS
    # apart; a single point per bucket is not evidence of continuous observation.
    # Boundaries included (ChatGPT 8105817752): the last point before start (carry-in) and the
    # boundary mark at/after end take part in the gap check, so a gap across start/end is caught.
    allp = sorted((int(p[0]), p) for e in buckets.values() for p in e.get('points') or [])
    before = [x for x in allp if x[0] < start]
    end_mark = next((x for x in allp if x[0] >= end), None)
    raw = before[-1:]+[x for x in allp if start <= x[0] < end]+([end_mark] if end_mark else [])
    for (t0, p0), (t1, _) in zip(raw, raw[1:]):
        if len(p0) > 3 and int(p0[3]) > 0 and t1-t0 > NAV_MAX_GAP_MS: return None, f'NAV gap {t1-t0} ms with open positions at {t0}'
    if raw and len(raw[-1][1]) > 3 and int(raw[-1][1][3]) > 0 and raw[-1][0] < end:
        return None, 'open positions without a boundary mark after end'
    inside = [(t, eq) for t, eq in pts if start <= t < end]
    after = next(((t, eq) for t, eq in pts if t >= end and eq is not None), None)
    start_mark = next(((t, eq) for t, eq in pts if t >= start and eq is not None), None)
    if not inside or after is None or start_mark is None: return None, 'missing boundary mark'
    if any(eq is None for _, eq in inside): return None, 'incomplete mark'
    return inside+[after], None


def portfolio(events, start, end, mult=1., leg='V4'):
    """B (Dot V4-EVALUATOR-R2 MAJOR 2): exact NAV path from per-tick audit points (intra-window dips
    included, stale full ticks never mark). Boundary marks = first point at/after start and at/after
    end (carry-in/out at the first reachable mark). Quarantined closes inside the phase (incl. carry-in
    from P) are re-valued with the A imputation instead of their provisional cash; at x2/x3 the extra
    cost of every close and of the carry-out notional is charged on the path at its time, and DD is
    computed on that stressed path. Any gap/incomplete mark -> UNKNOWN."""
    path, problem = nav_path(events, start, end)
    if problem: return dict(net=None, max_dd=None, max_dd_pct=None, turnover=None, status='UNKNOWN_MARKS', why=problem)
    adj = []
    for c in (e for e in events if e.get('kind') == 'CLOSE' and start <= int(e['at']) < end):
        notional = float(c['entry'])*float(c['qty']); e_, x_ = float(c['entry']), float(c['exit'])
        delta = -notional*(mult-1.)*(v2.FEE*(1+x_/e_)+2*v2.ADVERSE)
        if not c.get('cost_complete'):
            prov = net_bps(c, 1.); imp = V4_UNKNOWN_BPS if leg == 'V4' else max(prov, 0.)
            delta += notional*(imp-prov)/1e4
        adj.append((int(c['at']), delta))
    carry_out = 0.
    nav_b = [e for e in events if e.get('kind') == 'NAV']
    last_inside = max((p for e in nav_b for p in e.get('points') or [] if int(p[0]) < end), default=None, key=lambda p: p[0])
    if last_inside is not None and len(last_inside) > 2: carry_out = float(last_inside[2])
    adj.append((end, -carry_out*(mult-1.)*(v2.FEE+v2.ADVERSE)))
    adj.sort(); stressed, cum, k = [], 0., 0
    for t, eq in path:
        while k < len(adj) and adj[k][0] <= t: cum += adj[k][1]; k += 1
        stressed.append(eq+cum)
    peak, dd, ddp = stressed[0], 0., 0.
    for x in stressed:
        peak = max(peak, x); dd = max(dd, peak-x); ddp = max(ddp, (peak-x)/peak if peak > 0 else 0.)
    closes = [e for e in events if e.get('kind') == 'CLOSE' and start <= int(e['at']) < end]
    quarantined = sum(1 for e in events if e.get('kind') == 'CLOSE' and start <= int(e['at']) < end and not e.get('cost_complete'))
    return dict(net=stressed[-1]-stressed[0], max_dd=dd, max_dd_pct=ddp, status='OK', quarantined_closes=quarantined,
                turnover=sum(float(c['entry'])*float(c['qty']) for c in closes), trades=len(closes))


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
            b_v3=portfolio(v3_events, start, end, mult, 'V3'), b_v4=portfolio(v4_events, start, end, mult, 'V4'))
    x1, x2 = report['by_cost']['x1'], report['by_cost']['x2']
    reasons = []
    if phase != 'F': reasons.append('phase P: no performance verdict')
    if x1['blocks'] < MIN_BLOCKS or x1['signals'] < MIN_SIGNALS: reasons.append('insufficient power')
    if comp3['missing'] or comp3['partial']: reasons.append('incomplete V3 PIT stream (missing/partial windows)')
    if comp4['missing'] or comp4['partial']: reasons.append('incomplete V4 stream (missing/partial windows)')
    if x1['unknown_v4'] or x1['unknown_v3'] or x1['extra_v4_ids']: reasons.append('UNKNOWN outcomes without a documented adverse bound')
    if any(v for k, v in x1['integrity_v3'].items()) or any(v for k, v in x1['integrity_v4'].items()): reasons.append('ledger integrity issues')
    if any(x[b]['status'] != 'OK' for x in (x1, x2) for b in ('b_v3', 'b_v4')): reasons.append('B marks incomplete')
    elif x1['b_v3']['quarantined_closes'] or x1['b_v4']['quarantined_closes']:
        reasons.append('B contains quarantined closes (incl. carry-in) without a documented adverse bound')
    if reasons:
        report['verdict'] = 'UNKNOWN'
    else:
        ok = all(c['a_all_ci95'] and c['a_all_ci95'][0] > 0 for c in (x1, x2)) and x2['b_v4']['net'] > 0 \
             and x1['b_v4']['max_dd_pct'] <= x1['b_v3']['max_dd_pct']
        report['verdict'] = 'GO' if ok else 'NO-GO'
    report['reasons'] = reasons
    return report


MONITOR_GRACE_MS = STEP   # a 5m window is checked only once it ended AND one more STEP passed (Dot PR188-POSTDEPLOY)
MONITOR_OK = ('CLOSED', 'NO_FILL', 'OPEN_PENDING')


PENDING_GRACE_MS = 2*STEP   # after exit_due (V3 15 min hold, V4 R5 fuse 4 h) the exit must be in the ledger


def leg_states(events, start, end, state=None, now=None):
    """Monitor-only explicit per-signal state (Dot DOT-20261227-0030-PR188-POSTDEPLOY MAJOR 1):
    CLOSED / NO_FILL / OPEN_PENDING / UNKNOWN. OPEN_PENDING requires (Dot DOT-20261227-0100-PR189):
    a proper OPEN row, no CLOSE, the same position (id == signal id) in the leg's DB state from the
    same read-only snapshot, and now < exit_due + grace. Otherwise UNKNOWN with a reason; a missing,
    stale or defective row is never treated as an open trade. No fill is invented, nothing is changed."""
    r, issues = leg_results(events, start, end)
    opens = {_sid(e): e for e in events if e.get('kind') == 'OPEN'}
    closes = {_sid(e) for e in events if e.get('kind') == 'CLOSE'}
    held = {p.get('id') for p in ((state or {}).get('positions') or {}).values() if isinstance(p, dict)}
    st, why = {}, {}
    for sid, (s_, *_rest) in r.items():
        if s_ in ('CLOSED', 'NO_FILL'): st[sid] = s_; continue
        o = opens.get(sid)
        if o is None or sid in closes: st[sid] = 'UNKNOWN'; continue
        if state is None: st[sid] = 'UNKNOWN'; why[sid] = 'state_unavailable'
        elif sid not in held: st[sid] = 'UNKNOWN'; why[sid] = 'open_not_in_state'
        elif not isinstance(o.get('exit_due'), (int, float)) or now is None or now >= int(o['exit_due'])+PENDING_GRACE_MS:
            st[sid] = 'UNKNOWN'; why[sid] = 'overdue_exit'
        else: st[sid] = 'OPEN_PENDING'
    return st, issues, why


def monitor(v3_events, v4_events, pilot_start, now, runtime_status=None, v3_state=None, v4_state=None):
    """Interim DATA-QUALITY monitor for phase P/F (ChatGPT 8105817752): no performance metric, no
    verdict. Flags STOP when the frozen protocol's stop conditions are met (technical error, or
    UNKNOWN share > 20 %) so the owner can be notified early; it never touches running bots.
    Data-quality checks (windows, NAV, UNKNOWN share) use only completed windows ending at
    dq_end = floor((now - grace)/STEP)*STEP; before the first such window -> WARMING_UP, while a
    health or ledger-integrity error is still STOP (Dot PR188-POSTDEPLOY MAJOR 2)."""
    p0 = pilot_start; horizon = p0+(P_DAYS+F_DAYS)*DAY
    if now <= p0: return dict(status='NOT_STARTED')
    start, end = p0, min(now, horizon)
    dq_end = min((now-MONITOR_GRACE_MS)//STEP*STEP, horizon)
    phase = 'P' if now < p0+P_DAYS*DAY else 'F'
    (s3, i3, w3), (s4, i4, w4) = leg_states(v3_events, start, end, v3_state, now), leg_states(v4_events, start, end, v4_state, now)
    stop = []
    if runtime_status and runtime_status.get('healthy') is False: stop.append('V4 status not healthy')
    if any(v for v in i3.values()) or any(v for v in i4.values()): stop.append('ledger integrity')
    if dq_end <= start:
        return dict(status='STOP' if stop else 'WARMING_UP', reasons=stop, ready_at=start+STEP+MONITOR_GRACE_MS,
                    phase=phase, as_of=now)
    ids = [i for i in sorted(s3) if int(i.rsplit(':', 1)[1]) < dq_end]
    unknown = [i for i in ids if s3[i] not in MONITOR_OK or s4.get(i, 'MISSING') not in MONITOR_OK]
    share = len(unknown)/len(ids) if ids else 0.
    extra_v4 = [i for i in sorted(s4) if i not in s3 and int(i.rsplit(':', 1)[1]) < dq_end]   # only after dq_end (Dot PR189)
    comp3, comp4 = window_completeness(v3_events, start, dq_end), window_completeness(v4_events, start, dq_end)
    _, nav_problem = nav_path(v4_events, start, dq_end)
    if share > .2: stop.append(f'UNKNOWN share {share:.0%} > 20 %')
    if comp3['missing'] or comp4['missing']: stop.append('missing windows')
    if comp3['partial'] or comp4['partial']: stop.append('partial windows (incomplete symbol coverage)')
    if nav_problem: stop.append(f'NAV: {nav_problem}')
    if extra_v4: stop.append(f'extra V4 signals not in V3 stream: {len(extra_v4)}')
    states = lambda st: {k: sum(1 for i in ids if st.get(i, 'MISSING') == k) for k in MONITOR_OK+('UNKNOWN', 'MISSING')}
    return dict(status='STOP' if stop else 'OK', reasons=stop, signals=len(ids), unknown_share=share,
                states_v3=states(s3), states_v4=states(s4), checked_until=dq_end, extra_v4=extra_v4[:5],
                pending_issues_v3={i: w3[i] for i in ids if i in w3}, pending_issues_v4={i: w4[i] for i in ids if i in w4},
                windows_v3=comp3, windows_v4=comp4, phase=phase, as_of=now)


def load_snapshot(url, v3_table, v4_table, state_table, v3_state_table=None):
    """One read-only REPEATABLE READ snapshot of both ledgers + V4 state + DB clock cutoff (Dot
    PR188-POSTDEPLOY: no mixed snapshot from two transactions)."""
    q = "SELECT event FROM {} WHERE event->>'kind' IN ('SIGNAL','WINDOW','OPEN','CLOSE','NAV')"
    with v2.connect(url) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        now = int(conn.execute('SELECT (extract(epoch from now())*1000)::bigint').fetchone()[0])
        row = conn.execute(f'SELECT state FROM {state_table} WHERE id=1').fetchone()
        v3e = [r[0] for r in conn.execute(q.format(v3_table)).fetchall()]
        v4e = [r[0] for r in conn.execute(q.format(v4_table)).fetchall()]
        row3 = conn.execute(f'SELECT state FROM {v3_state_table} WHERE id=1').fetchone() if v3_state_table else None
    st = dict(row[0] if row else {}); st['_v3_state'] = row3[0] if row3 else None
    return st, v3e, v4e, now


def load(url, table):
    with v2.connect(url) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        return [r[0] for r in conn.execute(f"SELECT event FROM {table} WHERE event->>'kind' IN ('SIGNAL','WINDOW','OPEN','CLOSE','NAV')").fetchall()]


if __name__ == '__main__':
    from research import spot_led_forward_v3 as v3, spot_led_forward_v4 as v4
    ap = argparse.ArgumentParser(); ap.add_argument('--db', required=True); ap.add_argument('--phase', default='P')
    ap.add_argument('--monitor', action='store_true', help='interim data-quality check only (no verdict)')
    a = ap.parse_args()
    st, v3e, v4e, db_now = load_snapshot(a.db, v3.EVENT_TABLE, v4.EVENT_TABLE, v4.STATE_TABLE, v3.STATE_TABLE)
    pilot_start = st['pilot_start']
    if a.monitor: print(json.dumps(monitor(v3e, v4e, int(pilot_start), db_now, None, st['_v3_state'], st), indent=2))
    else: print(json.dumps(evaluate(v3e, v4e, int(pilot_start), a.phase), indent=2))
