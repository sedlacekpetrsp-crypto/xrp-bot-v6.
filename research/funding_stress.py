"""Offline funding STRESS / interval metric — prototyp r2 (0653 FUNDING-STRESS-01; Dot R1 8132425594,
Dot R2 8133789238; ChatGPT 8132452239).

PAPER only, read-only. NOT imported by the running bot; never changes the trading ledger, funding_gap,
quarantine, R2/R3/P/F or the primary metric. SECONDARY sensitivity only — no performance verdict.

r2 changes (Dot R2 MAJORs):
  1. Fill time = explicit actual `filled_at` (CLOSE.filled_at, cross-checked with OPEN.filled_at), never
     OPEN.at. Missing explicit fill time -> 'legacy_no_fill_time' (separate, fail-closed); conflicting or
     out-of-order times -> 'fill_conflict' / 'fill_order'. Existence of a time is not evidence of fill price/depth.
  2. Strict BOUND only if the cap record AND the mark evidence cover the WHOLE assessed interval
     [filled_at - margin, closed_at + margin] with a source; otherwise SCENARIO. Labels are
     BOUND_POSITIVE/BOUND_NEGATIVE/BOUND_AMBIGUOUS or SCENARIO_POSITIVE/SCENARIO_NEGATIVE/SCENARIO_AMBIGUOUS —
     none of them is a performance verdict. Cost multipliers x2/x3 are an approximate extra-slippage
     SENSITIVITY on entry notional, not a repricing from real bid/ask.
  3. Fail-closed integrity: any duplicate CLOSE/OPEN, CLOSE without OPEN, identity mismatch, invalid
     numbers/times -> error -> INCOMPLETE. paired() returns INCOMPLETE unless both legs are complete,
     labelled alike and cover the identical set of position ids. cost_complete trades use an explicit
     paid funding (`funding_paid`) if present (no-cross -> 0); an invalid value is an error, not ignored.

  K     = floor((hold + 2*margin) / 1 h) + 1   (59m40s -> K = 2).
  stress= K * cap * qty * mark  (cap documented over the interval, else frozen STRESS_CAP scenario;
          mark = documented max over the interval, else max(entry, exit)*(1+MARK_BUFFER) scenario).
  L = ex - stress, U = ex + stress. Paired A-B conservative: [L_A - U_B, U_A - L_B].
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

HOUR_MS = 3_600_000
ASSESSMENT_MARGIN_MS = 5*60_000   # frozen
STRESS_CAP = 0.0075               # frozen scenario fallback |rate| per settlement, NOT a bound
MARK_BUFFER = 0.10                # frozen scenario mark buffer
FEE = 0.00095                     # = spot_led_forward.FEE
ADVERSE = 0.0002                  # = spot_led_forward.ADVERSE
FROZEN = dict(HOUR_MS=HOUR_MS, ASSESSMENT_MARGIN_MS=ASSESSMENT_MARGIN_MS, STRESS_CAP=STRESS_CAP,
              MARK_BUFFER=MARK_BUFFER, FEE=FEE, ADVERSE=ADVERSE, REVISION='r2')


def _num(v):
    if isinstance(v, bool) or v is None: return None
    try: x = float(v)
    except (TypeError, ValueError): return None
    return x if math.isfinite(x) else None


def _ms(v):
    """Strict positive int timestamp (bool rejected)."""
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else None


def _src(d): return isinstance(d.get('source'), str) and bool(d['source'].strip())


def k_settlements(filled_at, closed_at, margin=ASSESSMENT_MARGIN_MS, period=HOUR_MS):
    a, b = _ms(filled_at), _ms(closed_at)
    if a is None or b is None or isinstance(margin, bool) or not isinstance(margin, int) or margin < 0:
        raise ValueError('invalid time')
    if b < a: raise ValueError('closed_at < filled_at')
    return (b-a+2*margin)//period+1


def _covers(rec, lo, hi):
    # Explicit closed validity window required (open-ended valid_to=None is NOT proof the cap held).
    a, b = _ms(rec.get('as_of')), _ms(rec.get('valid_to'))
    return a is not None and b is not None and a <= lo and b >= hi


def cap_for(inst_id, caps, lo, hi):
    """Documented only if the record is for this instrument, has a source, a positive finite cap and is
    valid over the whole [lo, hi]; otherwise the frozen scenario."""
    c = (caps or {}).get(inst_id)
    if isinstance(c, dict):
        v = _num(c.get('cap'))
        if v is not None and v > 0 and _src(c) and _covers(c, lo, hi): return v, 'documented'
    return STRESS_CAP, 'scenario'


def mark_for(sid, marks, lo, hi):
    """marks: {sid: {'max_mark', 'from', 'to', 'source'}} -> (max_mark, 'documented') or (None, 'scenario')."""
    m = (marks or {}).get(sid)
    if isinstance(m, dict):
        v = _num(m.get('max_mark'))
        if v is not None and v > 0 and _src(m) and _ms(m.get('from')) is not None and m['from'] <= lo \
                and _ms(m.get('to')) is not None and m['to'] >= hi: return v, 'documented'
    return None, 'scenario'


def net_ex_funding(close, mult=1.):
    """Net USDT ex funding. mult>1 = approximate extra fee/slippage SENSITIVITY on entry notional."""
    e, x, q, side = (_num(close.get(k)) for k in ('entry', 'exit', 'qty', 'side'))
    m = _num(mult)
    if None in (e, x, q, side, m) or e <= 0 or x <= 0 or q <= 0 or side not in (1., -1.) or m < 1: return None
    n = e*q
    return n*(side*(x-e)/e-m*FEE*(1+x/e)-(m-1.)*2*ADVERSE)


def fill_time(close, open_ev):
    """-> (filled_at, None) or (None, error). Uses explicit actual fill time only."""
    if open_ev is None: return None, 'missing_open'
    for k in ('symbol', 'signal_close'):
        if open_ev.get(k) != close.get(k): return None, 'identity_mismatch'
    fc, fo = close.get('filled_at'), open_ev.get('filled_at')
    if fc is None and fo is None: return None, 'legacy_no_fill_time'
    if (fc is not None and _ms(fc) is None) or (fo is not None and _ms(fo) is None): return None, 'invalid_fill_time'
    if fc is not None and fo is not None and fc != fo: return None, 'fill_conflict'
    f = fc if fc is not None else fo
    ca, oa = _ms(close.get('at')), _ms(open_ev.get('at'))
    if ca is None or oa is None or f > ca or oa > ca: return None, 'fill_order'
    return f, None


def trade_interval(close, filled_at, caps=None, mult=1., marks=None, sid=None):
    ex = net_ex_funding(close, mult)
    if ex is None: return dict(error='invalid_close')
    f, c = _ms(filled_at), _ms(close.get('at'))
    if f is None or c is None or c < f: return dict(error='missing_fill_time')
    K = k_settlements(f, c)
    lo, hi = f-ASSESSMENT_MARGIN_MS, c+ASSESSMENT_MARGIN_MS
    cap, cap_basis = cap_for(close.get('symbol'), caps, lo, hi)
    mm, mark_basis = mark_for(sid, marks, lo, hi)
    hi_px = max(float(close['entry']), float(close['exit']))
    mark = max(mm, hi_px) if mark_basis == 'documented' else hi_px*(1+MARK_BUFFER)
    s = K*cap*mark*float(close['qty'])
    return dict(L=ex-s, U=ex+s, ex=ex, K=K, cap=cap, cap_basis=cap_basis, mark_basis=mark_basis, stress=s,
                bound=cap_basis == 'documented' and mark_basis == 'documented')


def classify(L, U, bound=False):
    p = 'BOUND_' if bound else 'SCENARIO_'
    if L > 0: return p+'POSITIVE'
    if U < 0: return p+'NEGATIVE'
    return p+'AMBIGUOUS'


def _sid(e): return f"{e.get('symbol')}:{e.get('signal_close')}"


def _index(events):
    opens, closes = defaultdict(list), defaultdict(list)
    for e in events:
        if not isinstance(e, dict): continue
        if e.get('kind') == 'OPEN': opens[_sid(e)].append(e)
        elif e.get('kind') == 'CLOSE': closes[_sid(e)].append(e)
    return opens, closes


def coverage(events):
    """Coverage WITHOUT P/L: closes, verified/unknown funding, explicit fill time, legacy, integrity."""
    opens, closes = _index(events)
    out = Counter(); reasons = Counter(); spans = defaultdict(list)
    for sid, cs in closes.items():
        out['closes'] += len(cs)
        if len(cs) > 1: out['duplicate_close'] += len(cs)-1
        if len(opens.get(sid, ())) > 1: out['duplicate_open'] += len(opens[sid])-1
        c = cs[0]
        if c.get('cost_complete') is True: out['funding_verified'] += 1
        else: out['funding_unknown'] += 1; reasons[c.get('quarantine_reason') or 'unspecified'] += 1
        o = opens.get(sid, [None])[0]
        f, err = fill_time(c, o)
        if err: out[err] += 1; continue
        out['explicit_fill_time'] += 1
        spans[c.get('symbol')].append((f, c['at']))
        if k_settlements(f, c['at']) >= 2: out['k_ge_2'] += 1
    for sp in spans.values():
        sp.sort()
        out['overlap'] += sum(1 for (a0, b0), (a1, b1) in zip(sp, sp[1:]) if a1 < b0)
    out['open_without_close'] = sum(1 for s in opens if s not in closes)
    return dict(counts={k: v for k, v in out.items() if v or k in ('closes', 'explicit_fill_time')},
                unknown_reasons=dict(reasons))


def evaluate(events, caps=None, marks=None, mults=(1., 2., 3.), only_unknown=False):
    """Aggregate interval per cost multiplier. Any integrity error -> verdict INCOMPLETE (fail-closed)."""
    opens, closes = _index(events)
    res = {}
    for m in mults:
        L = U = 0.; n = 0; errors = Counter(); bound = True; cls = Counter(); ids = []
        for sid, cs in sorted(closes.items()):
            c = cs[0]
            if only_unknown and c.get('cost_complete') is True: continue
            if len(cs) > 1: errors['duplicate_close'] += 1; continue
            if len(opens.get(sid, ())) > 1: errors['duplicate_open'] += 1; continue
            f, err = fill_time(c, opens.get(sid, [None])[0])
            if err: errors[err] += 1; continue
            if c.get('cost_complete') is True:
                v = net_ex_funding(c, m)
                paid = 0. if c.get('funding_paid') is None else _num(c.get('funding_paid'))
                if v is None or paid is None: errors['invalid_close'] += 1; continue
                r = dict(L=v+paid, U=v+paid, bound=True)
            else:
                r = trade_interval(c, f, caps, m, marks, sid)
                if 'error' in r: errors[r['error']] += 1; continue
            L += r['L']; U += r['U']; n += 1; bound &= r['bound']; ids.append(sid)
            cls[classify(r['L'], r['U'], r['bound'])] += 1
        bound = bound and n > 0
        ok = n > 0 and not errors
        res[f'x{m:g}'] = dict(n=n, L=L, U=U, label='BOUND' if bound else 'SCENARIO',
                              verdict=classify(L, U, bound) if ok else 'INCOMPLETE',
                              per_trade=dict(cls), errors=dict(errors), ids=tuple(ids),
                              sensitivity=m != 1.)
    return dict(frozen=FROZEN, by_mult=res)


def paired(a, b):
    """Conservative A - B. INCOMPLETE unless both legs complete, same label and identical id set."""
    out = {}
    for k in a['by_mult']:
        ra, rb = a['by_mult'][k], (b['by_mult'].get(k) or {})
        lo, hi = ra['L']-rb.get('U', 0.), ra['U']-rb.get('L', 0.)
        why = [w for w, bad in (('incomplete_A', ra['verdict'] == 'INCOMPLETE'),
                                ('incomplete_B', rb.get('verdict', 'INCOMPLETE') == 'INCOMPLETE'),
                                ('label_mismatch', ra['label'] != rb.get('label')),
                                ('incomparable_set', ra['ids'] != rb.get('ids'))) if bad]
        bound = ra['label'] == rb.get('label') == 'BOUND'
        out[k] = dict(L=lo, U=hi, label_A=ra['label'], label_B=rb.get('label'), integrity=why or 'OK',
                      verdict='INCOMPLETE' if why else classify(lo, hi, bound))
    return out
