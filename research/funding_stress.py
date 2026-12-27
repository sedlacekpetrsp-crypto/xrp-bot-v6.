"""Offline funding STRESS / interval metric — prototyp (0653 FUNDING-STRESS-01, Dot 8132425594, ChatGPT 8132452239).

PAPER only, read-only. NOT imported by the running bot; never changes the trading ledger, funding_gap,
quarantine, R2/R3/P/F or the primary metric. It adds a SECONDARY sensitivity next to it.

Per closed position with unproven funding it brackets the unknown funding cash flow:
  K        = number of settlements that can hit the holding window. Frozen assumption: shortest period
             1 h, settlement time may move / be assessed up to ASSESSMENT_MARGIN_MS late or early, so
             K = floor((hold + 2*margin) / 1 h) + 1  (59m40s hold -> K = 2, Dot Q3 example).
  notional = qty * mark at settlement. Mark is not stored -> scenario upper bound
             qty * max(entry, exit, max_mark?) * (1 + MARK_BUFFER).
  cap      = |funding rate| bound per instrument. Documented (instId, as_of, source, value) -> 'documented';
             otherwise the frozen STRESS_CAP fallback -> 'scenario'.
  debit    = K * cap * notional (always against us)  -> lower end L = net_ex_funding - debit
  credit   = K * cap * notional (always for us)      -> upper end U = net_ex_funding + credit
A result is labelled BOUND only if every trade has a documented cap AND a documented max mark AND a
validated K; otherwise STRESS_SCENARIO (sensitivity, not a mathematical bound). Paired A/B is
conservative: L_A - U_B (not the same stress subtracted from both).

Classification (Dot Q4): L > 0 -> POSITIVE_UNDER_STRESS (candidate for next safe PAPER step, never proof);
U < 0 -> NEGATIVE_EVEN_BEST_CASE; otherwise AMBIGUOUS (no further loop on it).
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

HOUR_MS = 3_600_000
ASSESSMENT_MARGIN_MS = 5*60_000   # frozen: settlement time drift / minute-level assessment, both edges
STRESS_CAP = 0.0075               # frozen scenario fallback |rate| per settlement (0.75 %), NOT a bound
MARK_BUFFER = 0.10                # frozen: mark at settlement may exceed max(entry, exit) by 10 % (scenario)
FEE = 0.00095                     # = spot_led_forward.FEE (per side, on notional)
ADVERSE = 0.0002                  # = spot_led_forward.ADVERSE (2 bp per fill)
FROZEN = dict(HOUR_MS=HOUR_MS, ASSESSMENT_MARGIN_MS=ASSESSMENT_MARGIN_MS, STRESS_CAP=STRESS_CAP,
              MARK_BUFFER=MARK_BUFFER, FEE=FEE, ADVERSE=ADVERSE)


def _num(v):
    if isinstance(v, bool) or v is None: return None
    try: x = float(v)
    except (TypeError, ValueError): return None
    return x if math.isfinite(x) else None


def k_settlements(filled_at, closed_at, margin=ASSESSMENT_MARGIN_MS, period=HOUR_MS):
    """Max number of settlements that can hit [filled_at, closed_at] under the frozen assumption."""
    a, b = int(filled_at), int(closed_at)
    if b < a: raise ValueError('closed_at < filled_at')
    return (b-a+2*margin)//period+1


def cap_for(inst_id, caps, at):
    """caps: {instId: {'cap': abs rate, 'as_of': ms, 'valid_to': ms|None, 'source': str}}.
    Documented only if the record is for this instrument, positive, finite and valid at `at`."""
    c = (caps or {}).get(inst_id)
    if isinstance(c, dict):
        v = _num(c.get('cap'))
        as_of, to = c.get('as_of'), c.get('valid_to')
        if (v is not None and v > 0 and isinstance(c.get('source'), str) and c['source']
                and isinstance(as_of, int) and as_of <= at and (to is None or (isinstance(to, int) and at <= to))):
            return v, 'documented'
    return STRESS_CAP, 'scenario'


def net_ex_funding(close, mult=1.):
    """Net USDT ex funding at cost multiplier `mult`. Prices already include 1x adverse slippage."""
    e, x, q, side = (_num(close.get(k)) for k in ('entry', 'exit', 'qty', 'side'))
    if None in (e, x, q, side) or e <= 0 or x <= 0 or q <= 0 or side not in (1., -1.): return None
    n = e*q
    return n*(side*(x-e)/e-mult*FEE*(1+x/e)-(mult-1.)*2*ADVERSE)


def trade_interval(close, open_at, caps=None, mult=1., max_mark=None):
    """-> dict(L, U, ex, K, cap, cap_basis, mark_basis, bound) or dict(error=...)."""
    ex = net_ex_funding(close, mult)
    if ex is None: return dict(error='invalid_close')
    if not isinstance(open_at, int) or not isinstance(close.get('at'), int) or close['at'] < open_at:
        return dict(error='missing_fill_time')
    K = k_settlements(open_at, close['at'])
    cap, cap_basis = cap_for(close.get('symbol'), caps, open_at)
    mm = _num(max_mark)
    if mm is not None and mm > 0:
        mark, mark_basis = max(mm, float(close['entry']), float(close['exit'])), 'documented'
    else:
        mark, mark_basis = max(float(close['entry']), float(close['exit']))*(1+MARK_BUFFER), 'scenario'
    s = K*cap*mark*float(close['qty'])
    return dict(L=ex-s, U=ex+s, ex=ex, K=K, cap=cap, cap_basis=cap_basis, mark_basis=mark_basis, stress=s,
                bound=cap_basis == 'documented' and mark_basis == 'documented')


def classify(L, U):
    if L > 0: return 'POSITIVE_UNDER_STRESS'
    if U < 0: return 'NEGATIVE_EVEN_BEST_CASE'
    return 'AMBIGUOUS'


def _sid(e): return f"{e.get('symbol')}:{e.get('signal_close')}"


def coverage(events):
    """Coverage of closed PAPER positions WITHOUT P/L: total, verified funding, unknown funding by reason,
    missing fill (CLOSE without OPEN / OPEN fill time), overlaps (same symbol concurrent), duplicates."""
    opens, closes = defaultdict(list), defaultdict(list)
    for e in events:
        if not isinstance(e, dict): continue
        if e.get('kind') == 'OPEN': opens[_sid(e)].append(e)
        elif e.get('kind') == 'CLOSE': closes[_sid(e)].append(e)
    out = Counter(); reasons = Counter(); spans = defaultdict(list)
    for sid, cs in closes.items():
        out['closes'] += len(cs)
        if len(cs) > 1: out['duplicate_close'] += len(cs)-1
        c = cs[0]
        if c.get('cost_complete') is True: out['funding_verified'] += 1
        else:
            out['funding_unknown'] += 1; reasons[c.get('quarantine_reason') or 'unspecified'] += 1
        o = opens.get(sid)
        if not o or not isinstance(o[0].get('at'), int) or not isinstance(c.get('at'), int):
            out['missing_fill'] += 1; continue
        if len(o) > 1: out['duplicate_open'] += len(o)-1
        spans[c.get('symbol')].append((o[0]['at'], c['at']))
        if (c['at']-o[0]['at']+2*ASSESSMENT_MARGIN_MS)//HOUR_MS+1 >= 2: out['k_ge_2'] += 1
    for sym, sp in spans.items():
        sp.sort()
        for (a0, b0), (a1, b1) in zip(sp, sp[1:]):
            if a1 < b0: out['overlap'] += 1
    out['open_without_close'] = sum(1 for s in opens if s not in closes)
    return dict(counts=dict(out), unknown_reasons=dict(reasons))


def evaluate(events, caps=None, mults=(1., 2., 3.), only_unknown=False):
    """Aggregate interval per cost multiplier over closed positions. Sums of per-trade ends are valid
    ends of the sum (each trade bracketed independently). Returns label BOUND/STRESS_SCENARIO."""
    opens = {}
    for e in events:
        if isinstance(e, dict) and e.get('kind') == 'OPEN': opens.setdefault(_sid(e), e)
    seen, res = set(), {}
    for m in mults:
        L = U = ex = 0.; n = 0; errors = Counter(); bound = True; cls = Counter()
        for c in events:
            if not isinstance(c, dict) or c.get('kind') != 'CLOSE': continue
            sid = _sid(c)
            if (m, sid) in seen: continue
            seen.add((m, sid))
            if only_unknown and c.get('cost_complete') is True: continue
            o = opens.get(sid)
            if c.get('cost_complete') is True:
                v = net_ex_funding(c, m)
                if v is None: errors['invalid_close'] += 1; continue
                r = dict(L=v, U=v, bound=True)
            else:
                r = trade_interval(c, o.get('at') if o else None, caps, m)
                if 'error' in r: errors[r['error']] += 1; continue
            L += r['L']; U += r['U']; n += 1; bound &= r['bound']; cls[classify(r['L'], r['U'])] += 1
        res[f'x{m:g}'] = dict(n=n, L=L, U=U, verdict=classify(L, U) if n and not errors else 'INCOMPLETE',
                              per_trade=dict(cls), errors=dict(errors))
        res[f'x{m:g}']['label'] = 'BOUND' if bound and n else 'STRESS_SCENARIO'
    return dict(frozen=FROZEN, by_mult=res)


def paired(a, b):
    """Conservative paired difference A - B from evaluate() outputs: [L_A - U_B, U_A - L_B]."""
    out = {}
    for k in a['by_mult']:
        ra, rb = a['by_mult'][k], b['by_mult'][k]
        lo, hi = ra['L']-rb['U'], ra['U']-rb['L']
        out[k] = dict(L=lo, U=hi, verdict=classify(lo, hi))
    return out
