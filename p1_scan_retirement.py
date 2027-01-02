"""P1 retirement of four paused PAPER market scans (owner 2027-01-02, #145 8301610275).

Scope: WHALE (blue whale mirror incl. trendline), BEST (BEST-OF incl. EMA 4h) and the
SWING worker (AROON 1h/4h + SUPERTREND 4h). All four are already owner-paused (no entries
since 2026-11-06); this module only stops their own market polling once the account is
verified fresh-flat.

Invariants (PAPER only):
- No DB delete, no schema change, no history/ledger change; DB reads here are read-only.
- FLAT only when BOTH the persisted DB state (fresh read) and the in-memory state are
  well-formed and empty. Missing/malformed/unreadable/stale = UNKNOWN, never FLAT.
- NONFLAT -> the original worker runs (exit drain with existing SL/TP/trailing; entries stay
  blocked by the existing pause guards). A stopped worker is (re)started ONLY after the
  in-memory account was rehydrated from the persisted full state (read-only) and validated
  equal to it (R2, Dot #145 8306490781 BLOCKER 2): a writing worker never starts from a
  stale/default snapshot.
- UNKNOWN -> a running worker keeps running (it owns the state); a stopped worker is NOT
  started (fail-closed) and the bot reports UNKNOWN (unhealthy), retried every check.
- While the worker is stopped, memory must equal the persisted ledger (balance, positions,
  history); otherwise it is rehydrated read-only, and if that fails the verdict is UNKNOWN
  (R2 MAJOR 1: no FLAT from cold defaults).
- Routine checks of a stopped worker read only a server-side md5 digest; the full state is
  read only at first check or when the digest changes (R2 MINOR cost).
- FLAT -> the worker is stopped; status is an explicit ARCHIVED record, not a fake heartbeat.
  ARCHIVED counts as healthy only while the supervisor is alive and its check is fresh.
- Shared code (bestof core http_client/get_klines/get_live_price, swing_paper.connect,
  read endpoints, journals already persisted) is untouched.
- Rollback: env P1_SCAN_RETIREMENT=0 restores the previous behaviour (workers always run).
"""
import asyncio
import copy
import json
import os
import time
from datetime import datetime, timezone

BUILD = "P1-SCAN-RETIREMENT-2027-01-02-2"
FLAT, NONFLAT, UNKNOWN = "FLAT", "NONFLAT", "UNKNOWN"
CHECK_SECONDS = 60.0
FRESH_SECONDS = 180.0
SWING_FAMILIES = ("aroon_1h_4h", "supertrend_4h")
STOP_TIMEOUT = 10.0
READ_ONLY_OPTIONS = "-c default_transaction_read_only=on -c statement_timeout=5000 -c lock_timeout=2000"

supervisors = {}


def enabled(env=None):
    env = os.environ if env is None else env
    return str(env.get("P1_SCAN_RETIREMENT", "1")).strip().lower() not in ("0", "false", "no", "off")


def _as_state(value):
    if isinstance(value, (str, bytes)):
        try:
            value = json.loads(value)
        except Exception:
            return None
    return value if isinstance(value, dict) else None


# ---------------------------------------------------------------- classification (pure)

def classify_whale(db_state, mem_state):
    """WHALE: open_positions list (+ legacy open_position) in DB and memory, persistence must be healthy."""
    mem = mem_state if isinstance(mem_state, dict) else None
    db = _as_state(db_state)
    views = []
    for label, s in (("memory", mem), ("db", db)):
        if s is None:
            views.append((label, None))
            continue
        ops = s.get("open_positions")
        legacy = s.get("open_position")
        if not isinstance(ops, list):
            views.append((label, None))
            continue
        views.append((label, len(ops) + (1 if legacy else 0)))
    if any(n for _, n in views if n):
        return NONFLAT, "otevřená pozice: " + ", ".join(f"{l}={n}" for l, n in views if n)
    missing = [l for l, n in views if n is None]
    if missing:
        return UNKNOWN, "chybí/poškozený stav: " + ",".join(missing)
    if mem.get("persistence") != "postgres" or mem.get("persistence_error"):
        return UNKNOWN, "persistence není zdravá"
    return FLAT, "DB i paměť bez pozic"


def classify_best(db_state, mem_positions, database_configured):
    """BEST (incl. EMA 4h, same positions dict): load_state swallows errors, so DB is re-read."""
    db = _as_state(db_state)
    db_pos = db.get("positions") if db is not None and "positions" in db else None
    mem_ok = isinstance(mem_positions, dict)
    db_ok = isinstance(db_pos, dict)
    if (mem_ok and mem_positions) or (db_ok and db_pos):
        return NONFLAT, f"otevřené pozice: memory={len(mem_positions) if mem_ok else '?'} db={len(db_pos) if db_ok else '?'}"
    if not database_configured:
        return UNKNOWN, "DATABASE_URL chybí"
    if not mem_ok or not db_ok:
        return UNKNOWN, "chybí/poškozený stav: " + ",".join(l for l, ok in (("memory", mem_ok), ("db", db_ok)) if not ok)
    return FLAT, "DB i paměť bez pozic"


def classify_swing(db_states, mem_runtime, families=SWING_FAMILIES):
    """SWING worker serves both families; it may stop only when every family is flat."""
    db_states = db_states if isinstance(db_states, dict) else {}
    mem_runtime = mem_runtime if isinstance(mem_runtime, dict) else {}
    open_, unknown = [], []
    for fam in families:
        s = _as_state(db_states.get(fam))
        pos = s.get("positions") if s is not None else None
        mem = (mem_runtime.get(fam) or {}).get("state") if isinstance(mem_runtime.get(fam), dict) else None
        mem_pos = mem.get("positions") if isinstance(mem, dict) else None
        if (isinstance(pos, dict) and pos) or (isinstance(mem_pos, dict) and mem_pos):
            open_.append(fam)
        elif not isinstance(pos, dict):
            unknown.append(fam)
    if open_:
        return NONFLAT, "otevřené pozice: " + ",".join(open_)
    if unknown:
        return UNKNOWN, "chybí/poškozený stav: " + ",".join(unknown)
    return FLAT, "DB bez pozic (obě rodiny)"


# ---------------------------------------------------------------- read-only DB reads (sync)
# All SQL below is SELECT only, on a connection with default_transaction_read_only=on.

def _connect_ro(url):
    import psycopg
    if not url:
        raise RuntimeError("DATABASE_URL chybí")
    return psycopg.connect(url, connect_timeout=5, options=READ_ONLY_OPTIONS)


def _one(url, sql):
    with _connect_ro(url) as conn:
        return conn.execute(sql).fetchone()


def _all(url, sql):
    with _connect_ro(url) as conn:
        return conn.execute(sql).fetchall()


WHALE_DIGEST = "SELECT md5(state::text) FROM blue_whale_state WHERE id=1"
WHALE_FULL = "SELECT state, md5(state::text) FROM blue_whale_state WHERE id=1"
WHALE_POS = ("SELECT jsonb_build_object('open_positions', state->'open_positions', "
             "'open_position', state->'open_position') FROM blue_whale_state WHERE id=1")
BEST_DIGEST = ("SELECT md5(s.state::text) || ':' || (SELECT count(*) FROM bestof_trades) || ':' || "
               "coalesce((SELECT max(id) FROM bestof_trades), 0) FROM bestof_state s WHERE s.id=1")
BEST_FULL = ("SELECT s.state, md5(s.state::text) || ':' || (SELECT count(*) FROM bestof_trades) || ':' || "
             "coalesce((SELECT max(id) FROM bestof_trades), 0), (SELECT count(*) FROM bestof_trades) "
             "FROM bestof_state s WHERE s.id=1")
BEST_POS = "SELECT jsonb_build_object('positions', state->'positions') FROM bestof_state WHERE id=1"
SWING_DIGEST = "SELECT strategy, md5(state::text) FROM swing_paper_accounts ORDER BY strategy"
SWING_FULL = "SELECT strategy, state, md5(state::text) FROM swing_paper_accounts ORDER BY strategy"
SWING_POS = "SELECT strategy, jsonb_build_object('positions', state->'positions') FROM swing_paper_accounts"


def read_best_db(url, table):
    """Kept for compatibility: fixed identifier only."""
    if table != "bestof_state":
        raise ValueError("neočekávaná tabulka")
    row = _one(url, "SELECT state FROM bestof_state WHERE id=1")
    return row[0] if row else None


class Reads:
    """Read-only DB access of one account; replaceable by fakes in tests."""

    def __init__(self, url_of, digest, full, positions):
        self.url_of, self.digest, self.full, self.positions = url_of, digest, full, positions


def whale_reads(whale):
    url = lambda: getattr(whale, "DATABASE_URL", None)
    def digest():
        row = _one(url(), WHALE_DIGEST)
        return row[0] if row else None
    def full():
        row = _one(url(), WHALE_FULL)
        return (row[0], row[1]) if row else (None, None)
    def positions():
        row = _one(url(), WHALE_POS)
        return row[0] if row else None
    return Reads(url, digest, full, positions)


def best_reads(core):
    url = lambda: getattr(core, "DATABASE_URL", None)
    def digest():
        row = _one(url(), BEST_DIGEST)
        return row[0] if row else None
    def full():
        row = _one(url(), BEST_FULL)
        return (dict(state=row[0], trade_count=int(row[2])), row[1]) if row else (None, None)
    def positions():
        row = _one(url(), BEST_POS)
        return row[0] if row else None
    return Reads(url, digest, full, positions)


def swing_reads(core):
    url = lambda: getattr(core, "DATABASE_URL", None)
    def digest():
        rows = _all(url(), SWING_DIGEST)
        return "|".join(f"{r[0]}={r[1]}" for r in rows) if rows else None
    def full():
        rows = _all(url(), SWING_FULL)
        if not rows:
            return None, None
        return {r[0]: r[1] for r in rows}, "|".join(f"{r[0]}={r[2]}" for r in rows)
    def positions():
        return {r[0]: r[1] for r in _all(url(), SWING_POS)}
    return Reads(url, digest, full, positions)


# ---------------------------------------------------------------- ledger equality + rehydration

def _canon(value):
    return json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))


def _same(a, b):
    try:
        return _canon(a) == _canon(b)
    except Exception:
        return False


WHALE_KEYS = ("balance", "equity", "trades", "seen_signal_ids", "last_scan", "last_signal",
              "trendline_seen_keys", "trendline_last_candle", "signal_journal", "candidate_journal")


def _whale_positions(saved):
    if isinstance(saved.get("open_positions"), list):
        return saved["open_positions"]
    return [saved["open_position"]] if saved.get("open_position") else []


def whale_matches(whale, saved):
    """Memory equals persisted ledger: balance, equity, open positions, persisted history."""
    mem = getattr(whale, "state", None)
    if not isinstance(mem, dict) or not isinstance(saved, dict):
        return False
    if not isinstance(mem.get("trades"), list) or not isinstance(mem.get("open_positions"), list):
        return False
    if mem.get("persistence") != "postgres" or mem.get("persistence_error"):
        return False
    return (_same(mem.get("balance"), saved.get("balance", mem.get("balance")))
            and _same(mem.get("equity"), saved.get("equity", mem.get("equity")))
            and _same(mem["open_positions"], _whale_positions(saved))
            and _same(mem["trades"][-100:], saved.get("trades", mem["trades"][-100:])))


def whale_hydrate(whale, saved):
    """Read-only mirror of app_blue_whale_mirror.init_persistence's load branch (no DDL/INSERT)."""
    fresh = {key: copy.deepcopy(saved[key]) for key in WHALE_KEYS if key in saved}
    positions = copy.deepcopy(_whale_positions(saved))
    fresh.update(open_positions=positions, open_position=positions[0] if positions else None,
                  persistence="postgres", persistence_error=None)  # persisted state just read OK
    whale.state.update(fresh)   # single publication on the event loop


def best_matches(core, full):
    state = full.get("state") if isinstance(full, dict) else None
    if not isinstance(state, dict) or not isinstance(state.get("positions"), dict):
        return False
    history = getattr(core, "trade_history", None)
    if not isinstance(history, list) or len(history) != min(500, int(full.get("trade_count", -1))):
        return False
    try:
        balance_ok = float(getattr(core, "PAPER_BALANCE")) == float(
            state.get("paper_balance", getattr(core, "STARTING_BALANCE", None)))
    except Exception:
        return False
    return balance_ok and _same(getattr(core, "positions", None), state["positions"])


def best_hydrate(core, full):
    core.load_state()   # original loader, SELECT only; it swallows errors -> result is re-validated


def swing_matches(swing_paper, full, families=SWING_FAMILIES):
    runtime = getattr(swing_paper, "runtime", None)
    if not isinstance(full, dict) or not isinstance(runtime, dict):
        return False
    for fam in families:
        r = runtime.get(fam)
        if fam not in full or not isinstance(r, dict) or not _same(r.get("state"), full[fam]):
            return False
    return True


def swing_hydrate(swing_paper, full, families=SWING_FAMILIES):
    for fam in families:
        if fam in full:
            swing_paper.runtime[fam] = dict(state=copy.deepcopy(full[fam]), quotes={}, checks={}, errors={},
                                            persistence="postgres", last_error=None)


# ---------------------------------------------------------------- supervisor

def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


async def _wait_bounded(task, timeout):
    """Wait for task to finish. Our own cancellation propagates (asyncio.wait does not swallow it)."""
    done, _ = await asyncio.wait({task}, timeout=timeout)
    if task in done and not task.cancelled():
        task.exception()  # retrieve, never raise here
    return task in done


def _cancelling(task):
    fn = getattr(task, "cancelling", None)       # Python >= 3.11
    return bool(fn()) if fn is not None else False


class Supervisor:
    def __init__(self, name, start, check, interval=CHECK_SECONDS, clock=time.time,
                 stop_timeout=STOP_TIMEOUT, on_archive=None):
        self.name, self._start, self._check = name, start, check
        self.interval, self.clock, self.stop_timeout = interval, clock, stop_timeout
        self.on_archive = on_archive
        self.worker = None
        self.task = None
        self.status = dict(bot=name, verdict=None, reason="čeká na první kontrolu", checked_at=None,
                           checked_ts=None, archived=False, archived_at=None, worker_running=False,
                           state="STARTING", build=BUILD, mode="PAPER")

    def worker_running(self):
        return self.worker is not None and not self.worker.done()

    async def step(self):
        running = self.worker_running()
        try:
            verdict, reason = await self._check(running)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # unreadable = UNKNOWN, never FLAT
            verdict, reason = UNKNOWN, "kontrola selhala: " + type(exc).__name__
        if verdict not in (FLAT, NONFLAT, UNKNOWN):
            verdict, reason = UNKNOWN, "neplatný verdikt"
        now = self.clock()
        if verdict == FLAT:
            if self.worker_running():
                if not _cancelling(self.worker):
                    self.worker.cancel()
                stopped = await _wait_bounded(self.worker, self.stop_timeout)   # own cancel propagates
                if not stopped:
                    reason += "; worker se nezastavil včas"
            if self.worker_running():
                self.status.update(archived=False, archived_at=None, state="STOPPING")
            else:
                self.worker = None
                if not self.status["archived"]:
                    self.status["archived_at"] = _iso(now)
                self.status.update(archived=True, state="ARCHIVED")
                if self.on_archive is not None:
                    try:
                        self.on_archive()
                    except Exception:
                        pass
        else:
            self.status["archived"] = False
            self.status["archived_at"] = None
            if self.worker_running():
                self.status["state"] = "RUNNING"
            elif verdict == NONFLAT:
                # check() only returns NONFLAT for a stopped worker after validated rehydration.
                self.worker = self._start()
                self.status["state"] = "RUNNING"
            else:
                self.status["state"] = "UNKNOWN_HOLD"   # fail-closed: no writer from unverified memory
        self.status.update(verdict=verdict, reason=reason, checked_at=_iso(now), checked_ts=now,
                           worker_running=self.worker_running())
        return verdict

    async def run(self):
        while True:
            await self.step()
            await asyncio.sleep(self.interval)

    def archived_ok(self):
        """Healthy ARCHIVED = last fresh verdict FLAT, worker stopped, supervisor alive."""
        ts = self.status.get("checked_ts")
        alive = self.task is not None and not self.task.done()
        fresh = ts is not None and 0 <= self.clock() - ts < FRESH_SECONDS
        return bool(self.status.get("archived") and fresh and alive and not self.worker_running())

    def snapshot(self):
        out = {k: v for k, v in self.status.items() if k != "checked_ts"}
        out["archived_ok"] = self.archived_ok()
        out["supervisor_alive"] = self.task is not None and not self.task.done()
        return out

    async def stop(self):
        """Bounded: supervisor first (so it cannot restart the worker), then the worker."""
        for t in (self.task, self.worker):
            if t is not None and not t.done():
                if not _cancelling(t):     # do not interrupt a cleanup already in progress
                    t.cancel()
                if not await _wait_bounded(t, self.stop_timeout):
                    t.cancel()             # bounded: escalate once, then give up waiting
                    await _wait_bounded(t, self.stop_timeout)


def launch(name, start, check, interval=CHECK_SECONDS, on_archive=None):
    """Start worker directly when disabled (rollback), otherwise under a flat-verified supervisor."""
    if not enabled():
        return start()
    sup = supervisors.get(name)
    if sup is not None and sup.task is not None and not sup.task.done():
        return None
    sup = Supervisor(name, start, check, interval, on_archive=on_archive)
    supervisors[name] = sup
    sup.task = asyncio.create_task(sup.run())
    return None


def archived_ok(name):
    sup = supervisors.get(name)
    return bool(sup and sup.archived_ok())


def snapshot():
    return dict(build=BUILD, enabled=enabled(), mode="PAPER",
                bots={name: sup.snapshot() for name, sup in supervisors.items()})


async def shutdown():
    for sup in list(supervisors.values()):
        await sup.stop()


# ---------------------------------------------------------------- checks bound to live modules

def make_check(reads, classify_full, classify_positions, matches, hydrate, hydrate_in_thread=False):
    """Generic check(running).

    running: cheap positions projection; the live worker owns memory, so no rehydration.
    stopped: md5 digest; on first check / digest change read the full state, rehydrate memory
             if it differs, re-validate; anything unverified -> UNKNOWN.
    DB reads run in a thread; comparison and in-memory publication run on the event loop
    (atomic w.r.t. other coroutines). BEST's original loader does DB I/O, so it runs in a thread
    and its result is re-validated on the loop.
    """
    cache = {"digest": None, "verdict": None}

    def _unknown(reason):
        cache.update(digest=None, verdict=None)
        return UNKNOWN, reason

    async def check(running=False):
        if not reads.url_of():
            return _unknown("DATABASE_URL chybí")
        if running:
            cache.update(digest=None, verdict=None)
            return classify_positions(await asyncio.to_thread(reads.positions))
        digest = await asyncio.to_thread(reads.digest)
        if digest is None:
            return _unknown("chybí persistovaný stav")
        if digest == cache["digest"] and cache["verdict"] is not None:
            return cache["verdict"]
        full, digest = await asyncio.to_thread(reads.full)
        if full is None:
            return _unknown("chybí persistovaný stav")
        if not matches(full):
            if hydrate_in_thread:
                await asyncio.to_thread(hydrate, full)
            else:
                hydrate(full)
            if not matches(full):
                return _unknown("paměť ≠ persistovaný účetní stav (rehydratace selhala)")
        verdict = classify_full(full)
        if verdict[0] == UNKNOWN:
            return _unknown(verdict[1])
        cache.update(digest=digest, verdict=verdict)
        return verdict

    check.cache = cache
    return check


def whale_check(whale, reads=None):
    return make_check(reads or whale_reads(whale),
                      lambda full: classify_whale(full, whale.state),
                      lambda pos: classify_whale(pos, whale.state),
                      lambda full: whale_matches(whale, full),
                      lambda full: whale_hydrate(whale, full))


def best_check(core, reads=None):
    return make_check(reads or best_reads(core),
                      lambda full: classify_best(full.get("state"), getattr(core, "positions", None), True),
                      lambda pos: classify_best(pos, getattr(core, "positions", None), True),
                      lambda full: best_matches(core, full),
                      lambda full: best_hydrate(core, full), hydrate_in_thread=True)


def swing_check(core, swing_paper, reads=None):
    return make_check(reads or swing_reads(core),
                      lambda full: classify_swing(full, getattr(swing_paper, "runtime", None)),
                      lambda pos: classify_swing(pos, getattr(swing_paper, "runtime", None)),
                      lambda full: swing_matches(swing_paper, full),
                      lambda full: swing_hydrate(swing_paper, full))


def whale_mark_archived(whale):
    """Display only (not persisted by _persistent_payload): never show an archive as running."""
    def mark():
        whale.state["status"] = "archived"
        whale.state["entry_status"] = "Archivováno (P1): sken ukončen, účet bez pozic, historie zachována"
    return mark
