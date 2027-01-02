"""B3 per-attempt capture telemetry — BOUNDED PROPOSAL (PAPER only, NOT wired into any bot, no network).

Dot DOT-20261229-2100-PR196-R2 (#196 8198238596): "nejmenší ohraničený návrh B3/#162 s fake-clock testy a
kapacitním rozpočtem bez změny pořadí, pokusů, exit policy". This module is a pure side-log builder:
  * it never reads or changes request order, attempt count, retries, thresholds or exit policy;
  * every timestamp is passed in by the caller (fake clock in tests; in a future runtime: time.monotonic_ns
    for waits and wall ms for E/receive) — the module itself never calls time.*;
  * deadline only from the EXPECTED window close E: late <=> first_receive > E + ENTRY_WINDOW
    (never check - source_close; Dot R1 MAJOR 1);
  * per leg AND per required bar (E-600 s, E-300 s): present at source, final (OKX raw confirm == '1' exactly;
    Binance end == t+STEP-1 and end < check), anything malformed -> UNKNOWN (never False);
  * idempotent key (instance, run_id, leg, E, symbol, attempt_no); a duplicate key is dropped and counted,
    first received_at is never overwritten;
  * writer failure is counted (lost_events) and swallowed — diagnostics may fail open, a trade never depends on it.
Mirrors e385ad82 research/spot_led_forward.py:23 (STEP 300 000, ENTRY_WINDOW 75 000) and :269-277 (okx confirm).
"""
from __future__ import annotations

import json

STEP_MS = 300_000
ENTRY_WINDOW_MS = 75_000
FIRST_TICK_MS = 2_000
UNKNOWN = 'UNKNOWN'
REQUIRED_OFFSETS = (-600_000, -300_000)        # the two consecutive bars closed_pair() needs for window E


def bar_status_binance(rows, open_ms: int, check_ms: int):
    """('present'|'absent'|UNKNOWN, final True|False|UNKNOWN) for a Binance kline row list."""
    try:
        hit = [r for r in rows if int(r[0]) == open_ms]
        if not hit: return 'absent', False
        if len(hit) > 1: return UNKNOWN, UNKNOWN
        end = int(hit[0][6])
        if end != open_ms + STEP_MS - 1: return UNKNOWN, UNKNOWN
        return 'present', end < check_ms
    except (TypeError, ValueError, IndexError, OverflowError):
        return UNKNOWN, UNKNOWN


def bar_status_okx(raw, open_ms: int):
    """Same for OKX raw candles [ts,o,h,l,c,vol,volCcy,volCcyQuote,confirm]; final only for confirm == '1'."""
    try:
        hit = [r for r in raw if isinstance(r, list) and int(r[0]) == open_ms]
        if not hit: return 'absent', False
        if len(hit) > 1 or len(hit[0]) < 9: return UNKNOWN, UNKNOWN
        c = str(hit[0][8])
        if c == '1': return 'present', True
        if c == '0': return 'present', False
        return UNKNOWN, UNKNOWN
    except (TypeError, ValueError, OverflowError):
        return UNKNOWN, UNKNOWN


def classify(rec: dict) -> str:
    """Descriptive reason of ONE attempt (not a cause of the 0672 correlation). Combinations kept."""
    parts = []
    if rec['first_receive_ms'] is None: parts.append('NO_RESPONSE')
    elif rec['first_receive_ms'] > rec['E'] + ENTRY_WINDOW_MS: parts.append('LATE_WINDOW')
    elif rec['first_receive_ms'] < rec['E'] + FIRST_TICK_MS: parts.append('EARLY')
    for b in rec['bars']:
        if b['present'] == UNKNOWN or b['final'] == UNKNOWN: parts.append(f"UNKNOWN:{b['leg']}"); continue
        if b['present'] == 'absent': parts.append(f"SOURCE_ABSENT:{b['leg']}")
        elif b['final'] is False: parts.append(f"NOT_FINAL:{b['leg']}")
    return '+'.join(dict.fromkeys(parts)) or 'ok'


def make_record(*, instance, run_id, leg, E, symbol, attempt_no, rank, gate_wait_ns, dispatch_ms,
                receive_spot_ms, receive_perp_ms, spot_rows, okx_raw, http_status=None, retry_of=None) -> dict:
    """One attempt row. receive_* = actual arrival of each leg (None = no response)."""
    first = None if receive_spot_ms is None or receive_perp_ms is None else max(receive_spot_ms, receive_perp_ms)
    check = first if first is not None else E + ENTRY_WINDOW_MS
    bars = []
    for off in REQUIRED_OFFSETS:
        t = E + off
        p, f = bar_status_binance(spot_rows or [], t, check); bars.append(dict(leg='spot', open_ms=t, present=p, final=f))
        p, f = bar_status_okx(okx_raw or [], t); bars.append(dict(leg='perp', open_ms=t, present=p, final=f))
    rec = dict(key=f'{instance}|{run_id}|{leg}|{E}|{symbol}|{attempt_no}', E=E, symbol=symbol, rank=rank,
               attempt_no=attempt_no, retry_of=retry_of, gate_wait_ms=round(gate_wait_ns / 1e6, 3),
               dispatch_ms=dispatch_ms, receive_spot_ms=receive_spot_ms, receive_perp_ms=receive_perp_ms,
               first_receive_ms=first, http_status=http_status, bars=bars)
    rec['reason'] = classify(rec)
    return rec


class AttemptLog:
    """Append-only, idempotent JSONL side log with explicit loss accounting. `sink` is any callable(str)."""

    def __init__(self, sink):
        self.sink = sink
        self.seen: set = set()
        self.written = self.duplicates = self.lost_events = 0

    def append(self, rec: dict) -> bool:
        try:
            if rec['key'] in self.seen:
                self.duplicates += 1          # first received_at is never overwritten
                return False
            line = json.dumps(rec, separators=(',', ':'), sort_keys=True)
            self.sink(line)
            self.seen.add(rec['key']); self.written += 1
            return True
        except Exception:                     # fail open for diagnostics only
            self.lost_events += 1
            return False

    def counters(self) -> dict:
        return dict(written=self.written, duplicates=self.duplicates, lost_events=self.lost_events)


def capacity_budget(symbols: int = 60, attempts_per_symbol: float = 1.0, legs: int = 1,
                    bytes_per_record: int = 900, retention_days: int = 30) -> dict:
    """Storage/write budget of the side log (no extra HTTP request: it only records responses already fetched)."""
    per_day = int(symbols * attempts_per_symbol * legs * (86_400_000 // STEP_MS))
    mb_day = per_day * bytes_per_record / 1e6
    return dict(records_per_day=per_day, mb_per_day=round(mb_day, 2), mb_retention=round(mb_day * retention_days, 1),
                extra_http_requests=0, extra_binance_weight=0)
