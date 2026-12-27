"""Offline funding accounting gate — NÁVRH (Dot DOT-20261227-2200-FUNDING-CONTINUITY-R1, vrstva 2).

PAPER only. NOT imported by the running bot (spot_led_forward*.py); it never influences
entries, exits, quote freshness (MAX_QUOTE_AGE) or risk/boundary guards.

Decides ex post, for ONE closed position, whether its funding cost is proven:
  COMPLETE   — independent settlement history (OKX /public/funding-rate-history shape:
               rows {instId, fundingTime, realizedRate}) proves NO settlement in the holding
               window [filled_at, closed_at]; funding cost = 0 exactly.
  QUARANTINE — a confirmed settlement falls inside the holding window (price/nominal of the
               settlement are not reconstructed here -> keep out of net P/L).
  UNKNOWN    — anything not proven: empty/truncated/too-early/future/conflicting history,
               identity mismatch, diagnostic src regression or same-src boundary conflict.
Only COMPLETE may ever set cost_complete=True. Empty history is never "zero funding".

Coverage proof: consecutive history settlements s_a < filled_at and s_b > closed_at with no
row between them except those listed; the response must be fetched at least PUBLISH_LAG_MS after
s_b and must not be truncated before s_a. A change of funding period is therefore irrelevant:
only observed settlements count, never an assumed cadence.
"""
COMPLETE, QUARANTINE, UNKNOWN = 'COMPLETE', 'QUARANTINE', 'UNKNOWN'
PUBLISH_LAG_MS = 5*60_000      # history row considered final only this long after fundingTime (diagnostic, to freeze)


def _int(v):
    try:
        x = int(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return x


def diag_conflict(observations):
    """observations: [(src_ts, fundingTime)] in receive order (ok + ts_stale rows, diagnostic layer 1).
    Returns reason or None: src regression, or the same src announcing a different boundary."""
    seen, last = {}, None
    for src, ft in observations:
        src, ft = _int(src), _int(ft)
        if src is None or ft is None: return 'diag_unparseable'
        if last is not None and src < last: return 'diag_src_regress'
        if src in seen and seen[src] != ft: return 'diag_same_src_boundary_conflict'
        seen[src] = ft; last = src
    return None


def gate(inst_id, filled_at, closed_at, history, fetched_at, limit=None, observations=(), publish_lag=PUBLISH_LAG_MS):
    """history: list of dict rows as returned by funding-rate-history (any order).
    limit: page size used for the request (len==limit => possibly truncated unless anchored).
    Returns (status, reason)."""
    if not (isinstance(filled_at, int) and isinstance(closed_at, int)) or closed_at < filled_at:
        return UNKNOWN, 'bad_window'
    c = diag_conflict(observations)
    if c: return UNKNOWN, c
    if not history: return UNKNOWN, 'empty_history'
    rows = {}
    for r in history:
        if not isinstance(r, dict) or r.get('instId') != inst_id: return UNKNOWN, 'identity_mismatch'
        ft, rate = _int(r.get('fundingTime')), r.get('realizedRate')
        if ft is None: return UNKNOWN, 'unparseable_row'
        try:
            rate = float(rate)
        except (TypeError, ValueError):
            return UNKNOWN, 'missing_realized_rate'
        if ft > fetched_at: return UNKNOWN, 'future_row'
        if ft in rows and rows[ft] != rate: return UNKNOWN, 'conflicting_duplicate'
        rows[ft] = rate
    times = sorted(rows)
    if limit is not None and len(history) >= limit and times[0] > filled_at: return UNKNOWN, 'truncated'
    # Boundaries touching the window (== filled_at or == closed_at) count as inside (conservative).
    if any(filled_at <= t <= closed_at for t in times): return QUARANTINE, 'settlement_in_window'
    if not any(t < filled_at for t in times): return UNKNOWN, 'no_anchor_before_entry'
    after = [t for t in times if t > closed_at]
    if not after: return UNKNOWN, 'no_settlement_after_exit_yet'
    s_b = after[0]
    if fetched_at < s_b+publish_lag: return UNKNOWN, 'too_early_publication'
    return COMPLETE, 'no_settlement_proven'


def cost_complete(*a, **k):
    """The only allowed bridge to cost_complete=True."""
    return gate(*a, **k)[0] == COMPLETE
