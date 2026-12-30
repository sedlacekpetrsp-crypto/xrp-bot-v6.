"""EXIT-WAIT decomposition for SPOT-LED exits — BOUNDED PROPOSAL r2 (PAPER, NOT wired, diagnostics only, never net).

History: r1 `901ce19d` (Dot DOT-20261230-0800-EXIT-QUOTE, #162 8213050224).  r2 = Dot DOT-20261230-1230-EXIT-WAIT-R1
(PR #196 8219448622) MAJOR 1-3:

MAJOR 1  Measurement starts at the FILL (first expected exit tick), for both legs, not at exit_due.  V4 has no artificial
         target time (its 4 h fuse is not a due); the real AT V4 case (fill 06:00:15.533Z, R3 06:45:17.310Z, 16m59s gap)
         is the first regression.  V3 time is split exactly at exit_due into phase `pre_due` and `post_due` (the TIME_EXIT
         wait); V4 has one phase `post_fill`.
MAJOR 2  A position is REGISTERED independently of any receipt (identity bot+symbol+fill_id+filled_at); zero attempts
         stay in the denominator (`awaiting_first_tick` + `unobserved`, record `incomplete`).  `finalize_all(cut)` closes
         the whole cut cohort (open positions -> `open_at_cut`).  Capacity overflow is counted in DISTINCT positions and an
         upper bound of lost time.  Restart/carry-in: time between fill and the tracker start is `carry_in_unknown`.
         A cut before the last receipt is REJECTED (ValueError, position kept), never max(cut, last).
MAJOR 3  `quote_ok` (valid_quote + depth + post-fill at receipt) is NOT an accepted exit.  Acceptance mirrors e385ad82:
           - commit revalidation `inputs_at_commit(exits_only=True)` (spot_led_forward.py:873-886): commit_wall - receipt
             <= STALE_EXIT_MS and 0 <= commit_wall - source_ts <= MAX_QUOTE_AGE;
           - V3 TIME_EXIT gate (spot_led_forward.py:379-381): source_ts >= exit_due (stop/funding exits not modelled).
         Without a commit time the state is `quote_ok_commit_unknown`.  The excess of an inter-receipt interval above the
         cadence is `gap_unknown` (a 60 s gap may be an HTTP timeout, not a loop stall) unless the caller supplies the
         monotonic dispatch time of the attempt; then it splits into `loop_delay` (prev receipt -> dispatch) and
         `request_wait` (dispatch -> receipt).  Intervals are a MODEL of the last known state, not measured availability.

Each interval (previous receipt, receipt] is attributed to the state known at its start, capped at cadence + slack.
Invariant (tested): per record sum over phases and buckets == cut - filled_at.  Bounded: at most MAX_POSITIONS records,
O(1) state per record, no I/O, no requests, no DB writes.  Not a cause verdict, not performance, no tuning, no P/L.
"""
from __future__ import annotations

import math

MAX_QUOTE_AGE = 25_000      # spot_led_forward.py:23 @ e385ad82
STALE_EXIT_MS = 5_000       # spot_led_forward.py:873 @ e385ad82 (exits-only observation age at commit)
NOMINAL_MS = 5_000          # EXIT_PERIOD (spot_led_forward.py:902 @ e385ad82)
LOOP_SLACK_MS = 2_500       # tolerated jitter above the cadence before the excess counts as a gap
CAP_MS = NOMINAL_MS + LOOP_SLACK_MS
MAX_POSITIONS = 256
LEGS = ('V3', 'V4')
OBS = ('transport', 'no_quote', 'malformed', 'future', 'stale', 'depth', 'pre_fill')
ACCEPT = ('quote_ok_commit_unknown', 'commit_rejected', 'accepted_src_before_due', 'accepted')
GAPS = ('awaiting_first_tick', 'unobserved', 'gap_unknown', 'loop_delay', 'request_wait', 'carry_in_unknown')
BUCKETS = OBS + ACCEPT + GAPS


def _finite(x):
    v = float(x)
    if not math.isfinite(v): raise ValueError('non-finite')
    return v


def classify(p: dict, raw, recv_ms: int, fetch_ok: bool = True, commit_ms=None, leg: str = 'V3') -> str:
    """Mirror of the e385ad82 exit gate, evaluated at the RECEIPT time, then commit revalidation and the V3 due gate."""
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
    if t <= p['filled_at']: return 'pre_fill'
    if commit_ms is None: return 'quote_ok_commit_unknown'
    commit_ms = int(commit_ms)
    if commit_ms - recv_ms > STALE_EXIT_MS or not (0 <= commit_ms - t <= MAX_QUOTE_AGE): return 'commit_rejected'
    if leg == 'V3' and t < p['exit_due']: return 'accepted_src_before_due'
    return 'accepted'


def _ident(bot, symbol, fill_id, filled_at):
    return (str(bot), str(symbol), str(fill_id), int(filled_at))


class ExitWaitTracker:
    """Register each position at fill (or at tracker start for carry-in), then one observe() per exit attempt."""

    def __init__(self, max_positions: int = MAX_POSITIONS):
        self.max_positions = max_positions
        self.pos: dict[str, dict] = {}
        self.lost_positions = 0; self._lost_start_sum = 0      # capacity loss: distinct positions + their fill times
        self.identity_mismatch = 0; self.cut_rejected = 0; self.duplicate_register = 0

    # ---- registration (independent of receipts) ----
    def register(self, key, *, bot, symbol, fill_id, filled_at, qty, side, leg, exit_due=None, start_ms=None):
        if leg not in LEGS: raise ValueError('leg')
        ident = _ident(bot, symbol, fill_id, filled_at)
        rec = self.pos.get(key)
        if rec is not None:
            if rec['ident'] != ident: self.identity_mismatch += 1
            else: self.duplicate_register += 1
            return False
        filled_at = int(filled_at); start = filled_at if start_ms is None else int(start_ms)
        if start < filled_at: raise ValueError('start before fill')
        if leg == 'V3' and exit_due is None: raise ValueError('V3 needs exit_due')
        if len(self.pos) >= self.max_positions:
            self.lost_positions += 1; self._lost_start_sum += filled_at
            return False
        phases = ('pre_due', 'post_due') if leg == 'V3' else ('post_fill',)
        rec = self.pos[key] = dict(
            ident=ident, leg=leg, filled_at=filled_at, start_ms=start, carry_in=start > filled_at,
            exit_due=None if exit_due is None else int(exit_due), qty=float(qty), side=int(side),
            last_ms=start, state=None, attempts=0, clock_regressions=0, max_gap_ms=0,
            first_receive_ms=None, first_quote_ok_ms=None, first_accepted_ms=None,
            ms={ph: {b: 0 for b in BUCKETS} for ph in phases})
        if start > filled_at: self._add(rec, filled_at, start, 'carry_in_unknown')
        return True

    # ---- attribution helpers ----
    def _phase(self, rec, t):
        if rec['leg'] == 'V4': return 'post_fill'
        return 'pre_due' if t < rec['exit_due'] else 'post_due'

    def _add(self, rec, a, b, bucket):
        """Attribute [a, b) to bucket, split exactly at exit_due for V3."""
        if b <= a: return
        if rec['leg'] == 'V3' and a < rec['exit_due'] < b:
            rec['ms']['pre_due'][bucket] += rec['exit_due'] - a; rec['ms']['post_due'][bucket] += b - rec['exit_due']
        else:
            rec['ms'][self._phase(rec, a)][bucket] += b - a

    def _interval(self, rec, end, tail=False, dispatch_ms=None):
        a = rec['last_ms']; gap = end - a
        rec['max_gap_ms'] = max(rec['max_gap_ms'], gap)
        held = min(gap, CAP_MS)
        self._add(rec, a, a + held, rec['state'] or 'awaiting_first_tick')
        if gap <= held: return
        x0 = a + held
        if tail or dispatch_ms is None:
            # no attempt ever received -> unobserved; tail after last receipt -> unobserved; else unknown gap
            self._add(rec, x0, end, 'unobserved' if tail or rec['attempts'] == 0 else 'gap_unknown'); return
        d = min(max(int(dispatch_ms), x0), end)               # dispatch known: loop part, then request part
        self._add(rec, x0, d, 'loop_delay'); self._add(rec, d, end, 'request_wait')

    # ---- receipts ----
    def observe(self, key, ident, raw, recv_ms, fetch_ok=True, commit_ms=None, dispatch_ms=None):
        """One exit attempt received at recv_ms (ident = (bot, symbol, fill_id, filled_at)). Returns bucket or None."""
        rec = self.pos.get(key)
        if rec is None: return None
        if _ident(*ident) != rec['ident']:
            self.identity_mismatch += 1; return None
        recv_ms = int(recv_ms)
        if recv_ms < rec['last_ms'] or (rec['attempts'] and recv_ms == rec['last_ms']):
            rec['clock_regressions'] += 1; return None
        if dispatch_ms is not None and not (rec['last_ms'] <= int(dispatch_ms) <= recv_ms): dispatch_ms = None
        p = dict(qty=rec['qty'], side=rec['side'], filled_at=rec['filled_at'], exit_due=rec['exit_due'])
        reason = classify(p, raw, recv_ms, fetch_ok, commit_ms, rec['leg'])
        self._interval(rec, recv_ms, dispatch_ms=dispatch_ms)
        rec['attempts'] += 1; rec['last_ms'] = recv_ms; rec['state'] = reason
        if rec['first_receive_ms'] is None: rec['first_receive_ms'] = recv_ms
        if reason in ACCEPT and rec['first_quote_ok_ms'] is None: rec['first_quote_ok_ms'] = recv_ms
        if reason == 'accepted' and rec['first_accepted_ms'] is None: rec['first_accepted_ms'] = recv_ms
        return reason

    # ---- closing ----
    def finalize(self, key, cut_ms, status='closed'):
        """Close at cut_ms (close receipt or audit cut). A cut before the last receipt is rejected (ValueError)."""
        rec = self.pos.get(key)
        if rec is None: return None
        cut_ms = int(cut_ms)
        if cut_ms < rec['last_ms']:
            self.cut_rejected += 1; raise ValueError('cut before last receipt')
        del self.pos[key]
        self._interval(rec, cut_ms, tail=True)
        rec.pop('state', None)
        rec['status'] = status; rec['cut_ms'] = cut_ms
        rec['total_ms'] = cut_ms - rec['filled_at']
        rec['incomplete'] = bool(rec['attempts'] == 0 or rec['carry_in'] or status != 'closed'
                                 or any(b['unobserved'] or b['gap_unknown'] for b in rec['ms'].values()))
        rec['wait_after_due_to_accepted_ms'] = (None if rec['leg'] != 'V3' or rec['first_accepted_ms'] is None
                                                else rec['first_accepted_ms'] - rec['exit_due'])
        return rec

    def finalize_all(self, cut_ms):
        """Whole cut cohort: every still-registered position is closed as open_at_cut (incomplete)."""
        cut_ms = int(cut_ms)
        if any(cut_ms < r['last_ms'] for r in self.pos.values()):
            self.cut_rejected += 1; raise ValueError('cut before last receipt')
        return [self.finalize(k, cut_ms, status='open_at_cut') for k in list(self.pos)]

    def aggregate(self, records, cut_ms) -> dict:
        """Bounded summary per leg and phase; unknown time stays in the denominator; capacity loss as positions + upper
        bound of time (lost positions assumed open until the cut)."""
        out = {}
        for r in records:
            L = out.setdefault(r['leg'], dict(positions=0, incomplete=0, never_accepted=0, total_ms=0, phases={}))
            L['positions'] += 1; L['incomplete'] += r['incomplete']; L['total_ms'] += r['total_ms']
            L['never_accepted'] += r['first_accepted_ms'] is None
            for ph, b in r['ms'].items():
                acc = L['phases'].setdefault(ph, {k: 0 for k in BUCKETS})
                for k in BUCKETS: acc[k] += b[k]
        for L in out.values():
            for ph, acc in L['phases'].items():
                tot = sum(acc.values())
                L['phases'][ph] = dict(ms=acc, total_ms=tot, share={k: (acc[k] / tot if tot else None) for k in BUCKETS})
        return dict(legs=out, lost_positions=self.lost_positions,
                    lost_ms_upper_bound=max(0, self.lost_positions * int(cut_ms) - self._lost_start_sum),
                    identity_mismatch=self.identity_mismatch, cut_rejected=self.cut_rejected,
                    duplicate_register=self.duplicate_register)
