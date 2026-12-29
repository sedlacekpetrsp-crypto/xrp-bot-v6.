"""#162 ex-funding opportunity telemetry for V4 — BOUNDED PROPOSAL (PAPER, NOT wired, diagnostics only, never net).

Shadow fields updated on EVERY exit tick of an open position, independent of funding_ok, so the censoring of
frozen mfe_bps/mae_bps by a sticky funding gap (e385ad82 spot_led_forward_v4.py:51-52) can be quantified.
Hard rules (Dot PR196-R1/R2):
  * frozen mfe_bps / mae_bps / exit_policy are NEVER read-modified here; xf_* never trigger an exit;
  * xf_net_x1_bps uses exactly the existing cost model (spot_led_forward.py:306-315 @ e385ad82):
      exit_fill = bid*(1-ADVERSE) long / ask*(1+ADVERSE) short;  pnl = side*(px-entry)*qty - FEE*qty*(entry+px);
      net_bps = 10000*pnl/(entry*qty).  gross_move_bps uses the same exit_fill without fees (no mid, no double spread);
  * a quote counts only if q_at > filled_at, depth >= qty on the exit side, age <= MAX_QUOTE_AGE and its identity
    (source ts) differs from the previous counted quote;
  * ticks_total / missing_time_ms are counted BEFORE that gate, so a position without a valid price never leaves
    the denominator;  sticky funding state is kept separate from the current observation;
  * xf_r2_would_arm_ms is NOT a counterfactual exit and is never reported as a result.
"""
from __future__ import annotations

FEE, ADVERSE, MAX_QUOTE_AGE = .00095, .0002, 25_000     # spot_led_forward.py:24-25 @ e385ad82
R2_ACTIVATE_BPS = 30.                                    # spot_led_forward_v4.py:30 @ e385ad82
TICK_MS = 5_000                                          # nominal exit cadence assumed for missing time


def exit_fill(q, side): return q['bid'] * (1 - ADVERSE) if side == 1 else q['ask'] * (1 + ADVERSE)


def pnl(p, px): return p['side'] * (px - p['entry']) * p['qty'] - FEE * p['qty'] * (p['entry'] + px)


def new_shadow(filled_at: int) -> dict:
    return dict(start_ms=filled_at, last_tick_ms=filled_at, ticks_total=0, xf_ticks_valid=0, ticks_funding_ok_now=0,
                funding_sticky_bad=False, first_gap_ms=None, missing_time_ms=0, last_quote_id=None,
                xf_mfe_bps=None, xf_mae_bps=None, gross_mfe_bps=None, xf_r2_would_arm_ms=None, reject={})


def _rej(s, why): s['reject'][why] = s['reject'].get(why, 0) + 1


def observe(s: dict, p: dict, now_ms: int, q: dict | None, funding_ok_now: bool) -> dict:
    """Update shadow state `s` for position `p` (entry, qty, side, filled_at) at tick time now_ms. Returns s."""
    s['ticks_total'] += 1                                  # denominator BEFORE any gate
    gap = now_ms - s['last_tick_ms']
    if gap > 2 * TICK_MS: s['missing_time_ms'] += gap - TICK_MS
    s['last_tick_ms'] = now_ms
    if funding_ok_now: s['ticks_funding_ok_now'] += 1
    elif not s['funding_sticky_bad']:
        s['funding_sticky_bad'] = True; s['first_gap_ms'] = now_ms
    if q is None: _rej(s, 'no_quote'); return s
    try:
        if q['at'] <= p['filled_at']: _rej(s, 'not_after_fill'); return s
        if now_ms - q['at'] > MAX_QUOTE_AGE: _rej(s, 'stale'); return s
        if q.get('id') is not None and q['id'] == s['last_quote_id']: _rej(s, 'same_quote'); return s
        depth = q['bidqty'] if p['side'] == 1 else q['askqty']
        if p['qty'] > depth: _rej(s, 'depth'); return s
        px = exit_fill(q, p['side'])
    except (KeyError, TypeError):
        _rej(s, 'malformed'); return s
    s['last_quote_id'] = q.get('id')
    s['xf_ticks_valid'] += 1
    notional = p['entry'] * p['qty']
    net = 10000 * pnl(p, px) / notional
    gross = 10000 * p['side'] * (px - p['entry']) / p['entry']
    s['xf_mfe_bps'] = net if s['xf_mfe_bps'] is None else max(s['xf_mfe_bps'], net)
    s['xf_mae_bps'] = net if s['xf_mae_bps'] is None else min(s['xf_mae_bps'], net)
    s['gross_mfe_bps'] = gross if s['gross_mfe_bps'] is None else max(s['gross_mfe_bps'], gross)
    if s['xf_r2_would_arm_ms'] is None and s['xf_mfe_bps'] >= R2_ACTIVATE_BPS: s['xf_r2_would_arm_ms'] = now_ms
    return s


def close_diag(s: dict) -> dict:
    """Fields to append to a CLOSE event under diag.* only (never into net / pnl fields)."""
    keys = ('ticks_total', 'xf_ticks_valid', 'ticks_funding_ok_now', 'first_gap_ms', 'missing_time_ms',
            'xf_mfe_bps', 'xf_mae_bps', 'gross_mfe_bps', 'xf_r2_would_arm_ms', 'reject')
    d = {f'diag.{k}': s[k] for k in keys}
    d['diag.coverage'] = round(s['xf_ticks_valid'] / s['ticks_total'], 4) if s['ticks_total'] else None
    return d
