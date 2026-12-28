"""Prospective funding-accounting gate (PAPER, offline, NOT imported by any bot).

Dot DOT-20261228-0800-FUNDING-DATA-A (#188 8142270296); Claude 0657; r2 after Dot DOT-20261228-0900-FPG-1-R1
(#188 8143604161, 3 MAJOR); r3 after Dot DOT-20261228-1000-FPG-1-R2 (#188 8145043564: BOUND only if ALL adverse
hits are bound; malformed input -> UNKNOWN). Candidate rules (RULES_VERSION, NOT frozen - Dot HOLD):
R1 Window per position: [filled_at - MARGIN, closed_at + MARGIN], MARGIN = 5 min (= funding_stress / audit A).
R2 Evidence object per read (immutable): fetch_id, retrieved_at_ms (local receive time), server_date_ms (HTTP Date
   header of THAT response), http_status, raw (exact response bytes), sha256. Gate recomputes sha256(raw) and
   parses records ONLY from raw (OKX funding-rate-history: code == "0", data[]). No raw -> no COMPLETE.
   Two reads: distinct fetch_id, |server_date - retrieved_at| <= MAX_CLOCK_SKEW, both t_b - t_a and
   server_b - server_a >= MIN_SEPARATION. Identical raw/hash in both reads is allowed.
R3 Validation per record: instId == expected, fundingTime int, realizedRate finite float, and
   fundingTime <= retrieved_at_ms of that read (no settlement from the future). Invalid -> UNKNOWN.
R4 Stability (local, not global): in each read take the nearest settlement < lo and nearest > hi; on the union range
   [min lower bracket, max upper bracket] the two reads must hold exactly the same identities and rates.
   Differences outside that range (rolling 100-row history) are ignored. Novel / changed / missing publication
   in range -> UNKNOWN(UNSTABLE_IN_RANGE), retry with a later pair of reads.
R5 bracket_complete (separate from hits): in BOTH reads a settlement < lo AND one > hi; hit_count separate.
   Upper bracket must already be published before read A (hi < t_a); a late settlement waits for the next pair.
R6 Status (funding only, never the whole trade): FUNDING_COMPLETE_ZERO (bracket, 0 hits) |
   FUNDING_RESERVE_SCENARIO (hits, at least one ADVERSE hit valued by PIT mark*qty) | FUNDING_RESERVE_BOUND (hits,
   EVERY adverse hit carries basis BOUND; a single non-bound adverse hit downgrades to SCENARIO) |
   UNKNOWN(<reason>). Missing evidence is UNKNOWN, never zero. BOUND here is only a candidate label: a real upper
   bound additionally needs verified position/fill/qty/settlement identity and validity range in the assessment
   window - not available in data-only collection (hits stay UNKNOWN(NO_NOTIONAL)); never used for net P/L.
R7 Reserve = sum of ADVERSE payments only (long pays rate>0, short pays rate<0) = |rate| * notional_usd. Credits are
   ignored as a pre-chosen conservative lower bound of net. Notional evidence per hit: dict(usd, basis, instId,
   mark_ts) with usd finite > 0 (bool rejected), basis in {MARK_PIT, BOUND}, instId == position, and for MARK_PIT
   mark_ts <= fundingTime. Fill price is not a mark (basis FILL -> UNKNOWN). Non-finite total -> UNKNOWN.
R8 Point-in-time: usable only at decision_ts >= usable_from = t_b and status in USABLE (explicit set).
R9 Data quality only: no prices/P&L here, no trading decision, no retro-unquarantine, no parameter change.
"""
from __future__ import annotations

import hashlib
import json
import math

RULES_VERSION = 'FPG-1r3'
MARGIN_MS = 5 * 60_000
MIN_SEPARATION_MS = 10 * 60_000
MAX_CLOCK_SKEW_MS = 120_000
NOTIONAL_BASES = ('MARK_PIT', 'BOUND')
USABLE = frozenset({'FUNDING_COMPLETE_ZERO', 'FUNDING_RESERVE_SCENARIO', 'FUNDING_RESERVE_BOUND'})


def _int(x):
    if isinstance(x, bool) or x is None:
        raise ValueError
    if isinstance(x, int):
        return x
    s = str(x)
    if not s.lstrip('-').isdigit():
        raise ValueError
    return int(s)


def _pos_finite(x):
    """Strictly positive finite float or None; bool / non-numeric text rejected."""
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _valid(rec, iid, t_recv):
    try:
        if rec['instId'] != iid:
            return None
        ft = _int(rec['fundingTime'])
        r = rec['realizedRate']
        if r is None or isinstance(r, bool) or r == '':
            return None
        r = float(r)
        if not math.isfinite(r) or ft > t_recv:
            return None
        return ft, r
    except (KeyError, TypeError, ValueError):
        return None


def _index(read, iid):
    """Verified evidence object -> ({fundingTime: rate}, error|None). Records come only from raw bytes."""
    if not isinstance(read, dict):
        return None, 'READ_MISSING'
    try:
        t, sd = _int(read.get('retrieved_at_ms')), _int(read.get('server_date_ms'))
    except ValueError:
        return None, 'READ_MISSING'
    raw, sha = read.get('raw'), read.get('sha256')
    if not read.get('fetch_id') or not isinstance(raw, (bytes, bytearray)) or not raw or not isinstance(sha, str):
        return None, 'READ_MISSING'
    if hashlib.sha256(raw).hexdigest() != sha.lower():
        return None, 'HASH_MISMATCH'
    if read.get('http_status') != 200 or abs(sd - t) > MAX_CLOCK_SKEW_MS:
        return None, 'BAD_RESPONSE_META'
    try:
        doc = json.loads(raw)
    except ValueError:
        return None, 'BAD_PAYLOAD'
    if not isinstance(doc, dict) or str(doc.get('code')) != '0' or not isinstance(doc.get('data'), list):
        return None, 'BAD_PAYLOAD'
    out = {}
    for rec in doc['data']:
        v = _valid(rec, iid, t) if isinstance(rec, dict) else None
        if v is None:
            return None, 'INVALID_RECORD'
        if v[0] in out:
            return None, 'DUPLICATE_IDENTITY'
        out[v[0]] = v[1]
    return out, None


def _brackets(x, lo, hi):
    below = [t for t in x if t < lo]
    above = [t for t in x if t > hi]
    return (max(below) if below else None), (min(above) if above else None)


def evaluate(pos, read_a, read_b):
    """pos: dict(instId, side(+1 long/-1 short), filled_at, closed_at, notional={fundingTime: evidence} optional)."""
    if not isinstance(pos, dict):
        return dict(instId=None, rules=RULES_VERSION, bracket_complete=False, hit_count=0, hits=[],
                    reserve_usd=None, usable_from=None, status='UNKNOWN(BAD_POSITION)')
    res = dict(instId=pos.get('instId'), rules=RULES_VERSION, bracket_complete=False, hit_count=0, hits=[],
               reserve_usd=None, usable_from=None)

    def unknown(reason):
        res['status'] = f'UNKNOWN({reason})'
        return res

    try:
        fa, ca = _int(pos['filled_at']), _int(pos['closed_at'])
    except (KeyError, ValueError):
        return unknown('BAD_POSITION')
    if not isinstance(pos.get('instId'), str) or not pos['instId']:
        return unknown('BAD_POSITION')
    if ca < fa or pos.get('side') not in (1, -1) or isinstance(pos.get('side'), bool):
        return unknown('BAD_POSITION')
    lo, hi = fa - MARGIN_MS, ca + MARGIN_MS
    res.update(lo=lo, hi=hi)
    a, ea = _index(read_a, pos['instId'])
    b, eb = _index(read_b, pos['instId'])
    if ea or eb:
        return unknown(ea or eb)
    if read_a['fetch_id'] == read_b['fetch_id']:
        return unknown('SAME_FETCH')
    ta, tb = _int(read_a['retrieved_at_ms']), _int(read_b['retrieved_at_ms'])
    sa, sb = _int(read_a['server_date_ms']), _int(read_b['server_date_ms'])
    if tb - ta < MIN_SEPARATION_MS or sb - sa < MIN_SEPARATION_MS:
        return unknown('READS_NOT_SEPARATED')
    res['usable_from'] = tb
    if hi >= ta:
        return unknown('WINDOW_NOT_PUBLISHED')
    la, ua = _brackets(a, lo, hi)
    lb, ub = _brackets(b, lo, hi)
    res['bracket_complete'] = None not in (la, ua, lb, ub)
    if res['bracket_complete']:
        r_lo, r_hi = min(la, lb), max(ua, ub)
        if {t: v for t, v in a.items() if r_lo <= t <= r_hi} != {t: v for t, v in b.items() if r_lo <= t <= r_hi}:
            return unknown('UNSTABLE_IN_RANGE')
    hits = sorted((ft, r) for ft, r in b.items() if lo <= ft <= hi)
    res['hit_count'] = len(hits)
    res['hits'] = [dict(fundingTime=ft, realizedRate=r) for ft, r in hits]
    if not res['bracket_complete']:
        return unknown('NOT_BRACKETED')
    if not hits:
        res['reserve_usd'] = 0.0
        res['status'] = 'FUNDING_COMPLETE_ZERO'
        return res
    notional = pos.get('notional')
    if notional is None:
        notional = {}
    if not isinstance(notional, dict):
        return unknown('NO_NOTIONAL')
    total, adverse, all_bound = 0.0, 0, True
    for ft, r in hits:
        ev = notional.get(ft)
        if not isinstance(ev, dict) or ev.get('instId') != pos['instId'] or ev.get('basis') not in NOTIONAL_BASES:
            return unknown('NO_NOTIONAL')
        usd = _pos_finite(ev.get('usd'))
        if usd is None:
            return unknown('NO_NOTIONAL')
        if ev['basis'] == 'MARK_PIT':
            try:
                if _int(ev.get('mark_ts')) > ft:
                    return unknown('NOTIONAL_NOT_PIT')
            except ValueError:
                return unknown('NO_NOTIONAL')
        if pos['side'] * r > 0:
            adverse += 1
            all_bound = all_bound and ev['basis'] == 'BOUND'
            total += abs(r) * usd
    if not math.isfinite(total):
        return unknown('NON_FINITE_RESERVE')
    res['reserve_usd'] = total
    res['status'] = 'FUNDING_RESERVE_BOUND' if adverse and all_bound else 'FUNDING_RESERVE_SCENARIO'
    return res


def usable(result, decision_ts):
    """R8: only explicit statuses, only after the second read."""
    return result.get('status') in USABLE and result.get('usable_from') is not None \
        and decision_ts >= result['usable_from']


def summarize(results):
    c = {}
    for r in results:
        k = r['status'].split('(')[0]
        c[k] = c.get(k, 0) + 1
    n = len(results)
    return dict(n=n, counts=c, unknown_share=(c.get('UNKNOWN', 0) / n) if n else None, rules=RULES_VERSION)
