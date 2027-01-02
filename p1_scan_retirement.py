"""P1 retirement of four paused PAPER market scans (owner 2027-01-02, #145 8301610275).

Scope: WHALE (blue whale mirror incl. trendline), BEST (BEST-OF incl. EMA 4h) and the
SWING worker (AROON 1h/4h + SUPERTREND 4h). All four are already owner-paused (no entries
since 2026-11-06); this module only stops their own market polling once the account is
verified fresh-flat.

Invariants (PAPER only):
- No DB delete, no schema change, no history/ledger change; DB reads here are read-only.
- FLAT only when BOTH the persisted DB state (fresh read) and the in-memory state are
  well-formed and empty. Missing/malformed/unreadable/stale = UNKNOWN, never FLAT.
- NONFLAT or UNKNOWN -> the original worker keeps running (exit drain with existing
  SL/TP/trailing; entries stay blocked by the existing pause guards).
- FLAT -> the worker is stopped; status is an explicit ARCHIVED record, not a fake heartbeat.
  ARCHIVED counts as healthy only while the supervisor is alive and its check is fresh.
- Shared code (bestof core http_client/get_klines/get_live_price, swing_paper.connect,
  read endpoints, journals already persisted) is untouched.
- Rollback: env P1_SCAN_RETIREMENT=0 restores the previous behaviour (workers always run).
"""
import asyncio
import json
import os
import time
from datetime import datetime, timezone

BUILD = "P1-SCAN-RETIREMENT-2027-01-02-1"
FLAT, NONFLAT, UNKNOWN = "FLAT", "NONFLAT", "UNKNOWN"
CHECK_SECONDS = 60.0
FRESH_SECONDS = 180.0
SWING_FAMILIES = ("aroon_1h_4h", "supertrend_4h")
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

def _connect_ro(url):
    import psycopg
    if not url:
        raise RuntimeError("DATABASE_URL chybí")
    return psycopg.connect(url, connect_timeout=5, options=READ_ONLY_OPTIONS)


def read_whale_db(url):
    with _connect_ro(url) as conn:
        row = conn.execute("SELECT state FROM blue_whale_state WHERE id=1").fetchone()
    return row[0] if row else None


def read_best_db(url, table):
    if table != "bestof_state":  # fixed identifier, never interpolate anything else
        raise ValueError("neočekávaná tabulka")
    with _connect_ro(url) as conn:
        row = conn.execute("SELECT state FROM bestof_state WHERE id=1").fetchone()
    return row[0] if row else None


def read_swing_db(url):
    with _connect_ro(url) as conn:
        rows = conn.execute("SELECT strategy, state FROM swing_paper_accounts").fetchall()
    return {r[0]: r[1] for r in rows}


# ---------------------------------------------------------------- supervisor

def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


class Supervisor:
    def __init__(self, name, start, check, interval=CHECK_SECONDS, clock=time.time):
        self.name, self._start, self._check = name, start, check
        self.interval, self.clock = interval, clock
        self.worker = None
        self.task = None
        self.status = dict(bot=name, verdict=None, reason="čeká na první kontrolu", checked_at=None,
                           checked_ts=None, archived=False, archived_at=None, worker_running=False,
                           build=BUILD, mode="PAPER")

    def worker_running(self):
        return self.worker is not None and not self.worker.done()

    async def step(self):
        try:
            verdict, reason = await self._check()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # unreadable = UNKNOWN, never FLAT
            verdict, reason = UNKNOWN, "kontrola selhala: " + type(exc).__name__
        if verdict not in (FLAT, NONFLAT, UNKNOWN):
            verdict, reason = UNKNOWN, "neplatný verdikt"
        now = self.clock()
        if verdict == FLAT:
            if self.worker_running():
                self.worker.cancel()
                try:
                    await self.worker
                except asyncio.CancelledError:
                    pass
                except Exception:
                    pass
            self.worker = None
            if not self.status["archived"]:
                self.status["archived_at"] = _iso(now)
            self.status["archived"] = True
        else:
            self.status["archived"] = False
            self.status["archived_at"] = None
            if not self.worker_running():
                self.worker = self._start()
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
        for t in (self.task, self.worker):
            if t is not None and not t.done():
                t.cancel()
                try:
                    await t
                except (asyncio.CancelledError, Exception):
                    pass


def launch(name, start, check, interval=CHECK_SECONDS):
    """Start worker directly when disabled (rollback), otherwise under a flat-verified supervisor."""
    if not enabled():
        return start()
    sup = supervisors.get(name)
    if sup is not None and sup.task is not None and not sup.task.done():
        return None
    sup = Supervisor(name, start, check, interval)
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

def whale_check(whale):
    async def check():
        db = await asyncio.to_thread(read_whale_db, getattr(whale, "DATABASE_URL", None))
        return classify_whale(db, whale.state)
    return check


def best_check(core):
    async def check():
        url = getattr(core, "DATABASE_URL", None)
        db = await asyncio.to_thread(read_best_db, url, getattr(core, "STATE_TABLE", None)) if url else None
        return classify_best(db, getattr(core, "positions", None), bool(url))
    return check


def swing_check(core, swing_paper):
    async def check():
        db = await asyncio.to_thread(read_swing_db, getattr(core, "DATABASE_URL", None))
        return classify_swing(db, getattr(swing_paper, "runtime", None))
    return check
