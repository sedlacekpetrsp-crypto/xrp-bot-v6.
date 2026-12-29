"""Fake-clock model of the V3 entry-window capture queue (B3/B4 SYNTHETIC ONLY, PAPER, no network).

Mirrors the structure of e385ad82 research/spot_led_forward_v3.py:249-267: one asyncio.Semaphore(N)
over the universe in its fixed order, each symbol = spot klines + OKX candles in parallel, then
closed_pair() checks the wall clock against ENTRY_WINDOW (75 s after the 5m close). A symbol whose
answer arrives after the window is `not_closed_or_late`, exactly like a missing source bar.

Purpose: a discriminating experiment design for 0672 ("missing rises with universe rank 41-60"):
  * QUEUE hypothesis  - missingness is caused by the slot (waiting in the FIFO queue);
  * SOURCE hypothesis - missingness belongs to the symbol (thin/late source bars).
Under a controlled permutation of the request order, queue-caused missingness moves with the slot,
source-caused missingness stays with the symbol. Nothing here touches the bot, DB or Render.
"""
from __future__ import annotations

import heapq
import random
from dataclasses import dataclass, field

ENTRY_WINDOW_MS = 75_000
FIRST_TICK_MS = 2_000          # earliest in-window start (2000 <= now - close)


@dataclass
class Attempt:
    symbol: str
    slot: int                  # 0-based position in request order (rank)
    request_ms: int            # gate acquired, request sent (relative to bar close)
    receive_ms: int            # both legs in hand
    gate_wait_ms: int
    reason: str                # ok | late_window | source_missing


@dataclass
class Model:
    concurrency: int = 8
    start_ms: int = 5_000                        # tick start after bar close
    latency_ms: dict = field(default_factory=dict)  # symbol -> request latency (max of the 2 legs)
    default_latency_ms: int = 9_000
    source_missing: frozenset = frozenset()      # symbols whose source bar is absent (SOURCE hyp.)


def run_window(order: list[str], m: Model) -> list[Attempt]:
    """Deterministic FIFO simulation of Semaphore(concurrency) in `order`."""
    free = [m.start_ms] * m.concurrency           # times at which each permit becomes free
    heapq.heapify(free)
    out = []
    for slot, sym in enumerate(order):
        t_acq = max(heapq.heappop(free), m.start_ms)
        lat = m.latency_ms.get(sym, m.default_latency_ms)
        t_rcv = t_acq + lat
        heapq.heappush(free, t_rcv)
        if not FIRST_TICK_MS <= t_rcv <= ENTRY_WINDOW_MS:
            reason = 'late_window'
        elif sym in m.source_missing:
            reason = 'source_missing'
        else:
            reason = 'ok'
        out.append(Attempt(sym, slot, t_acq, t_rcv, t_acq - m.start_ms, reason))
    return out


def tercile(slot: int, n: int) -> int:
    return min(2, slot * 3 // n)


def attribution(universe: list[str], m: Model, n_perm: int = 200, seed: int = 0) -> dict:
    """Controlled permutation test (synthetic only).

    slot_share  = share of missing attempts whose SLOT tercile equals their baseline slot tercile
                  is not informative alone, so we report two concordances over permutations:
      follows_slot   - missing rate by slot tercile under permutation ~ baseline by slot tercile
      follows_symbol - per-symbol missing indicator under permutation == baseline indicator
    Returns rates and a verdict QUEUE | SOURCE | MIXED | NONE.
    """
    rng = random.Random(seed)
    n = len(universe)
    base = {a.symbol: a.reason != 'ok' for a in run_window(universe, m)}
    if not any(base.values()):
        return {'verdict': 'NONE', 'missing_base': 0}
    sym_agree = 0; sym_total = 0
    late_by_ter = [0, 0, 0]; cnt_by_ter = [0, 0, 0]
    for _ in range(n_perm):
        order = universe[:]; rng.shuffle(order)
        for a in run_window(order, m):
            miss = a.reason != 'ok'
            sym_agree += miss == base[a.symbol]; sym_total += 1
            t = tercile(a.slot, n); cnt_by_ter[t] += 1; late_by_ter[t] += miss
    rate_by_ter = [late_by_ter[i] / cnt_by_ter[i] for i in range(3)]
    follows_symbol = sym_agree / sym_total
    slot_gradient = rate_by_ter[2] - rate_by_ter[0]
    if follows_symbol >= 0.99 and abs(slot_gradient) < 0.02:
        verdict = 'SOURCE'
    elif slot_gradient >= 0.2 and follows_symbol < 0.99:
        verdict = 'QUEUE'
    else:
        verdict = 'MIXED'
    return {'verdict': verdict, 'missing_base': sum(base.values()),
            'follows_symbol': round(follows_symbol, 4),
            'rate_by_slot_tercile': [round(r, 4) for r in rate_by_ter],
            'slot_gradient': round(slot_gradient, 4)}


def sweep_latency(universe: list[str], concurrency: int, latencies=(3_000, 6_000, 9_000, 12_000, 15_000),
                  start_ms: int = 5_000) -> list[dict]:
    """Where does the FIFO start cutting the last slots? (late count per slot tercile)."""
    rows = []
    for lat in latencies:
        att = run_window(universe, Model(concurrency=concurrency, start_ms=start_ms, default_latency_ms=lat))
        ter = [0, 0, 0]
        for a in att:
            ter[tercile(a.slot, len(universe))] += a.reason == 'late_window'
        rows.append({'latency_ms': lat, 'late_total': sum(ter), 'late_by_tercile': ter,
                     'last_receive_ms': max(a.receive_ms for a in att)})
    return rows


if __name__ == '__main__':
    import json
    U = [f'S{i:02d}' for i in range(60)]
    print(json.dumps({
        'sweep_c8': sweep_latency(U, 8),
        'queue_case': attribution(U, Model(default_latency_ms=11_000)),
        'source_case': attribution(U, Model(default_latency_ms=3_000, source_missing=frozenset(U[45:48]))),
    }, indent=1))
