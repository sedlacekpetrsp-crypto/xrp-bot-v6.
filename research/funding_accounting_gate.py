"""Offline funding accounting gate — NÁVRH r2 (Dot DOT-20261227-2300-FUNDING-CONTINUITY-R2).

PAPER only. NOT imported by the running bot (spot_led_forward*.py); it never influences
entries, exits, quote freshness (MAX_QUOTE_AGE), risk/boundary guards, R2/R3/P/F, and it never
rewrites the trading ledger or clears a live funding_gap. Its result is meant for a separate,
prospective diagnostic event only.

Decides ex post, for ONE closed position, whether its FUNDING cost (only funding — not fees,
slippage or fills) is proven:
  COMPLETE   — explicit completeness evidence proves NO settlement in [filled_at, closed_at].
  QUARANTINE — a validated history row places a settlement inside the window.
  UNKNOWN    — everything else. A bare list of rows is never evidence of completeness
               (bracketing rows do not prove that no row is missing between them).

Evidence (dict), all keys required:
  source      : str label of the data source (e.g. 'okx_rest_funding_rate_history')
  pages       : [page] in request order; page = {http_status, raw (response body text, rows kept in
                ORIGINAL order), sha256 (of raw), request {instId, instType, limit, after|None},
                server_ts, recv_ts}. Chain: page 0 has after=None, page i+1 after = oldest of page i.
  known_gaps  : [] and conflicts : [] (explicit, must be empty)
  recheck     : an independent evidence dict (different source, fetched >= STABILITY_MS later)
                whose rows inside [s_a, s_b] equal the primary ones. Missing -> UNKNOWN.
PUBLISH_LAG_MS is only the frozen EARLIEST attempt time after s_b, not a proof of finality.
"""
import hashlib
import json
import math

COMPLETE, QUARANTINE, UNKNOWN = 'COMPLETE', 'QUARANTINE', 'UNKNOWN'
PUBLISH_LAG_MS = 5*60_000      # earliest attempt after s_b (frozen), NOT finality
STABILITY_MS = 5*60_000        # recheck must be fetched at least this long after the primary fetch
MAX_SKEW_MS = 5_000            # server_ts may lead recv_ts by at most this (clock skew)


def pos_int(v):
    """Strict positive integer ms: int (not bool) or a plain decimal string. Never truncates."""
    if isinstance(v, bool): return None
    if isinstance(v, int): return v if v > 0 else None
    if isinstance(v, str) and v.isascii() and v.isdigit():
        x = int(v); return x if x > 0 else None
    return None


def finite_rate(v):
    if isinstance(v, bool) or not isinstance(v, (str, int, float)) or v == '': return None
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def diag_conflict(inst_id, observations):
    """Layer-1 diagnostic rows (dict): instId, src, recv, fundingTime, nextFundingTime, obs_id
    (monotonic), position_id. Returns reason or None. Same src with any differing boundary
    or identity is a conflict; src or obs_id regression and recv < src are invalid."""
    seen, last_src, last_id = {}, None, None
    for o in observations:
        if not isinstance(o, dict) or o.get('instId') != inst_id: return 'diag_identity'
        src, recv, ft, oid = (pos_int(o.get(k)) for k in ('src', 'recv', 'fundingTime', 'obs_id'))
        raw_nxt = o.get('nextFundingTime')
        nxt = None if raw_nxt in (None, '') else pos_int(raw_nxt)
        if None in (src, recv, ft, oid) or (raw_nxt not in (None, '') and nxt is None):
            return 'diag_unparseable'
        if recv < src: return 'diag_recv_before_src'
        if last_id is not None and oid <= last_id: return 'diag_obs_id_regress'
        if last_src is not None and src < last_src: return 'diag_src_regress'
        key = (ft, nxt, o.get('position_id'))
        if src in seen and seen[src] != key: return 'diag_same_src_conflict'
        seen[src] = key; last_src, last_id = src, oid
    return None


def _rows(inst_id, ev, not_before):
    """Validate one evidence set. Returns (rows {ft: rate}, oldest, first_recv, history_ended) or reason."""
    if not isinstance(ev, dict) or not isinstance(ev.get('source'), str) or not ev['source']: return 'no_source'
    if ev.get('known_gaps') != [] or ev.get('conflicts') != []: return 'gaps_or_conflicts_not_explicitly_empty'
    pages = ev.get('pages')
    if not isinstance(pages, list) or not pages: return 'no_pages'
    inst_type = 'SWAP' if inst_id.endswith('-SWAP') else None
    rows, prev_oldest, first_recv, ended = {}, None, None, False
    for i, p in enumerate(pages):
        if not isinstance(p, dict) or p.get('http_status') != 200: return 'http_status'
        raw = p.get('raw')
        if not isinstance(raw, str) or hashlib.sha256(raw.encode()).hexdigest() != p.get('sha256'): return 'hash_mismatch'
        req = p.get('request')
        if not isinstance(req, dict) or req.get('instId') != inst_id or req.get('instType') != inst_type:
            return 'request_identity'
        limit = pos_int(req.get('limit'))
        if limit is None: return 'bad_limit'
        after = req.get('after')
        if (i == 0 and after is not None) or (i > 0 and pos_int(after) != prev_oldest): return 'broken_cursor_chain'
        srv, recv = pos_int(p.get('server_ts')), pos_int(p.get('recv_ts'))
        if srv is None or recv is None or srv > recv+MAX_SKEW_MS: return 'bad_page_time'
        if recv < not_before: return 'fetched_before_close'
        if first_recv is None: first_recv = recv
        try:
            body = json.loads(raw)
        except ValueError:
            return 'unparseable_body'
        if not isinstance(body, dict) or body.get('code') != '0' or not isinstance(body.get('data'), list): return 'api_code'
        data = body['data']
        if not data: return 'empty_page'
        if len(data) > limit: return 'page_over_limit'
        last = None
        for r in data:
            if not isinstance(r, dict) or r.get('instId') != inst_id or (inst_type and r.get('instType') != inst_type):
                return 'identity_mismatch'
            ft, rate = pos_int(r.get('fundingTime')), finite_rate(r.get('realizedRate'))
            if ft is None: return 'unparseable_row'
            if rate is None: return 'bad_realized_rate'
            if ft > srv+MAX_SKEW_MS: return 'future_row'
            if last is not None and ft >= last: return 'order_violation'   # OKX: strictly newest first
            if ft in rows and rows[ft] != rate: return 'conflicting_duplicate'
            rows[ft] = rate; last = ft
        prev_oldest = last
        ended = len(data) < limit
        if ended and i != len(pages)-1: return 'short_page_not_last'
    return rows, prev_oldest, first_recv, ended


def gate(inst_id, filled_at, closed_at, evidence, observations=(), publish_lag=PUBLISH_LAG_MS):
    """Returns (status, reason). FUNDING only."""
    filled_at, closed_at = pos_int(filled_at), pos_int(closed_at)
    if not isinstance(inst_id, str) or filled_at is None or closed_at is None or closed_at < filled_at:
        return UNKNOWN, 'bad_window'
    if pos_int(publish_lag) is None: return UNKNOWN, 'bad_publish_lag'
    c = diag_conflict(inst_id, observations)
    if c: return UNKNOWN, c
    v = _rows(inst_id, evidence, closed_at)
    if isinstance(v, str): return UNKNOWN, v
    rows, oldest, recv, history_ended = v
    times = sorted(rows)
    # Boundary == filled_at or == closed_at counts as inside (conservative).
    if any(filled_at <= t <= closed_at for t in times): return QUARANTINE, 'settlement_in_window'
    if oldest >= filled_at:
        return UNKNOWN, ('no_anchor_before_entry' if history_ended else 'truncated')
    after = [t for t in times if t > closed_at]
    if not after: return UNKNOWN, 'no_settlement_after_exit_yet'
    s_a, s_b = max(t for t in times if t < filled_at), after[0]
    if recv < s_b+publish_lag: return UNKNOWN, 'too_early_publication'
    rc = evidence.get('recheck')
    if rc is None: return UNKNOWN, 'no_independent_check'
    if not isinstance(rc, dict) or rc.get('source') == evidence['source']: return UNKNOWN, 'recheck_not_independent'
    w = _rows(inst_id, rc, recv+STABILITY_MS)
    if isinstance(w, str): return UNKNOWN, 'recheck_'+w
    rrows, roldest = w[0], w[1]
    if roldest > s_a: return UNKNOWN, 'recheck_coverage'
    span = lambda d: {t: r for t, r in d.items() if s_a <= t <= s_b}
    if span(rrows) != span(rows): return UNKNOWN, 'recheck_mismatch'
    return COMPLETE, 'no_settlement_proven'


def funding_cost_complete(*a, **k):
    """FUNDING proof only. Must be AND-ed with the other accounting gates (fees, slippage,
    fill) before any aggregate; never clears a recorded funding_gap in the trading ledger."""
    return gate(*a, **k)[0] == COMPLETE
