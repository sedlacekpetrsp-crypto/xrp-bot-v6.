"""FPG prospective ledger: A1 lifecycle reconciliation + A5 append-only ledger + A7 coverage (PAPER, offline,
NOT imported by any bot, NOT frozen).

Dot DOT-20261228-2100-FPG-LEDGER-R1 (#188 8162628873): GO isolated A1/A2/A5/A6 with the existing r3 window
(gate.MARGIN_MS = +-5 min, unchanged). HOLD A3 (5 s window) -> NOT implemented here; A4 mark -> NOT implemented
(only a separate SCENARIO later, never BOUND). Funding evaluation = gate.evaluate (FPG-1r3) unchanged.

A1 Reconciliation (FULL OUTER over identities, nothing silently dropped):
  identity = (bot, symbol, trade_id). Input = ALL OPEN/CLOSE events of the extract (no INNER JOIN), plus an
  independent CLOSE count and the independent set of identities the bot state reports as open at cut.
  Per identity exactly one class:
    MATURE            1 valid OPEN + 1 valid CLOSE, start <= fill < close <= cut, same side/qty   -> funding gate
    BAD_LIFECYCLE:<r> duplicate/invalid/mismatched events (in denominator as UNKNOWN)
    CARRY_IN          OPEN < start, CLOSE in window (reported, outside cohort)
    RIGHT_CENSORED    OPEN without CLOSE and identity in independent open state (reported, outside cohort)
    ORPHAN_OPEN       OPEN without CLOSE and NOT in open state  (in denominator as UNKNOWN; orphan != open)
    ORPHAN_CLOSE      CLOSE without OPEN                        (in denominator as UNKNOWN)
  Independent CLOSE count != CLOSE events in extract -> cohort INVALID (no coverage verdict).
A5 Ledger: one file per key sha256(cohort_sha|rules|run_id), opened O_EXCL (a repeated run is refused, never
  summed); each row carries cohort sha/start/end/cut, rules, run_id, raw sha256 of both reads,
  evidence_available_at = t_b.
A7 Coverage (operational, NOT profitability, NOT a power gate): verdict MEASURABLE only if cohort valid,
  no bad event, OPEN/CLOSE counts match, BAD_LIFECYCLE == 0, every required leg has mature rows, mature CLOSE >=
  MIN_MATURE and UNCERTAIN share (unknown + scenario_only, count) <= MAX_UNKNOWN_SHARE (FPG-L1r2); otherwise
  INSUFFICIENT (data availability may still be confirmed separately). Shares are also reported by duration and
  by entry notional when the extract has it; no P/L anywhere. Status split: stable_zero / reserve_bound (future bound, not exact) /
  scenario_only / unknown (SCENARIO is uncertain, never 'exact').
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

try:
    from . import gate  # type: ignore
except ImportError:  # pragma: no cover
    import gate  # type: ignore

LEDGER_VERSION = 'FPG-L1r2'
MIN_MATURE = 20
MAX_UNKNOWN_SHARE = 0.20


def _int(x):
    return gate._int(x)


def _finite_pos(x):
    return gate._pos_finite(x)


def _event_ok(e):
    """-> normalized event or (None, reason)."""
    try:
        if e.get('kind') not in ('OPEN', 'CLOSE'):
            return None, 'BAD_KIND'
        for k in ('bot', 'symbol', 'trade_id', 'event_id'):
            if not isinstance(e.get(k), str) or not e[k]:
                return None, 'NULL_IDENTITY'
        side = e.get('side')
        if isinstance(side, bool) or side not in (1, -1):
            return None, 'INVALID_SIDE'
        qty = _finite_pos(e.get('qty_base'))
        if qty is None:
            return None, 'INVALID_QTY'
        ts = _int(e.get('ts_ms'))
        return dict(e, side=side, qty_base=qty, ts_ms=ts), None
    except (ValueError, TypeError, AttributeError):
        return None, 'INVALID_TS'


def reconcile(events, start_ms, cut_ms, independent_close_count, open_state_ids, independent_open_count=None):
    """events: list of dicts (kind OPEN|CLOSE, event_id, bot, symbol, trade_id, side, qty_base, ts_ms,
    optional entry_notional_usd on OPEN). open_state_ids: iterable of (bot, symbol, trade_id).
    FPG-L1r2 (Dot DOT-20261228-2200-FPG-LEDGER-R2 MAJOR 1): ANY bad event (unidentifiable, invalid or duplicate
    (bot, event_id)) invalidates the cohort (bad_events_invalid); duplicates are not inserted twice; independent
    OPEN count (when given) must match raw OPEN count before any filter."""
    open_state = {tuple(x) for x in open_state_ids}
    raw_counts = dict(events=len(events), OPEN=sum(1 for e in events if isinstance(e, dict) and e.get('kind') == 'OPEN'),
                      CLOSE=sum(1 for e in events if isinstance(e, dict) and e.get('kind') == 'CLOSE'))
    by_id, bad_events, seen_eid = {}, [], set()
    for e in events:
        n, why = _event_ok(e) if isinstance(e, dict) else (None, 'BAD_KIND')
        if n is None:
            ident = tuple(e.get(k) for k in ('bot', 'symbol', 'trade_id')) if isinstance(e, dict) else None
            bad_events.append(dict(identity=ident, reason=why))
            if ident is not None and all(isinstance(x, str) and x for x in ident):
                by_id.setdefault(ident, {'OPEN': [], 'CLOSE': [], 'bad': []})['bad'].append(why)
            continue
        eid = (n['bot'], n['event_id'])          # V3/V4 have separate tables -> scope per bot
        if eid in seen_eid:
            bad_events.append(dict(identity=(n['bot'], n['symbol'], n['trade_id']), reason='DUP_EVENT_ID'))
            by_id.setdefault((n['bot'], n['symbol'], n['trade_id']), {'OPEN': [], 'CLOSE': [], 'bad': []})['bad'].append('DUP_EVENT_ID')
            continue
        seen_eid.add(eid)
        by_id.setdefault((n['bot'], n['symbol'], n['trade_id']), {'OPEN': [], 'CLOSE': [], 'bad': []})[n['kind']].append(n)
    rows = []
    for ident in sorted(by_id):
        g = by_id[ident]
        row = dict(bot=ident[0], symbol=ident[1], trade_id=ident[2])
        o, c = g['OPEN'], g['CLOSE']
        if g['bad']:
            cls = f"BAD_LIFECYCLE:{g['bad'][0]}"
        elif len(o) > 1:
            cls = 'BAD_LIFECYCLE:DUP_OPEN'
        elif len(c) > 1:
            cls = 'BAD_LIFECYCLE:DUP_CLOSE'
        elif o and not c:
            cls = 'RIGHT_CENSORED' if ident in open_state else 'ORPHAN_OPEN'
            if o[0]['ts_ms'] > cut_ms:
                cls = 'BAD_LIFECYCLE:OPEN_AFTER_CUT'
        elif c and not o:
            cls = 'ORPHAN_CLOSE'
        else:
            o, c = o[0], c[0]
            row.update(side=o['side'], qty_base=o['qty_base'], filled_at=o['ts_ms'], closed_at=c['ts_ms'],
                       entry_notional_usd=_finite_pos(o.get('entry_notional_usd')))
            if o['side'] != c['side']:
                cls = 'BAD_LIFECYCLE:SIDE_MISMATCH'
            elif o['qty_base'] != c['qty_base']:
                cls = 'BAD_LIFECYCLE:QTY_MISMATCH'
            elif not o['ts_ms'] < c['ts_ms']:
                cls = 'BAD_LIFECYCLE:CLOSE_NOT_AFTER_FILL'
            elif c['ts_ms'] > cut_ms:
                cls = 'BAD_LIFECYCLE:CLOSE_AFTER_CUT'
            elif o['ts_ms'] < start_ms:
                cls = 'CARRY_IN'
            elif ident in open_state:
                cls = 'BAD_LIFECYCLE:CLOSED_BUT_IN_OPEN_STATE'
            else:
                cls = 'MATURE'
        row['lifecycle'] = cls
        rows.append(row)
    for ident in sorted(open_state - set(by_id)):
        rows.append(dict(bot=ident[0], symbol=ident[1], trade_id=ident[2], lifecycle='BAD_LIFECYCLE:STATE_WITHOUT_EVENT'))
    try:
        ind = _int(independent_close_count)
        valid = ind == raw_counts['CLOSE']
    except ValueError:
        ind, valid = None, False
    open_valid, ind_open = True, None
    if independent_open_count is not None:
        try:
            ind_open = _int(independent_open_count)
            open_valid = ind_open == raw_counts['OPEN']
        except ValueError:
            open_valid = False
    return dict(rows=rows, raw_counts=raw_counts, bad_events=bad_events, independent_close_count=ind,
                independent_open_count=ind_open, open_count_valid=open_valid,
                bad_events_invalid=bool(bad_events), cohort_valid=valid, start_ms=start_ms, cut_ms=cut_ms)


IN_DENOM = ('MATURE', 'BAD_LIFECYCLE', 'ORPHAN_OPEN', 'ORPHAN_CLOSE')


def evaluate(rec, inst_of, reads_a, reads_b):
    """Funding evaluation (gate FPG-1r3, unchanged) for MATURE rows; others carry their lifecycle status."""
    out = []
    for r in rec['rows']:
        cls = r['lifecycle']
        base = cls.split(':')[0]
        row = dict(r, in_denominator=base in IN_DENOM)
        if cls == 'MATURE':
            try:
                iid = inst_of(r['symbol'])
            except ValueError:
                iid = None
            a, b = reads_a.get(iid), reads_b.get(iid)
            g = gate.evaluate(dict(instId=iid, side=r['side'], filled_at=r['filled_at'], closed_at=r['closed_at']), a, b)
            row.update(instId=iid, status=g['status'], hit_count=g['hit_count'], bracket_complete=g['bracket_complete'],
                       evidence_available_at=g['usable_from'],
                       sha_a=a and a.get('sha256'), sha_b=b and b.get('sha256'))
        elif base in IN_DENOM:
            row['status'] = f'UNKNOWN({cls})'
        else:
            row['status'] = cls          # CARRY_IN / RIGHT_CENSORED: reported, outside cohort
        out.append(row)
    return out


def _bucket(status):
    if status == 'FUNDING_COMPLETE_ZERO':
        return 'stable_zero'
    if status == 'FUNDING_RESERVE_BOUND':
        return 'reserve_bound'               # upper bound, NOT an exact settlement (Dot R2 MAJOR 2)
    if status == 'FUNDING_RESERVE_SCENARIO':
        return 'scenario_only'
    return 'unknown'


def coverage(rec, rows, required_bots=None):
    """FPG-L1r2: threshold on UNCERTAIN share (unknown + scenario_only) / n; every required bot (leg) needs
    mature rows; bad events / OPEN count mismatch -> not MEASURABLE."""
    den = [r for r in rows if r['in_denominator']]
    b = {k: 0 for k in ('stable_zero', 'reserve_bound', 'scenario_only', 'unknown')}
    for r in den:
        b[_bucket(r['status'])] += 1
    n = len(den)
    mature = sum(1 for r in den if r['lifecycle'] == 'MATURE')
    bad = sum(1 for r in den if r['lifecycle'].startswith('BAD_LIFECYCLE'))
    uncertain = b['unknown'] + b['scenario_only']

    def share(weight):
        ws = [(weight(r), _bucket(r['status'])) for r in den]
        if not ws or any(w is None for w, _ in ws):
            return None                  # weight unknown for some row -> no share (never imputed)
        tot = sum(w for w, _ in ws)
        return sum(w for w, k in ws if k in ('unknown', 'scenario_only')) / tot if tot > 0 else None

    dur = share(lambda r: (r['closed_at'] - r['filled_at']) if r['lifecycle'] == 'MATURE' else None)
    notl = share(lambda r: r.get('entry_notional_usd') if r['lifecycle'] == 'MATURE' else None)
    unknown_share = (b['unknown'] / n) if n else None
    reasons = []
    if not rec['cohort_valid']:
        reasons.append('CLOSE_COUNT_MISMATCH')
    if rec.get('bad_events_invalid', True):
        reasons.append('BAD_EVENTS')
    if not rec.get('open_count_valid', True):
        reasons.append('OPEN_COUNT_MISMATCH')
    if bad:
        reasons.append('BAD_LIFECYCLE')
    for bot in sorted(required_bots or ()):
        if not any(r['lifecycle'] == 'MATURE' and r.get('bot') == bot for r in den):
            reasons.append(f'MISSING_LEG:{bot}')
    if mature < MIN_MATURE:
        reasons.append(f'MATURE<{MIN_MATURE}')
    uncertain_share = (uncertain / n) if n else None
    if uncertain_share is None or uncertain_share > MAX_UNKNOWN_SHARE:
        reasons.append('UNCERTAIN_SHARE')
    return dict(ledger=LEDGER_VERSION, rules=gate.RULES_VERSION, n_denominator=n, mature=mature, bad_lifecycle=bad,
                buckets=b, unknown_share_count=unknown_share, uncertain_share_count=uncertain_share,
                uncertain_share_duration=dur, uncertain_share_notional=notl,
                outside=dict(carry_in=sum(1 for r in rows if r['lifecycle'] == 'CARRY_IN'),
                             right_censored=sum(1 for r in rows if r['lifecycle'] == 'RIGHT_CENSORED')),
                raw_counts=rec['raw_counts'], independent_close_count=rec['independent_close_count'],
                independent_open_count=rec.get('independent_open_count'), bad_events=len(rec.get('bad_events', [])),
                verdict='MEASURABLE' if not reasons else 'INSUFFICIENT', reasons=reasons,
                note='operational coverage only; not profitability; no financial GO; UNKNOWN != zero')


def run_key(cohort_sha, run_id):
    return hashlib.sha256(f'{cohort_sha}|{gate.RULES_VERSION}|{LEDGER_VERSION}|{run_id}'.encode()).hexdigest()[:24]


def write_ledger(outdir, cohort_sha, run_id, rec, rows, summary):
    """Append-only: O_EXCL on <key>.jsonl; a repeated (cohort, rules, run) is refused, never summed."""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    key = run_key(cohort_sha, run_id)
    path = out / f'{key}.jsonl'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    meta = dict(cohort_sha=cohort_sha, start_ms=rec['start_ms'], cut_ms=rec['cut_ms'], rules=gate.RULES_VERSION,
                ledger=LEDGER_VERSION, run_id=run_id, key=key)
    with os.fdopen(fd, 'w') as f:
        for r in rows:
            f.write(json.dumps(dict(meta, **r), sort_keys=True, default=str) + '\n')
        f.write(json.dumps(dict(meta, summary=summary), sort_keys=True) + '\n')
    return path

