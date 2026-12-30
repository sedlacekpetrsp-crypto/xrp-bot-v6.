"""EXIT-WAIT decomposition for SPOT-LED exits — BOUNDED PROPOSAL r3 (PAPER, NOT wired, diagnostics only, never net).

History: r1 `901ce19d` (Dot DOT-20261230-0800-EXIT-QUOTE), r2 `68e98391` (Dot EXIT-WAIT-R1 MAJOR 1-3: measured from the
fill, registration independent of receipts, quote_ok != accepted).  r3 = Dot DOT-20261230-1623-EXIT-WAIT-R2 (PR #196
8225575446), targeted only at the time axis and the marking of unknowns:

R2 MAJOR 1  RECEIPT and COMMIT are separate events on one monotone time axis.  `observe()` (receipt) never sees a commit
            time; a quote valid at receipt puts the record into `quote_ok_commit_unknown`.  Only `commit()` (a later event,
            0 <= commit - receipt <= STALE_EXIT_MS, negative = `commit_clock_error`, rejected, state stays unknown) moves
            the state to `gate_accepted` / `commit_rejected` / `gate_src_before_due`; `first_gate_accepted_ms` is the COMMIT
            time.  A cut closes on what is known AT the cut: a commit not yet recorded stays unknown, a later commit() for
            a finalized record is ignored (never back-dated).  `gate_accepted` = accepted by the exit DATA GATE, NOT an
            executed exit: without the run_exits watermark / commit result it does not evidence a fill.
R2 MAJOR 2  Observation completeness != evidenced acceptance.  `incomplete` includes unknown commit (a pending commit
            lost by a newer receipt or by the cut; receipt->commit time of a recorded commit stays visible as latency in
            `quote_ok_commit_unknown`), commit/receipt clock errors and identity rejects.  Capacity loss counts UNIQUE fill identities (bounded set; overflow counted separately
            and flagged).  Duplicate identity under another key is rejected.  `aggregate()` reconciles the captured records
            against the LEDGER cohort (caller-supplied identities): shares are over CAPTURED positions only; capacity
            loss, missing and extra positions are reported separately; `coverage_complete` is never claimed without a
            reconciled cohort.  Before runtime the caller must use unique keys and supply the ledger cohort.

Kept from r2: V3 time split exactly at exit_due (`pre_due`/`post_due`), V4 one phase `post_fill`; zero attempts stay in
the denominator; cut before the last event is rejected (ValueError, position kept); carry-in = `carry_in_unknown`;
excess of an inter-event interval above cadence = `gap_unknown` unless a dispatch time splits it.
Each interval (previous event, event] is attributed to the state known at its start, capped at cadence + slack.
Invariant (tested): per record sum over phases and buckets == cut - filled_at.  Bounded, no I/O, no requests, no DB
writes.  Not a cause verdict, not performance, no tuning, no P/L.
"""
from __future__ import annotations

import math

MAX_QUOTE_AGE = 25_000      # spot_led_forward.py:23 @ e385ad82
STALE_EXIT_MS = 5_000       # spot_led_forward.py:873 @ e385ad82 (exits-only observation age at commit)
NOMINAL_MS = 5_000          # EXIT_PERIOD (spot_led_forward.py:902 @ e385ad82)
LOOP_SLACK_MS = 2_500       # tolerated jitter above the cadence before the excess counts as a gap
CAP_MS = NOMINAL_MS + LOOP_SLACK_MS
MAX_POSITIONS = 256
MAX_LOST_TRACKED = 4_096    # bounded dedup of capacity-lost fill identities
LEGS = ('V3', 'V4')
OBS = ('transport', 'no_quote', 'malformed', 'future', 'stale', 'depth', 'pre_fill')
GATE = ('quote_ok_commit_unknown', 'commit_rejected', 'gate_src_before_due', 'gate_accepted')
GAPS = ('awaiting_first_tick', 'unobserved', 'gap_unknown', 'loop_delay', 'request_wait', 'carry_in_unknown')
BUCKETS = OBS + GATE + GAPS


def _finite(x):
    v = float(x)
    if not math.isfinite(v): raise ValueError('non-finite')
    return v


def classify_receipt(p: dict, raw, recv_ms: int, fetch_ok: bool = True):
    """Mirror of the e385ad82 exit gate at the RECEIPT time. Returns (reason, source_ts or None)."""
    if not fetch_ok: return 'transport', None
    if not raw: return 'no_quote', None
    try:
        t = int(raw['time']); bid = _finite(raw['bidPrice']); ask = _finite(raw['askPrice'])
        bidqty = _finite(raw['bidQty']); askqty = _finite(raw['askQty'])
        if not (0 < bid <= ask and bidqty > 0 and askqty > 0): return 'malformed', None
        if 'ct' in raw and not (_finite(raw['ct']) > 0 and _finite(raw['lot']) > 0 and _finite(raw['min']) > 0):
            return 'malformed', None
    except (KeyError, TypeError, ValueError, OverflowError):
        return 'malformed', None
    age = recv_ms - t
    if age < 0: return 'future', None
    if age > MAX_QUOTE_AGE: return 'stale', None
    if p['qty'] > (bidqty if p['side'] == 1 else askqty): return 'depth', None
    if t <= p['filled_at']: return 'pre_fill', None
    return 'quote_ok_commit_unknown', t


def gate_commit(p: dict, src_ms: int, recv_ms: int, commit_ms: int, leg: str = 'V3') -> str:
    """Commit revalidation (spot_led_forward.py:873-886) + V3 due gate (:379-381), evaluated at the COMMIT event.
    Negative commit - receipt is a clock error (not a gate result)."""
    d = int(commit_ms) - int(recv_ms)
    if d < 0: return 'commit_clock_error'
    if d > STALE_EXIT_MS or not (0 <= int(commit_ms) - int(src_ms) <= MAX_QUOTE_AGE): return 'commit_rejected'
    if leg == 'V3' and src_ms < p['exit_due']: return 'gate_src_before_due'
    return 'gate_accepted'


def classify(p: dict, raw, recv_ms: int, fetch_ok: bool = True, commit_ms=None, leg: str = 'V3') -> str:
    """Convenience composition for stateless checks (the tracker uses separate receipt and commit events)."""
    reason, src = classify_receipt(p, raw, recv_ms, fetch_ok)
    if src is None or commit_ms is None: return reason
    return gate_commit(p, src, recv_ms, commit_ms, leg)


def _ident(bot, symbol, fill_id, filled_at):
    return (str(bot), str(symbol), str(fill_id), int(filled_at))


class ExitWaitTracker:
    """Register each position at fill (or at tracker start for carry-in); observe() per receipt; commit() per commit."""

    def __init__(self, max_positions: int = MAX_POSITIONS, max_lost_tracked: int = MAX_LOST_TRACKED):
        self.max_positions = max_positions; self.max_lost_tracked = max_lost_tracked
        self.pos: dict[str, dict] = {}
        self._active_idents: dict[tuple, str] = {}
        self._lost: dict[tuple, int] = {}          # unique capacity-lost fill identities -> filled_at
        self.lost_untracked = 0; self.lost_repeat = 0
        self.identity_mismatch = 0; self.cut_rejected = 0; self.duplicate_register = 0; self.duplicate_ident = 0
        self.commit_unmatched = 0

    # ---- registration (independent of receipts) ----
    def register(self, key, *, bot, symbol, fill_id, filled_at, qty, side, leg, exit_due=None, start_ms=None):
        if leg not in LEGS: raise ValueError('leg')
        ident = _ident(bot, symbol, fill_id, filled_at)
        rec = self.pos.get(key)
        if rec is not None:
            if rec['ident'] != ident: self.identity_mismatch += 1
            else: self.duplicate_register += 1
            return False
        if ident in self._active_idents:              # same fill under another key: keys must be unique per fill
            self.duplicate_ident += 1; return False
        filled_at = int(filled_at); start = filled_at if start_ms is None else int(start_ms)
        if start < filled_at: raise ValueError('start before fill')
        if leg == 'V3' and exit_due is None: raise ValueError('V3 needs exit_due')
        if len(self.pos) >= self.max_positions:
            if ident in self._lost: self.lost_repeat += 1
            elif len(self._lost) < self.max_lost_tracked: self._lost[ident] = filled_at
            else: self.lost_untracked += 1
            return False
        phases = ('pre_due', 'post_due') if leg == 'V3' else ('post_fill',)
        rec = self.pos[key] = dict(
            ident=ident, leg=leg, filled_at=filled_at, start_ms=start, carry_in=start > filled_at,
            exit_due=None if exit_due is None else int(exit_due), qty=float(qty), side=int(side),
            last_ms=start, last_recv_ms=None, state=None, pending=None, attempts=0, commits=0,
            clock_regressions=0, commit_clock_errors=0, commit_lost=0, identity_rejects=0, max_gap_ms=0,
            first_receive_ms=None, first_quote_ok_ms=None, first_gate_accepted_ms=None,
            ms={ph: {b: 0 for b in BUCKETS} for ph in phases})
        self._active_idents[ident] = key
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
        held = min(gap, CAP_MS)
        self._add(rec, a, a + held, rec['state'] or 'awaiting_first_tick')
        if gap <= held: return
        x0 = a + held
        if tail or dispatch_ms is None:
            self._add(rec, x0, end, 'unobserved' if tail or rec['attempts'] == 0 else 'gap_unknown'); return
        d = min(max(int(dispatch_ms), x0), end)               # dispatch known: loop part, then request part
        self._add(rec, x0, d, 'loop_delay'); self._add(rec, d, end, 'request_wait')

    def _check(self, key, ident):
        rec = self.pos.get(key)
        if rec is None: return None
        if _ident(*ident) != rec['ident']:
            self.identity_mismatch += 1; rec['identity_rejects'] += 1; return None
        return rec

    # ---- receipt event ----
    def observe(self, key, ident, raw, recv_ms, fetch_ok=True, dispatch_ms=None):
        """One exit attempt RECEIVED at recv_ms. No commit information here. Returns bucket or None."""
        rec = self._check(key, ident)
        if rec is None: return None
        recv_ms = int(recv_ms)
        if recv_ms < rec['last_ms'] or (rec['attempts'] and recv_ms == rec['last_ms']):
            rec['clock_regressions'] += 1; return None
        if dispatch_ms is not None and not (rec['last_ms'] <= int(dispatch_ms) <= recv_ms): dispatch_ms = None
        p = dict(qty=rec['qty'], side=rec['side'], filled_at=rec['filled_at'], exit_due=rec['exit_due'])
        reason, src = classify_receipt(p, raw, recv_ms, fetch_ok)
        if rec['pending'] is not None: rec['commit_lost'] += 1       # newer receipt before the commit was recorded
        self._interval(rec, recv_ms, dispatch_ms=dispatch_ms)
        if rec['last_recv_ms'] is not None: rec['max_gap_ms'] = max(rec['max_gap_ms'], recv_ms - rec['last_recv_ms'])
        else: rec['max_gap_ms'] = max(rec['max_gap_ms'], recv_ms - rec['start_ms'])
        rec['attempts'] += 1; rec['last_ms'] = rec['last_recv_ms'] = recv_ms; rec['state'] = reason
        rec['pending'] = None if src is None else dict(recv=recv_ms, src=src)
        if rec['first_receive_ms'] is None: rec['first_receive_ms'] = recv_ms
        if src is not None and rec['first_quote_ok_ms'] is None: rec['first_quote_ok_ms'] = recv_ms
        return reason

    # ---- commit event ----
    def commit(self, key, ident, recv_ms, commit_ms):
        """The exit loop's commit revalidation for the receipt at recv_ms happened at commit_ms (a later event).
        Returns the gate result, 'commit_clock_error', or None (unknown position / no matching pending receipt)."""
        rec = self._check(key, ident)
        if rec is None: return None
        pend = rec['pending']
        if pend is None or pend['recv'] != int(recv_ms):
            self.commit_unmatched += 1; return None
        commit_ms = int(commit_ms)
        p = dict(exit_due=rec['exit_due'])
        res = gate_commit(p, pend['src'], pend['recv'], commit_ms, rec['leg'])
        if res == 'commit_clock_error' or commit_ms < rec['last_ms']:
            rec['commit_clock_errors'] += 1; return 'commit_clock_error'      # state stays quote_ok_commit_unknown
        self._interval(rec, commit_ms)                                        # receipt -> commit stays unknown
        rec['last_ms'] = commit_ms; rec['state'] = res; rec['pending'] = None; rec['commits'] += 1
        if res == 'gate_accepted' and rec['first_gate_accepted_ms'] is None: rec['first_gate_accepted_ms'] = commit_ms
        return res

    # ---- closing ----
    def finalize(self, key, cut_ms, status='closed'):
        """Close at cut_ms with what is known AT the cut. A cut before the last event is rejected (ValueError)."""
        rec = self.pos.get(key)
        if rec is None: return None
        cut_ms = int(cut_ms)
        if cut_ms < rec['last_ms']:
            self.cut_rejected += 1; raise ValueError('cut before last event')
        del self.pos[key]; self._active_idents.pop(rec['ident'], None)
        if rec['pending'] is not None: rec['commit_lost'] += 1          # commit not known at the cut
        self._interval(rec, cut_ms, tail=True)
        rec.pop('state', None); rec.pop('pending', None)
        rec['status'] = status; rec['cut_ms'] = cut_ms
        rec['total_ms'] = cut_ms - rec['filled_at']
        # receipt->commit time of a RECORDED commit stays in quote_ok_commit_unknown as latency; the record is
        # incomplete only when a commit outcome is unknown (pending lost by a newer receipt or by the cut)
        unknown_commit = rec['commit_lost'] > 0
        rec['commit_unknown'] = bool(unknown_commit)
        rec['incomplete'] = bool(rec['attempts'] == 0 or rec['carry_in'] or status != 'closed' or unknown_commit
                                 or rec['commit_clock_errors'] or rec['clock_regressions'] or rec['identity_rejects']
                                 or any(b['unobserved'] or b['gap_unknown'] for b in rec['ms'].values()))
        rec['wait_after_due_to_gate_accepted_ms'] = (None if rec['leg'] != 'V3' or rec['first_gate_accepted_ms'] is None
                                                     else rec['first_gate_accepted_ms'] - rec['exit_due'])
        return rec

    def finalize_all(self, cut_ms):
        """Whole cut cohort: every still-registered position is closed as open_at_cut (incomplete)."""
        cut_ms = int(cut_ms)
        if any(cut_ms < r['last_ms'] for r in self.pos.values()):
            self.cut_rejected += 1; raise ValueError('cut before last event')
        return [self.finalize(k, cut_ms, status='open_at_cut') for k in list(self.pos)]

    @property
    def lost_positions(self):
        return len(self._lost) + self.lost_untracked

    def aggregate(self, records, cut_ms, ledger_cohort=None) -> dict:
        """Bounded summary per leg and phase over CAPTURED records only.  With `ledger_cohort` (iterable of fill identities
        (bot, symbol, fill_id, filled_at) from the ledger for the same cut) the captured records are reconciled:
        missing / extra / duplicate / capacity-lost are reported separately and `coverage_complete` is True only if every
        ledger fill is captured exactly once, nothing extra, no capacity loss and no record incomplete."""
        out = {}
        seen = {}
        for r in records:
            seen[r['ident']] = seen.get(r['ident'], 0) + 1
            L = out.setdefault(r['leg'], dict(positions=0, incomplete=0, commit_unknown=0, never_gate_accepted=0,
                                              total_ms=0, phases={}))
            L['positions'] += 1; L['incomplete'] += r['incomplete']; L['total_ms'] += r['total_ms']
            L['commit_unknown'] += r['commit_unknown']
            L['never_gate_accepted'] += r['first_gate_accepted_ms'] is None
            for ph, b in r['ms'].items():
                acc = L['phases'].setdefault(ph, {k: 0 for k in BUCKETS})
                for k in BUCKETS: acc[k] += b[k]
        for L in out.values():
            for ph, acc in L['phases'].items():
                tot = sum(acc.values())
                L['phases'][ph] = dict(ms=acc, total_ms=tot,
                                       share_of_captured={k: (acc[k] / tot if tot else None) for k in BUCKETS})
        lost_known = set(self._lost)
        lost_ms_ub = max(0, sum(int(cut_ms) - f for f in self._lost.values()))
        cov = dict(reconciled=False, coverage_complete=False,
                   duplicate_records=sum(1 for c in seen.values() if c > 1))
        if ledger_cohort is not None:
            cohort = {_ident(*i) for i in ledger_cohort}
            captured = set(seen)
            cov.update(reconciled=True, ledger_positions=len(cohort), captured_in_ledger=len(captured & cohort),
                       extra_not_in_ledger=len(captured - cohort), capacity_lost_in_ledger=len(lost_known & cohort),
                       missing_unexplained=len(cohort - captured - lost_known))
            cov['coverage_complete'] = bool(
                cov['captured_in_ledger'] == len(cohort) and not cov['extra_not_in_ledger']
                and not cov['duplicate_records'] and self.lost_positions == 0 and self.identity_mismatch == 0
                and not any(r['incomplete'] for r in records))
        return dict(legs=out, coverage=cov, lost_positions=self.lost_positions, lost_untracked=self.lost_untracked,
                    lost_dedup_overflow=self.lost_untracked > 0, lost_repeat=self.lost_repeat,
                    lost_ms_upper_bound=(lost_ms_ub if self.lost_untracked == 0 else None),   # None = unbounded
                    identity_mismatch=self.identity_mismatch, duplicate_ident=self.duplicate_ident,
                    cut_rejected=self.cut_rejected, duplicate_register=self.duplicate_register,
                    commit_unmatched=self.commit_unmatched)
