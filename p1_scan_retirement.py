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
  read only at first check, when the digest changes, or when memory no longer equals the cached
  validated state (R2 MINOR cost; R3 MAJOR C: an unchanged digest never vouches for other memory).
- R3 BLOCKER A (Dot #145 8307447020): only a STOPPED-path check (full read, schema validation,
  rehydration, equality) can authorise a start (start_ok). A NONFLAT from the running-worker
  projection never starts a writer. If the worker task identity/liveness changed while the check
  was awaiting, the verdict is discarded and a fresh stopped full check runs before any start.
- R3 BLOCKER B: before anything is published to memory the persisted state must pass a complete
  schema check (all persisted keys, finite balance/equity, typed positions/ledger, consistent
  legacy open_position, both SWING accounts complete). Malformed -> UNKNOWN, nothing published,
  no writer, no ARCHIVED.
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

BUILD = "P1-SCAN-RETIREMENT-2027-01-02-3"
import math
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

def _legacy_consistent(ops, legacy):
    """app_blue_whale_mirror._sync_legacy_open_position: open_position == open_positions[0] or None."""
    return _same(legacy, ops[0] if ops else None)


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
        if not isinstance(ops, list) or not _legacy_consistent(ops, legacy):
            views.append((label, None))     # R3 B(ii): inconsistent legacy is malformed, not a count
            continue
        views.append((label, len(ops)))
    if any(n for _, n in views if n):
        if any(n is None for _, n in views):
            return UNKNOWN, "otevřená pozice, ale druhý stav chybí/poškozený: " + ",".join(
                l for l, n in views if n is None)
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
# R3 MAJOR C: BEST identity = state digest + content digest of the whole trade ledger (not count/max id).
BEST_TRADES_MD5 = "(SELECT md5(coalesce(string_agg(t::text, ',' ORDER BY t.id), '')) FROM bestof_trades t)"
BEST_DIGEST = "SELECT md5(s.state::text) || ':' || " + BEST_TRADES_MD5 + " FROM bestof_state s WHERE s.id=1"
BEST_FULL = "SELECT s.state, md5(s.state::text) || ':' || " + BEST_TRADES_MD5 + " FROM bestof_state s WHERE s.id=1"
# exactly the history query of app_bestof_core.load_state (same columns, order, limit)
BEST_HISTORY = ("SELECT symbol, side, setup, entry_market, entry_price, exit_market, exit_price, qty, gross_pnl, "
                "slippage, fees, pnl, reason, opened_at, closed_at FROM bestof_trades ORDER BY id DESC LIMIT 500")
BEST_HISTORY_KEYS = ("symbol", "side", "setup", "entry_market", "entry_price", "exit_market", "exit_price", "qty",
                     "gross_pnl", "slippage", "fees", "pnl", "reason", "opened_at", "closed_at")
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
        with _connect_ro(url()) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")   # one consistent snapshot
            row = conn.execute(BEST_FULL).fetchone()
            if not row:
                return None, None
            rows = conn.execute(BEST_HISTORY).fetchall()
        return dict(state=row[0], history=[best_history_row(r) for r in rows]), row[1]
    def positions():
        row = _one(url(), BEST_POS)
        return row[0] if row else None
    return Reads(url, digest, full, positions)


def best_history_row(r):
    """Same dict as app_bestof_core.load_state builds for trade_history."""
    out = dict(zip(BEST_HISTORY_KEYS, r))
    for k in ("opened_at", "closed_at"):
        out[k] = out[k].isoformat() if out[k] else None
    return out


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


WHALE_KEYS = ("balance", "equity", "open_positions", "open_position", "trades", "seen_signal_ids", "last_scan",
              "last_signal", "trendline_seen_keys", "trendline_last_candle", "signal_journal", "candidate_journal")
WHALE_LIST_KEYS = ("trades", "seen_signal_ids", "trendline_seen_keys", "signal_journal", "candidate_journal")
SWING_KEYS = ("balance", "positions", "seen", "cooldown", "trades", "count", "wins", "peak", "max_drawdown_pct",
              "equity", "activated_at", "last_cycle_at")
BEST_KEYS = ("paper_balance", "positions", "last_entry_candle", "cooldown_until")


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _position_ok(p, symbol_key="symbol"):
    return (isinstance(p, dict) and isinstance(p.get(symbol_key), str) and p.get(symbol_key)
            and p.get("side", p.get("direction")) in ("LONG", "SHORT")
            and all(_finite(p.get(k)) for k in ("entry", "qty") if k in p))


# ---- R3 BLOCKER B: complete schema validation before any publication (returns error text or None)

def validate_whale(saved):
    if not isinstance(saved, dict):
        return "stav není objekt"
    missing = [k for k in WHALE_KEYS if k not in saved]
    if missing:
        return "chybí klíče: " + ",".join(missing)
    if not (_finite(saved["balance"]) and _finite(saved["equity"])):
        return "balance/equity není konečné číslo"
    ops = saved["open_positions"]
    if not isinstance(ops, list) or not all(_position_ok(p) for p in ops):
        return "open_positions není seznam platných pozic"
    if not _legacy_consistent(ops, saved["open_position"]):
        return "open_position (legacy) nesouhlasí s open_positions"
    bad = [k for k in WHALE_LIST_KEYS if not isinstance(saved[k], list)]
    if bad:
        return "nejsou seznamy: " + ",".join(bad)
    if not all(isinstance(t, dict) for t in saved["trades"]):
        return "trades obsahuje neplatný záznam"
    return None


def validate_best(full):
    state = full.get("state") if isinstance(full, dict) else None
    if not isinstance(state, dict):
        return "stav není objekt"
    missing = [k for k in BEST_KEYS if k not in state]
    if missing:
        return "chybí klíče: " + ",".join(missing)
    if not _finite(state["paper_balance"]):
        return "paper_balance není konečné číslo"
    pos = state["positions"]
    if not isinstance(pos, dict) or not all(isinstance(k, str) and isinstance(v, dict) for k, v in pos.items()):
        return "positions není mapa pozic"
    if not isinstance(state["last_entry_candle"], dict) or not isinstance(state["cooldown_until"], dict):
        return "last_entry_candle/cooldown_until nejsou mapy"
    hist = full.get("history")
    if not isinstance(hist, list) or not all(isinstance(t, dict) and set(t) == set(BEST_HISTORY_KEYS) for t in hist):
        return "historie obchodů nenačtena/neplatná"
    return None


def _swing_ms(v):
    """Epoch milliseconds as written by swing_paper (int(time.time()*1000) / candle close+1)."""
    if type(v) is not int or v < 0:
        return False
    try:
        datetime.fromtimestamp(v / 1000, timezone.utc)
        return True
    except (ValueError, OverflowError, OSError):
        return False


def _swing_iso(v):
    """Canonical UTC ISO string exactly as swing_paper.iso() writes it."""
    if not isinstance(v, str):
        return False
    try:
        d = datetime.fromisoformat(v)
        return d.tzinfo is not None and d.utcoffset() == timezone.utc.utcoffset(d) and d.isoformat() == v
    except (ValueError, OverflowError, OSError):
        return False


def _swing_pos_ok(sym, p):
    """A position exactly as swing_paper.advance creates it (direction +-1, side LONG/SHORT)."""
    return (isinstance(sym, str) and bool(sym) and isinstance(p, dict) and p.get("symbol") == sym
            and type(p.get("direction")) is int and p["direction"] in (-1, 1)
            and p.get("side") == ("LONG" if p["direction"] == 1 else "SHORT")
            and isinstance(p.get("id"), str) and bool(p["id"])
            and isinstance(p.get("setup"), str) and bool(p["setup"])
            and all(_finite(p.get(k)) and p[k] > 0
                    for k in ("entry_price", "qty", "stop_loss", "initial_stop", "risk_usdt", "best_close"))
            and all(_swing_ms(p.get(k)) for k in ("entry_ms", "last_trail_candle", "signal_candle"))
            and _swing_iso(p.get("opened_at")))


def _swing_int_map(m):
    return isinstance(m, dict) and all(isinstance(k, str) and k and _swing_ms(v) for k, v in m.items())


def validate_swing(full, families=SWING_FAMILIES):
    if not isinstance(full, dict):
        return "stav není objekt"
    for fam in families:
        s = full.get(fam)
        if not isinstance(s, dict):
            return f"{fam}: účet chybí"
        missing = [k for k in SWING_KEYS if k not in s]
        if missing:
            return f"{fam}: chybí klíče: " + ",".join(missing)
        if not all(_finite(s[k]) for k in ("balance", "equity", "peak", "max_drawdown_pct")):
            return f"{fam}: balance/equity/peak/drawdown není konečné číslo"
        if not (isinstance(s["count"], int) and isinstance(s["wins"], int)):
            return f"{fam}: count/wins nejsou celá čísla"
        if not isinstance(s["positions"], dict) or not all(
                _swing_pos_ok(sym, p) for sym, p in s["positions"].items()):
            return f"{fam}: positions není mapa platných pozic"
        if not (isinstance(s["trades"], list) and isinstance(s["seen"], dict) and isinstance(s["cooldown"], dict)):
            return f"{fam}: trades/seen/cooldown mají špatný typ"
        if not (_swing_int_map(s["seen"]) and _swing_int_map(s["cooldown"])):
            return f"{fam}: seen/cooldown nemají platné ms hodnoty"
        if not (s["last_cycle_at"] is None or _swing_iso(s["last_cycle_at"])):
            return f"{fam}: last_cycle_at není kanonický UTC ISO čas"
        if not (s["activated_at"] is None or _swing_ms(s["activated_at"])):
            return f"{fam}: activated_at není ms čas"
        if not s["peak"] > 0:
            return f"{fam}: peak není kladný"
    return None


# ---- equality (R3 MAJOR C: every persisted key, full content) + read-only rehydration

def whale_payload(mem):
    """Exactly app_blue_whale_mirror._persistent_payload computed from a state dict (no I/O)."""
    return {
        "balance": mem["balance"], "equity": mem["equity"], "open_positions": mem["open_positions"],
        "open_position": mem["open_position"], "trades": mem["trades"][-100:],
        "seen_signal_ids": mem["seen_signal_ids"][-200:], "last_scan": mem["last_scan"],
        "last_signal": mem["last_signal"], "trendline_seen_keys": mem.get("trendline_seen_keys", []),
        "trendline_last_candle": mem.get("trendline_last_candle"),
        "signal_journal": mem.get("signal_journal", [])[-500:],
        "candidate_journal": mem.get("candidate_journal", [])[-1000:],
    }


def whale_matches(whale, saved):
    """What the next save_state would persist from memory == the persisted state, key by key."""
    mem = getattr(whale, "state", None)
    if not isinstance(mem, dict) or not isinstance(saved, dict):
        return False
    if mem.get("persistence") != "postgres" or mem.get("persistence_error"):
        return False
    try:
        return _same(whale_payload(mem), {k: saved.get(k) for k in WHALE_KEYS})
    except Exception:
        return False


def whale_hydrate(whale, saved):
    """Read-only mirror of init_persistence's load branch; only for a validated state."""
    fresh = {key: copy.deepcopy(saved[key]) for key in WHALE_KEYS}
    fresh.update(persistence="postgres", persistence_error=None)  # persisted state just read OK
    whale.state.update(fresh)   # single publication on the event loop


def best_matches(core, full):
    state = full.get("state") if isinstance(full, dict) else None
    if not isinstance(state, dict):
        return False
    try:
        return (float(getattr(core, "PAPER_BALANCE")) == float(state["paper_balance"])
                and _same(getattr(core, "positions", None), state["positions"])
                and _same(getattr(core, "last_entry_candle", None), state["last_entry_candle"])
                and _same(getattr(core, "cooldown_until", None), state["cooldown_until"])
                and _same(getattr(core, "trade_history", None), full["history"]))
    except Exception:
        return False


def best_hydrate(core, full):
    """Replaces core.load_state (which swallows errors); values come from one validated snapshot."""
    state = full["state"]
    core.PAPER_BALANCE = float(state["paper_balance"])
    core.positions = copy.deepcopy(state["positions"])
    core.last_entry_candle = copy.deepcopy(state["last_entry_candle"])
    core.cooldown_until = copy.deepcopy(state["cooldown_until"])
    core.trade_history = copy.deepcopy(full["history"])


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

    async def _run_check(self, running):
        try:
            result = await self._check(running)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # unreadable = UNKNOWN, never FLAT
            return UNKNOWN, "kontrola selhala: " + type(exc).__name__, False
        if not (isinstance(result, tuple) and len(result) == 3 and result[0] in (FLAT, NONFLAT, UNKNOWN)):
            return UNKNOWN, "neplatný verdikt", False
        verdict, reason, start_ok = result
        return verdict, reason, bool(start_ok) and verdict == NONFLAT and not running

    async def step(self):
        worker, running = self.worker, self.worker_running()
        verdict, reason, start_ok = await self._run_check(running)
        if self.worker is not worker or self.worker_running() != running:
            # R3 BLOCKER A: task identity/liveness changed while the check was awaiting.
            # The verdict describes a different situation -> discard it; a stopped worker gets a
            # fresh full (stopped-path) check before anything may start.
            reason_changed = "worker změnil stav během kontroly"
            worker, running = self.worker, self.worker_running()
            if running:
                verdict, reason, start_ok = UNKNOWN, reason_changed, False
            else:
                verdict, reason, start_ok = await self._run_check(False)
                if self.worker is not worker or self.worker_running():
                    verdict, reason, start_ok = UNKNOWN, reason_changed, False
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
            elif verdict == NONFLAT and start_ok:
                # Only a stopped-path check (validated full state, rehydrated, equal) authorises a
                # writer; no await between that check's last validation and this start.
                self.worker = self._start()
                self.status["state"] = "RUNNING"
            else:
                self.status["state"] = "UNKNOWN_HOLD"   # fail-closed: no writer from unverified memory
                if verdict == NONFLAT:
                    verdict, reason = UNKNOWN, reason + "; start neověřen (čeká na úplnou kontrolu)"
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

def make_check(reads, classify_full, classify_positions, matches, hydrate, validate):
    """Generic check(running) -> (verdict, reason, start_ok).

    running: cheap positions projection; the live worker owns memory, so no rehydration and
             start_ok is always False (R3 BLOCKER A: a projection never authorises a writer).
    stopped: md5 digest; a cached verdict is reused only if memory still equals the cached
             validated full state (R3 MAJOR C). Otherwise read the full state, validate its schema
             (R3 BLOCKER B; malformed -> UNKNOWN, nothing published), rehydrate memory if it differs,
             re-validate equality; anything unverified -> UNKNOWN. start_ok only for NONFLAT here.
    DB reads run in a thread; validation, comparison and in-memory publication run on the event
    loop without awaiting in between (atomic w.r.t. other coroutines).
    """
    cache = {"digest": None, "verdict": None, "full": None}

    def _unknown(reason):
        cache.update(digest=None, verdict=None, full=None)
        return UNKNOWN, reason, False

    def _out(verdict):
        return verdict[0], verdict[1], verdict[0] == NONFLAT

    async def check(running=False):
        try:
            return await _check(running)
        except asyncio.CancelledError:
            raise
        except Exception as exc:   # unreadable = UNKNOWN; cache dropped so the next check re-reads fully
            return _unknown("kontrola selhala: " + type(exc).__name__)

    async def _check(running):
        if not reads.url_of():
            return _unknown("DATABASE_URL chybí")
        if running:
            cache.update(digest=None, verdict=None, full=None)
            v, reason = classify_positions(await asyncio.to_thread(reads.positions))
            return v, reason, False
        digest = await asyncio.to_thread(reads.digest)
        if digest is None:
            return _unknown("chybí persistovaný stav")
        if digest == cache["digest"] and cache["verdict"] is not None and matches(cache["full"]):
            return _out(cache["verdict"])
        full, digest = await asyncio.to_thread(reads.full)
        if full is None:
            return _unknown("chybí persistovaný stav")
        error = validate(full)
        if error:
            return _unknown("neplatný persistovaný stav: " + error)
        if not matches(full):
            hydrate(full)
            if not matches(full):
                return _unknown("paměť ≠ persistovaný účetní stav (rehydratace selhala)")
        verdict = classify_full(full)
        if verdict[0] == UNKNOWN:
            return _unknown(verdict[1])
        cache.update(digest=digest, verdict=verdict, full=full)
        return _out(verdict)

    check.cache = cache
    return check


def whale_check(whale, reads=None):
    return make_check(reads or whale_reads(whale),
                      lambda full: classify_whale(full, whale.state),
                      lambda pos: classify_whale(pos, whale.state),
                      lambda full: whale_matches(whale, full),
                      lambda full: whale_hydrate(whale, full), validate_whale)


def best_check(core, reads=None):
    return make_check(reads or best_reads(core),
                      lambda full: classify_best(full.get("state"), getattr(core, "positions", None), True),
                      lambda pos: classify_best(pos, getattr(core, "positions", None), True),
                      lambda full: best_matches(core, full),
                      lambda full: best_hydrate(core, full), validate_best)


def swing_check(core, swing_paper, reads=None):
    return make_check(reads or swing_reads(core),
                      lambda full: classify_swing(full, getattr(swing_paper, "runtime", None)),
                      lambda pos: classify_swing(pos, getattr(swing_paper, "runtime", None)),
                      lambda full: swing_matches(swing_paper, full),
                      lambda full: swing_hydrate(swing_paper, full), validate_swing)


def status_overlay(name, data):
    """R3 MINOR: display status derived on every request from the live supervisor (never a stale
    flag left by a callback). Archived only while archived_ok(); a stopped worker that is not a
    verified archive is shown as held, with the supervisor's reason."""
    out = dict(data)
    sup = supervisors.get(name)
    if sup is None:
        return out
    snap = sup.snapshot()
    out["p1"] = snap
    out["archived"] = snap["archived_ok"]
    if snap["archived_ok"]:
        out["status"] = "archived"
        out["entry_status"] = "Archivováno (P1): sken ukončen, účet bez pozic, historie zachována"
    elif not snap["worker_running"]:
        out["status"] = "p1_" + str(snap.get("state", "unknown")).lower()
        out["entry_status"] = "P1: worker zastaven, archiv neověřen — " + str(snap.get("reason"))
    return out
