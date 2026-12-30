"""EXIT-WAIT decomposition for SPOT-LED exits — BOUNDED PROPOSAL (PAPER, NOT wired, diagnostics only, never net).

Dot DOT-20261230-0800-EXIT-QUOTE (#162 8213050224): ATUSDT V3 TIME_EXIT 8m33s after exit_due, V4 stale_gap 16m59s; the
exit gate in e385ad82 `research/spot_led_forward.py:advance` only `continue`s on
  (a) `q is None` (quote missing OR rejected by valid_quote), (b) `not sufficient_exit_depth(p,q)`, (c) `q['at']<=filled_at`,
without counting WHY, so the gap cannot be decomposed.  This module mirrors that gate per position and attributes every
millisecond between exit_due and the close (or the cut) to exactly one bucket:

  transport      fetch for this attempt failed (timeout/HTTP/transport), no payload at all
  no_quote       fetch ok but the symbol is absent from the bulk ticker
  malformed      payload present, unparsable / non-finite / non-positive / bid > ask / bad lot fields
  future         source ts > receipt time (never usable, Dot: future quotes must not pass)
  stale          receipt - source ts > MAX_QUOTE_AGE
  depth          valid quote, exit-side top-of-book qty < position qty
  pre_fill       valid quote observed at/before filled_at
  eligible       quote passes the gate (the frozen exit rule may close now)
  loop_delay     exit_due -> first receipt, and the part of an inter-receipt interval longer than the nominal exit
                 cadence + slack (poll/loop delay)
  missing        unobserved tail after the last receipt beyond the cadence (kept in the denominator)
Each interval (previous receipt, receipt] is attributed to the state KNOWN at its start (the previous receipt).

Invariants (tested): sum(buckets) == cut - exit_due; classification uses the RECEIPT time, never the source ts, so a
delayed valid quote counts as eligible only from its receipt; an invalid quote is never eligible however long it waits;
receipt times must be monotonic per position (a regression is counted and ignored, never re-ordered).
Bounded: at most MAX_POSITIONS tracked (overflow counted in lost_positions), O(1) state per position, no I/O, no new
requests, no DB writes.  Not a cause verdict, not performance, no tuning, no retroactive P/L.
"""
from __future__ import annotations

import math

MAX_QUOTE_AGE = 25_000      # spot_led_forward.py:23 @ e385ad82
NOMINAL_MS = 5_000          # EXIT_PERIOD (spot_led_forward.py:902 @ e385ad82)
LOOP_SLACK_MS = 2_500       # tolerated jitter above the nominal cadence before it counts as loop_delay
MAX_POSITIONS = 256
BUCKETS = ('transport', 'no_quote', 'malformed', 'future', 'stale', 'depth', 'pre_fill', 'eligible',
           'loop_delay', 'missing')


def _finite(x):
    v = float(x)
    if not math.isfinite(v): raise ValueError('non-finite')
    return v


def classify(p: dict, raw, recv_ms: int, fetch_ok: bool = True) -> str:
    """Mirror of the exit gate at e385ad82 (valid_quote + depth + pre-fill), evaluated at the receipt time."""
    if not fetch_ok: return 'transport'
    if not raw: return 'no_quote'
    try:
        t = int(raw['time']); bid = _finite(raw['bidPrice']); ask = _finite(raw['askPrice'])
        bidqty = _finite(raw['bidQty']); askqty = _finite(raw['askQty'])
        if not (0 < bid <= ask and bidqty > 0 and askqty > 0): return 'malformed'
        if 'ct' in raw and not (_finite(raw['ct']) > 0 and _finite(raw['lot']) > 0 and _finite(raw['min']) > 0):
            return 'malformed'
    except (KeyError, TypeError, ValueError, OverflowError):
        return 'malformed'
    age = recv_ms - t
    if age < 0: return 'future'
    if age > MAX_QUOTE_AGE: return 'stale'
    if p['qty'] > (bidqty if p['side'] == 1 else askqty): return 'depth'
    if t <= p.get('filled_at', p['entry_at']): return 'pre_fill'
    return 'eligible'


class ExitWaitTracker:
    """Per-position attribution of time after exit_due. Caller feeds one observe() per exit attempt."""

    def __init__(self, max_positions: int = MAX_POSITIONS):
        self.max_positions = max_positions
        self.pos: dict[str, dict] = {}
        self.lost_positions = 0

    def _get(self, key, p):
        rec = self.pos.get(key)
        if rec is None:
            if len(self.pos) >= self.max_positions:
                self.lost_positions += 1
                return None
            due = int(p['exit_due'])
            rec = self.pos[key] = dict(exit_due=due, last_ms=due, first_receive_ms=None, first_eligible_ms=None,
                                       state=None, attempts=0, clock_regressions=0, max_gap_ms=0, **{b: 0 for b in BUCKETS})
        return rec

    def observe(self, key: str, p: dict, raw, recv_ms: int, fetch_ok: bool = True):
        """One exit attempt received at recv_ms. The interval (last_receipt, recv_ms] is attributed to the state KNOWN
        at its start (previous receipt's bucket; before the first receipt nothing was known -> loop_delay), capped at the
        nominal cadence + slack, the excess -> loop_delay. So a delayed valid quote is eligible only from its receipt.
        Returns this receipt's bucket or None (ignored)."""
        if recv_ms < int(p['exit_due']): return None          # before exit_due nothing is owed yet
        rec = self._get(key, p)
        if rec is None: return None
        if recv_ms < rec['last_ms'] or (rec['attempts'] and recv_ms == rec['last_ms']):
            rec['clock_regressions'] += 1
            return None
        reason = classify(p, raw, recv_ms, fetch_ok)
        self._attribute(rec, recv_ms - rec['last_ms'])
        rec['attempts'] += 1
        rec['last_ms'] = recv_ms; rec['state'] = reason
        if rec['first_receive_ms'] is None: rec['first_receive_ms'] = recv_ms
        if reason == 'eligible' and rec['first_eligible_ms'] is None: rec['first_eligible_ms'] = recv_ms
        return reason

    @staticmethod
    def _attribute(rec, gap, tail=False):
        rec['max_gap_ms'] = max(rec['max_gap_ms'], gap)
        state = rec.get('state')
        if state is None:                                    # due -> first receipt: no attempt observed yet
            rec['missing' if tail else 'loop_delay'] += gap; return
        held = min(gap, NOMINAL_MS + LOOP_SLACK_MS)
        rec[state] += held
        rec['missing' if tail else 'loop_delay'] += gap - held

    def finalize(self, key: str, cut_ms: int):
        """Close the record at cut_ms (close receipt or audit cut). The tail after the last receipt keeps its state up to
        the cadence, the rest is missing (stays in the denominator). Removes the position."""
        rec = self.pos.pop(key, None)
        if rec is None: return None
        self._attribute(rec, max(0, cut_ms - rec['last_ms']), tail=True)
        rec.pop('state', None)
        rec['total_ms'] = max(cut_ms, rec['last_ms']) - rec['exit_due']
        rec['wait_to_first_eligible_ms'] = (None if rec['first_eligible_ms'] is None
                                            else rec['first_eligible_ms'] - rec['exit_due'])
        return rec

    def aggregate(self, records) -> dict:
        """Bounded summary over finalized records; missing time stays in the denominator."""
        out = {b: 0 for b in BUCKETS}; total = 0; n = 0; never = 0
        for r in records:
            n += 1; total += r['total_ms']
            for b in BUCKETS: out[b] += r[b]
            never += r['first_eligible_ms'] is None
        share = {b: (out[b] / total if total else None) for b in BUCKETS}
        return dict(positions=n, total_ms=total, ms=out, share=share, never_eligible=never,
                    lost_positions=self.lost_positions)
