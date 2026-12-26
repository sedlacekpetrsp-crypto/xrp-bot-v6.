"""Deadline-aware fake-clock capacity model of the shared OKX gate for SPOT-LED V2 + V3 + V4 (PAPER).

Deterministic time-stepped simulation (dt = 10 ms; no network, no running bot touched) of the code paths:
- OKX_GATE: one dispatch every GATE_SPACING s, strict FIFO by ENQUEUE time; response RTT later.
- `held_tick` exit loops V2/V3/V4: every EXIT_PERIOD s after the previous cycle, 1 bulk ticker + one
  funding request per held instrument, each funding bounded by FUNDING_WAIT measured from ENQUEUE
  (gate wait + RTT, exactly like `asyncio.wait_for(okx_get(...))`). A request whose deadline passes
  while queued is cancelled (no slot); one that is dispatched but answers after the deadline is lost.
- Shared funding cache (`v2.FUNDING_CACHE`, TTL FUNDING_TTL) and in-flight de-duplication per
  instrument: a loop reuses a fresh observation instead of issuing its own request. Freshness is the
  SOURCE time of the observation (a failure never renews it).
- V2 full tick: ticker + 12 funding sequential (8 s timeout); in the entry window 12 candles
  (semaphore 4) and a second snapshot; sleep 20 s. V3 full tick: ticker + funding for held sequential;
  in the entry window 60 candles (semaphore 8), ticker, funding for held + fresh signals; sleep 20 s.
Measured per held position and loop, on SOURCE time like the code: max(source - previous source,
tick - newest source) (the advance() gap rule), funding timeouts, ticker age at use, gate utilization.
It is a model, not a live measurement; live evidence = `exit_verified_at`, NAV points, `funding_diag`.
"""
from __future__ import annotations

from collections import deque

GATE_SPACING = .12
RTT = .25
DT = .01
EXIT_PERIOD = 5.
FUNDING_WAIT = 2.
FUNDING_TTL = 10.
FUNDING_TASK_MAX = 8.     # shared fetch lifetime (wait_for around okx_get incl. gate wait)
MAX_SOURCE_AGE = 25.
STEP = 300.
ENTRY_WINDOW = (2., 75.)


def in_window(t): return ENTRY_WINDOW[0] <= t % STEP <= ENTRY_WINDOW[1]


class Sim:
    def __init__(self, cache=True):
        self.t = 0.; self.queue = deque(); self.next_free = 0.; self.busy = 0.
        self.flight = []          # (done_t, req)
        self.cache = {}           # inst -> source time of last successful observation
        self.inflight = {}        # inst -> req
        self.use_cache = cache; self.timeouts = 0; self.cancelled = 0

    def enqueue(self, kind, inst=None, deadline=None):
        req = dict(kind=kind, inst=inst, enq=self.t, deadline=deadline, done=None, ok=None)
        self.queue.append(req); return req

    def step(self):
        while self.queue and self.t >= self.next_free:
            r = self.queue.popleft()
            if r['deadline'] is not None and self.t >= r['deadline']:
                if r['done'] is None: r['done'], r['ok'] = self.t, False
                self.cancelled += 1
                if r['kind'] == 'funding' and self.inflight.get(r['inst']) is r: self.inflight.pop(r['inst'])
                continue
            self.next_free = self.t+GATE_SPACING; self.busy += GATE_SPACING
            self.flight.append((self.t+RTT, r))
        keep = []
        for done, r in self.flight:
            if done <= self.t:
                ok = r['deadline'] is None or done <= r['deadline']
                r['done'], r['ok'] = done, ok
                if r['kind'] == 'funding':
                    if ok: self.cache[r['inst']] = done      # source ts ~ response time
                    else: self.timeouts += 1
                    self.inflight.pop(r['inst'], None)
            else: keep.append((done, r))
        self.flight = keep
        for r in list(self.queue):
            if r['deadline'] is not None and self.t >= r['deadline'] and r['done'] is None:
                r['done'], r['ok'] = self.t, False; self.timeouts += r['kind'] == 'funding'
                if r['kind'] == 'funding' and self.inflight.get(r['inst']) is r: self.inflight.pop(r['inst'])


def simulate(seconds=1800., held=(10, 10, 10), overlap_v3_v4=True, v3_signals=10, cache=True):
    sim = Sim(cache)
    insts = {'V2': [f'v2_{i}' for i in range(held[0])], 'V3': [f'u_{i}' for i in range(held[1])],
             'V4': [f'u_{i}' if overlap_v3_v4 else f'v4_{i}' for i in range(held[2])]}
    loops = {}
    for name in ('V2', 'V3', 'V4'):
        loops[name] = dict(state='idle', next=0.01*len(loops), reqs=[], start=0., ticks=[])
    last_valid = {(n, i): None for n in insts for i in insts[n]}
    gaps = {k: 0. for k in last_valid}
    ticker_age = []; waiter_miss = [0]

    def funding_req(inst, deadline):
        """Returns (request or None for cache hit, waiter deadline). The request itself lives until
        FUNDING_TASK_MAX after issue (shielded shared fetch); each waiter has its own deadline."""
        if sim.use_cache:
            src = sim.cache.get(inst)
            if src is not None and sim.t-src <= FUNDING_TTL: return None, deadline     # cache hit
            r = sim.inflight.get(inst)
            if r is not None and r['done'] is None: return r, deadline                  # join in-flight
            r = sim.enqueue('funding', inst, sim.t+FUNDING_TASK_MAX); sim.inflight[inst] = r
            return r, deadline
        return sim.enqueue('funding', inst, deadline), deadline                         # no cache: own wait_for

    # full-tick clients as simple sequential programs
    full = {'V2': dict(prog=deque(), cur=None, next=0.05, running=False), 'V3': dict(prog=deque(), cur=None, next=0.07, running=False)}

    def build_full(name):
        p = deque()
        if name == 'V2':
            p.append(('seq', 'ticker', None)); p.extend(('seq', 'funding', f'v2_{i}') for i in range(12))
            if in_window(sim.t):
                p.append(('conc', 'candle', 12, 4)); p.append(('seq', 'ticker', None))
                p.extend(('seq', 'funding', f'v2_{i}') for i in range(12))
        else:
            p.append(('seq', 'ticker', None)); p.extend(('seq', 'funding', i) for i in insts['V3'])
            if in_window(sim.t):
                p.append(('conc', 'candle', 60, 8)); p.append(('seq', 'ticker', None))
                p.extend(('seq', 'funding', i) for i in insts['V3']+[f'sig_{j}' for j in range(v3_signals)])
        return p

    steps = int(seconds/DT)
    for _ in range(steps):
        sim.step(); t = sim.t
        # exit loops
        for name, L in loops.items():
            if not insts[name]: continue
            if L['state'] == 'idle' and t >= L['next']:
                L['start'] = t; L['ticker'] = sim.enqueue('ticker')
                L['fund'] = {i: funding_req(i, t+FUNDING_WAIT) for i in insts[name]}
                L['state'] = 'wait'
            if L['state'] == 'wait':
                waiting = [r for r, dl in L['fund'].values() if r is not None and r['done'] is None and t < dl]
                if L['ticker']['done'] is not None and not waiting:
                    commit_t = t; ticker_age.append(commit_t-L['ticker']['done']+RTT/2)
                    L['ticks'].append(commit_t-L['start'])
                    for i in insts[name]:
                        r, dl = L['fund'][i]
                        if r is None: src = sim.cache.get(i)                                       # cache hit
                        elif r['done'] is not None and r['ok'] and r['done'] <= dl: src = r['done']  # answered in time
                        else: src = None; waiter_miss[0] += 1
                        if src is not None and commit_t-src > MAX_SOURCE_AGE: src = None           # revalidated at commit
                        prev = last_valid[(name, i)]
                        if src is not None:
                            if prev is not None: gaps[(name, i)] = max(gaps[(name, i)], src-prev)
                            last_valid[(name, i)] = src if prev is None else max(prev, src)
                        if last_valid[(name, i)] is not None:
                            gaps[(name, i)] = max(gaps[(name, i)], commit_t-last_valid[(name, i)])
                    L['state'] = 'idle'; L['next'] = t+EXIT_PERIOD
        # full ticks: sequential programs, candles concurrent under a semaphore
        for name, F in full.items():
            cur = F['cur']
            if cur is not None:
                if cur[0] == 'one':
                    if cur[1] is None or cur[1]['done'] is not None: F['cur'] = None
                else:
                    _, reqs, todo, sem = cur
                    while todo and sum(1 for r in reqs if r['done'] is None) < sem:
                        reqs.append(sim.enqueue('candle')); todo -= 1
                    F['cur'] = ('conc', reqs, todo, sem)
                    if not todo and all(r['done'] is not None for r in reqs): F['cur'] = None
            if F['cur'] is not None: continue
            if not F['prog']:
                if F['running']: F['running'] = False; F['next'] = t+20.
                if t < F['next']: continue
                F['prog'] = build_full(name); F['running'] = True
            op = F['prog'].popleft()
            if op[0] == 'seq':
                F['cur'] = ('one', funding_req(op[2], t+8.)[0] if op[1] == 'funding' else sim.enqueue(op[1]))
            else:
                F['cur'] = ('conc', [], op[2], op[3])
        sim.t = round(sim.t+DT, 6)

    def stats(xs):
        if not xs: return dict(n=0, p50=None, p95=None, max=None)
        xs = sorted(xs)
        return dict(n=len(xs), p50=xs[len(xs)//2], p95=xs[int(.95*(len(xs)-1))], max=xs[-1])
    never = [k for k, v in last_valid.items() if v is None]
    return dict(gate_utilization=sim.busy/seconds, funding_timeouts=sim.timeouts, cancelled=sim.cancelled,
                waiter_deadline_misses=waiter_miss[0],
                exit_cycle_s={k: stats(v['ticks']) for k, v in loops.items()},
                max_valid_funding_gap_s=max(gaps.values()) if gaps else 0., never_valid=len(never),
                ticker_age_at_commit_s=stats(ticker_age))


if __name__ == '__main__':
    import json
    for cache in (False, True):
        for held in ((3, 3, 3), (10, 10, 10)):
            print('cache', cache, held, json.dumps(simulate(held=held, cache=cache), indent=1))
