"""Fake-clock capacity model of the shared OKX gate for SPOT-LED V2 + V3 + V4 (PAPER).

Deterministic discrete-event simulation (no network, no running bot touched). Models the code paths:
- OKX_GATE: one send slot every GATE_SPACING s, FIFO by issue time, response after RTT.
- Exit loops V2/V3/V4 (`held_tick`): every EXIT_PERIOD s after the previous cycle ends, 1 bulk
  ticker + 1 funding request per held position issued concurrently (each funding bounded by
  FUNDING_WAIT, which only cuts the wait, not the gate slot).
- V2 full tick: snapshot = ticker + 12 funding SEQUENTIAL; in the entry window additionally 12 OKX
  candle requests (semaphore 4) and a second snapshot; then sleep 20 s.
- V3 full tick: ticker + funding for held positions sequential; in the entry window 60 OKX candle
  requests (semaphore 8), ticker again and funding for held + fresh signals; then sleep 20 s.
  (Binance spot requests use a separate gate and are not modelled.)
Output: distribution of exit-cycle durations (issue -> last response) per loop and gate utilization.
It is a model, not a live measurement; live cadence comes from `exit_verified_at` after deployment.
"""
from __future__ import annotations

import heapq

GATE_SPACING = .12
RTT = .25
EXIT_PERIOD = 5.
STEP = 300.
ENTRY_WINDOW = (2., 75.)


class Gate:
    def __init__(self): self.next = 0.; self.busy = 0.
    def send(self, t):
        slot = max(t, self.next); self.next = slot+GATE_SPACING; self.busy += GATE_SPACING
        return slot+RTT


def in_window(t): return ENTRY_WINDOW[0] <= t % STEP <= ENTRY_WINDOW[1]


def simulate(seconds=1800., held=(10, 10, 10), v3_signals=10, v2_pairs=12, v3_pairs=60):
    """held = open positions of (V2, V3, V4). Returns per-loop exit-cycle stats and gate utilization."""
    gate = Gate(); heap = []; cycles = {'V2': [], 'V3': [], 'V4': []}; seq = [0]

    def push(t, gen):
        seq[0] += 1; heapq.heappush(heap, (t, seq[0], gen))

    def exit_loop(name, n):
        t = yield None
        while True:
            if not n:                                              # exit_loop skips I/O when flat
                t = yield t+EXIT_PERIOD; continue
            start = t
            done = max(gate.send(t) for _ in range(1+n))          # concurrent batch
            cycles[name].append(done-start)
            t = yield done+EXIT_PERIOD

    def batch_conc(t, k, sem):
        """k requests with at most `sem` in flight; returns completion time."""
        inflight, end = [], t
        for _ in range(k):
            if len(inflight) >= sem:
                inflight.sort(); t = inflight.pop(0)
            c = gate.send(t); inflight.append(c); end = max(end, c)
        return end

    def seqreq(t, k):
        for _ in range(k): t = gate.send(t)
        return t

    def v2_full():
        t = yield None
        while True:
            t = seqreq(t, 1+v2_pairs)                              # snapshot
            if in_window(t):
                t = batch_conc(t, v2_pairs, 4); t = seqreq(t, 1+v2_pairs)
            t = yield t+20.

    def v3_full(n_held):
        t = yield None
        while True:
            t = seqreq(t, 1+n_held)
            if in_window(t):
                t = batch_conc(t, v3_pairs, 8); t = seqreq(t, 1+n_held+v3_signals)
            t = yield t+20.

    gens = [exit_loop('V2', held[0]), exit_loop('V3', held[1]), exit_loop('V4', held[2]), v2_full(), v3_full(held[1])]
    for i, g in enumerate(gens):
        next(g); push(i*.01, g)
    while heap:
        t, _, g = heapq.heappop(heap)
        if t > seconds: break
        push(g.send(t), g)

    def stats(xs):
        if not xs: return dict(n=0, p50=None, p95=None, max=None)
        xs = sorted(xs)
        return dict(n=len(xs), p50=xs[len(xs)//2], p95=xs[int(.95*(len(xs)-1))], max=xs[-1])
    return dict(gate_utilization=gate.busy/seconds, exit_cycle_s={k: stats(v) for k, v in cycles.items()},
                exit_period_effective_max_s={k: EXIT_PERIOD+max(v) for k, v in cycles.items() if v})


if __name__ == '__main__':
    import json
    for held in ((0, 0, 0), (3, 3, 3), (10, 10, 10)):
        print(held, json.dumps(simulate(held=held), indent=1))
