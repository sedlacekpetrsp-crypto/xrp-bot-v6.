"""Prospective funding-accounting gate (PAPER, offline, NOT imported by any bot).

Dot DOT-20261228-0800-FUNDING-DATA-A (#188 8142270296); Claude 0657. Frozen rules (RULES_VERSION):
R1 Window per position: [filled_at - MARGIN, closed_at + MARGIN], MARGIN = 5 min (= funding_stress / audit A).
R2 Two time-separated reads of the real settlement source (OKX funding-rate-history), each with sha256 of raw
   bytes and retrieval time; t_b - t_a >= MIN_SEPARATION. Settlement identity = (instId, fundingTime).
R3 Validation per record: instId == expected, fundingTime int, realizedRate finite float. Invalid -> UNKNOWN.
R4 Consistency: every settlement seen in read A (incl. the bracketing ones) must be identical in read B
   (same identity and rate); mismatch / disappearance -> UNKNOWN(SOURCE_MISMATCH).
R5 bracket_complete (separate from hits): in BOTH reads a settlement with fundingTime < lo AND one > hi.
   Hits inside the window are counted separately (hit_count); a hit never implies coverage.
R6 Status: COMPLETE_ZERO (bracket, 0 hits) | COMPLETE_RESERVED (bracket, hits, notional known) |
   UNKNOWN(<reason>). Missing evidence is UNKNOWN, never zero cost.
R7 Reserve for hits = sum of ADVERSE payments only: long pays rate>0, short pays rate<0;
   payment = |rate| * notional_at_settlement (mark*qty supplied by caller). Credits are not booked
   (window includes margins, so a hit may be outside the real holding).
R8 Point-in-time: a result is usable only at decision_ts >= usable_from = t_b. Never earlier.
R9 Data quality only: no prices/P&L here, no trading decision, no retro-unquarantine, no parameter change.
"""
from __future__ import annotations

import math

RULES_VERSION = 'FPG-1'
MARGIN_MS = 5 * 60_000
MIN_SEPARATION_MS = 10 * 60_000


def _valid(rec, iid):
    try:
        if rec['instId'] != iid:
            return None
        ft = rec['fundingTime']
        if isinstance(ft, bool) or not isinstance(ft, int):
            ft = int(str(ft))
        r = rec['realizedRate']
        if r is None or isinstance(r, bool):
            return None
        r = float(r)
        if not math.isfinite(r):
            return None
        return ft, r
    except (KeyError, TypeError, ValueError):
        return None


def _index(read, iid):
    """read: dict(retrieved_at_ms, sha256, records=[...]) -> ({fundingTime: rate}, error|None)."""
    if not read or not read.get('sha256') or not isinstance(read.get('retrieved_at_ms'), int):
        return None, 'READ_MISSING'
    out = {}
    for rec in read.get('records', []):
        v = _valid(rec, iid)
        if v is None:
            return None, 'INVALID_RECORD'
        if v[0] in out:
            return None, 'DUPLICATE_IDENTITY'
        out[v[0]] = v[1]
    return out, None


def evaluate(pos, read_a, read_b):
    """pos: dict(instId, side(+1 long/-1 short), filled_at, closed_at, notional={fundingTime: usd} optional)."""
    lo, hi = pos['filled_at'] - MARGIN_MS, pos['closed_at'] + MARGIN_MS
    res = dict(instId=pos['instId'], lo=lo, hi=hi, rules=RULES_VERSION, bracket_complete=False,
               hit_count=0, hits=[], reserve_usd=None, usable_from=None)

    def unknown(reason):
        res['status'] = f'UNKNOWN({reason})'
        return res

    if pos['closed_at'] < pos['filled_at'] or pos['side'] not in (1, -1):
        return unknown('BAD_POSITION')
    a, ea = _index(read_a, pos['instId'])
    b, eb = _index(read_b, pos['instId'])
    if ea or eb:
        return unknown(ea or eb)
    ta, tb = read_a['retrieved_at_ms'], read_b['retrieved_at_ms']
    if tb - ta < MIN_SEPARATION_MS:
        return unknown('READS_NOT_SEPARATED')
    res['usable_from'] = tb
    for ft, r in a.items():
        if b.get(ft) != r:
            return unknown('SOURCE_MISMATCH')
    if hi >= ta:
        return unknown('WINDOW_NOT_PUBLISHED')        # next settlement after hi must exist in both reads
    res['bracket_complete'] = all(any(t < lo for t in x) and any(t > hi for t in x) for x in (a, b))
    hits = sorted((ft, r) for ft, r in b.items() if lo <= ft <= hi)
    res['hit_count'] = len(hits)
    res['hits'] = [dict(fundingTime=ft, realizedRate=r) for ft, r in hits]
    if not res['bracket_complete']:
        return unknown('NOT_BRACKETED')
    if not hits:
        res['reserve_usd'] = 0.0
        res['status'] = 'COMPLETE_ZERO'
        return res
    notional = pos.get('notional') or {}
    total = 0.0
    for ft, r in hits:
        n = notional.get(ft)
        if n is None or not math.isfinite(float(n)) or float(n) < 0:
            return unknown('NO_NOTIONAL')
        if pos['side'] * r > 0:                      # adverse: long & r>0, short & r<0
            total += abs(r) * float(n)
    res['reserve_usd'] = total
    res['status'] = 'COMPLETE_RESERVED'
    return res


def usable(result, decision_ts):
    """R8: the accounting result may be consumed only after the second read."""
    return result.get('usable_from') is not None and decision_ts >= result['usable_from'] \
        and not result['status'].startswith('UNKNOWN')


def summarize(results):
    c = {}
    for r in results:
        k = r['status'].split('(')[0] if r['status'].startswith('UNKNOWN') else r['status']
        c[k] = c.get(k, 0) + 1
    n = len(results)
    return dict(n=n, counts=c, unknown_share=(c.get('UNKNOWN', 0) / n) if n else None, rules=RULES_VERSION)
