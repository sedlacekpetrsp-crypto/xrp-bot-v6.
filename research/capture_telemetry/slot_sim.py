"""Fake-clock model of the V3 entry-window capture queue (SYNTHETIC ONLY, PAPER, no network).

Mirrors the structure of e385ad82 research/spot_led_forward_v3.py:249-267: one asyncio.Semaphore(N)
over the universe in its fixed order, each symbol = spot klines + OKX candles in parallel, then
closed_pair() checks the wall clock against ENTRY_WINDOW (75 s after the expected 5m close E).

r2 (Dot DOT-20261229-2030-PR196-R1): this is an ILLUSTRATION, not a cause classifier of real data and
not a capacity proof. Causes are known here only because the model constructs them:
  QUEUE_WAIT        - late only because of time waiting for a permit (would be on time with zero wait);
  SERVICE_LATENCY   - late even with zero wait (request/transport latency alone exceeds the deadline);
  SOURCE_ABSENT     - a required bar is absent/not final at the source (independent of lateness);
  combinations are kept as such (e.g. 'QUEUE_WAIT+SOURCE_ABSENT'), never merged into one label.
Deadline is computed only from the expected window close E (E + ENTRY_WINDOW), never from a
source bar's close time. The permutation report never short-circuits on a clean baseline.
"""
from __future__ import annotations

import heapq
import random
from dataclasses import dataclass, field

ENTRY_WINDOW_MS = 75_000
FIRST_TICK_MS = 2_000          # earliest in-window start (2000 <= now - E)
CAUSES = ('QUEUE_WAIT', 'SERVICE_LATENCY', 'SOURCE_ABSENT')


@dataclass
class Attempt:
    symbol: str
    slot: int                  # 0-based position in request order (rank)
    request_ms: int            # permit acquired, request dispatched (relative to E)
    receive_ms: int            # both legs in hand (= check time in the model)
    gate_wait_ms: int
    causes: tuple              # subset of CAUSES; () = ok

    @property
    def missing(self) -> bool:
        return bool(self.causes)

    @property
    def label(self) -> str:
        return '+'.join(self.causes) or 'ok'


@dataclass
class Model:
    concurrency: int = 8
    start_ms: int = 5_000                           # tick start after E
    latency_ms: dict = field(default_factory=dict)  # symbol -> request latency (max of the 2 legs)
    default_latency_ms: int = 9_000
    source_absent: frozenset = frozenset()          # symbols whose required bar is absent/not final


def run_window(order: list[str], m: Model) -> list[Attempt]:
    """Deterministic FIFO simulation of Semaphore(concurrency) in `order`."""
    free = [m.start_ms] * m.concurrency
    heapq.heapify(free)
    deadline = ENTRY_WINDOW_MS                      # E + ENTRY_WINDOW, relative to E
    out = []
    for slot, sym in enumerate(order):
        t_acq = max(heapq.heappop(free), m.start_ms)
        lat = m.latency_ms.get(sym, m.default_latency_ms)
        t_rcv = t_acq + lat
        heapq.heappush(free, t_rcv)
        causes = []
        if not FIRST_TICK_MS <= t_rcv <= deadline:
            causes.append('QUEUE_WAIT' if m.start_ms + lat <= deadline else 'SERVICE_LATENCY')
        if sym in m.source_absent:
            causes.append('SOURCE_ABSENT')
        out.append(Attempt(sym, slot, t_acq, t_rcv, t_acq - m.start_ms, tuple(causes)))
    return out


def tercile(slot: int, n: int) -> int:
    return min(2, slot * 3 // n)


def attribution(universe: list[str], m: Model, n_perm: int = 200, seed: int = 0,
                min_events: int = 10) -> dict:
    """Synthetic permutation report over ALL windows (baseline + permutations), zeros included.

    - missing count per window (baseline and every permutation), share of permutations that change it;
    - missing rate by slot tercile; per-symbol concordance with baseline;
    - cause counts (combinations kept as their own label);
    - INCONCLUSIVE when fewer than `min_events` missing attempts in total; MIXED when >1 label.

    Dot PR196-R2 MINOR: counts summed over permutations of ONE artificial window are simulated multiplicity
    (the same absent symbol counted n_perm+1 times), NOT N_eff and NOT independent market events;
    `min_events` is an illustration threshold of this toy model, never a statistical gate for real data.
    """
    rng = random.Random(seed)
    n = len(universe)
    base_att = run_window(universe, m)
    base = {a.symbol: a.missing for a in base_att}
    windows = [sum(base.values())]
    cause_counts: dict = {}
    for a in base_att:
        if a.missing: cause_counts[a.label] = cause_counts.get(a.label, 0) + 1
    sym_agree = sym_total = 0
    miss_by_ter = [0, 0, 0]; cnt_by_ter = [0, 0, 0]
    for _ in range(n_perm):
        order = universe[:]; rng.shuffle(order)
        k = 0
        for a in run_window(order, m):
            sym_agree += a.missing == base[a.symbol]; sym_total += 1
            t = tercile(a.slot, n); cnt_by_ter[t] += 1; miss_by_ter[t] += a.missing
            if a.missing:
                k += 1; cause_counts[a.label] = cause_counts.get(a.label, 0) + 1
        windows.append(k)
    total = sum(windows)
    rate = [miss_by_ter[i] / cnt_by_ter[i] for i in range(3)] if n_perm else [0.0, 0.0, 0.0]
    if total < min_events:
        verdict = 'INCONCLUSIVE'
    elif len(cause_counts) == 1:
        verdict = next(iter(cause_counts))
    else:
        verdict = 'MIXED'
    return {'verdict': verdict, 'total_missing': total,
            'missing_base': windows[0],
            'missing_perm_min': min(windows[1:]) if n_perm else None,
            'missing_perm_max': max(windows[1:]) if n_perm else None,
            'share_perm_changed': round(sum(w != windows[0] for w in windows[1:]) / max(1, n_perm), 4),
            'follows_symbol': round(sym_agree / sym_total, 4) if sym_total else None,
            'rate_by_slot_tercile': [round(r, 4) for r in rate],
            'slot_gradient': round(rate[2] - rate[0], 4),
            'cause_counts': dict(sorted(cause_counts.items()))}


def sweep_latency(universe: list[str], concurrency: int, latencies=(3_000, 6_000, 9_000, 12_000, 15_000),
                  start_ms: int = 5_000) -> list[dict]:
    """Where does the FIFO start cutting the last slots? (late count per slot tercile)."""
    rows = []
    for lat in latencies:
        att = run_window(universe, Model(concurrency=concurrency, start_ms=start_ms, default_latency_ms=lat))
        ter = [0, 0, 0]
        for a in att:
            ter[tercile(a.slot, len(universe))] += a.missing
        rows.append({'latency_ms': lat, 'late_total': sum(ter), 'late_by_tercile': ter,
                     'last_receive_ms': max(a.receive_ms for a in att)})
    return rows


if __name__ == '__main__':
    import json
    U = [f'S{i:02d}' for i in range(60)]
    print(json.dumps({
        'sweep_c8': sweep_latency(U, 8),
        'queue_case': attribution(U, Model(default_latency_ms=11_000)),
        'source_case': attribution(U, Model(default_latency_ms=3_000, source_absent=frozenset(U[45:48]))),
        'dot_counterexample_S00_70s': attribution(U, Model(default_latency_ms=3_000, latency_ms={'S00': 70_000})),
        'slow_symbol_80s': attribution(U, Model(default_latency_ms=3_000, latency_ms={'S00': 80_000})),
    }, indent=1))
