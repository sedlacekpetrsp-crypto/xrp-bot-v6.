"""Offline diagnostic: split the lumped `not_closed_or_late` capture outcome into causes.

PAPER only, NOT wired into any running bot (Dot DOT-20261228-1500-CAPTURE-DQ). Mirrors
`spot_led_forward.closed_pair` exactly; `reason(...) == 'ok'` iff closed_pair returns a value,
and 'bad_bars' iff closed_pair raises. Never infers missing bars, never treats vol=0 as a signal.
"""
from __future__ import annotations

from research.spot_led_forward import STEP, ENTRY_WINDOW, finite

REASONS = ('too_early', 'too_late', 'spot_missing_prev', 'spot_missing_last', 'perp_missing_prev',
           'perp_missing_last', 'spot_zero_volume', 'spot_bad_taker_share', 'bad_bars', 'ok')


def reason(spot, perp, now):
    """Return the first cause, in the same order closed_pair evaluates its checks."""
    close = now // STEP * STEP
    lag = now - close
    if lag < 2000: return 'too_early'
    if lag > ENTRY_WINDOW: return 'too_late'
    picked = []
    for name, raw in (('spot', spot), ('perp', perp)):
        rows = {}
        try:
            for r in raw:
                t = int(r[0]); end = int(r[6]); c = finite(r[4])
                if t % STEP or end != t+STEP-1 or c <= 0: return 'bad_bars'
                if t in rows: return 'bad_bars'
                if end < now: rows[t] = r
        except (ValueError, KeyError, TypeError, OverflowError, IndexError):
            return 'bad_bars'
        if close-2*STEP not in rows: return f'{name}_missing_prev'
        if close-STEP not in rows: return f'{name}_missing_last'
        picked.append(rows[close-STEP])
    try:
        vol, buy = finite(picked[0][5]), finite(picked[0][9])
    except (ValueError, KeyError, TypeError, OverflowError, IndexError):
        return 'bad_bars'
    if vol <= 0: return 'spot_zero_volume'
    if not 0 <= buy <= vol: return 'spot_bad_taker_share'
    return 'ok'


def okx_presence(data, timestamps):
    """Raw OKX response (before okx_rows drops confirm!=1) -> {ts: confirmed|unconfirmed|absent|malformed}.

    Dot DOT-20261228-1600-CAPTURE-REASON-R1 MINOR: okx_rows maps both a missing bar and a confirm=0 bar
    to 'absent'; this keeps them apart. Pure function over an already-fetched payload, no new GET.
    """
    out = {int(t): 'absent' for t in timestamps}
    for r in data if isinstance(data, list) else ():
        try:
            t = int(r[0]); conf = str(r[8])
        except (ValueError, KeyError, TypeError, OverflowError, IndexError):
            continue
        if t in out:
            out[t] = 'malformed' if out[t] != 'absent' else ('confirmed' if conf == '1' else 'unconfirmed')
    return out


def refine(cause, spot_presence=None, perp_presence=None, close=None):
    """Split '<leg>_missing_<prev|last>' by raw presence; anything else (or no raw evidence) unchanged."""
    if close is None or not cause.endswith(('_missing_prev', '_missing_last')): return cause
    leg, _, which = cause.split('_')
    pres = spot_presence if leg == 'spot' else perp_presence
    if pres is None: return cause
    t = close - (2 if which == 'prev' else 1)*STEP
    state = pres.get(t, 'absent')
    return cause if state == 'confirmed' else f'{cause}:{state}'
