"""Per-worker DB write freshness for PAPER operational checks (read-only, issue #103).

Root causes found in code (v8-fly-layer-test):
  * "LIQUIDITY-MONITOR unverified": there is no separate LIQUIDITY-MONITOR worker.
    liquidity_monitor.snapshot() only re-shapes liquidity_local.snapshot() and
    install() calls liquidity_local.install(..., local_only=True). Its health is
    LIQUIDITY-LOCAL's health; reporting it as an independent check can never be
    verified. It is reported here as ALIAS_OF_LIQUIDITY-LOCAL.
  * "DB freshness unverified": HTTP 200 and the endpoint `persistence` flag never
    prove a DB write (evidence_gates.py). The proof is the timestamp the worker
    itself stored in Postgres:
      LH-WHALE         lh_whale_state.state->>'last_cycle_at'   (UPDATE every ~5 s cycle)
      LIQUIDITY-LOCAL  liquidity_v2_state.state->>'last_cycle_at' (UPDATE every ~5 s cycle)
      WHALE            blue_whale_state.updated_at                (save_state() every ~10 s loop;
                       save errors are swallowed, so updated_at is the only proof)

Policy (fail-safe): missing row / NULL / unparseable / naive / future timestamp,
query failure or a truncated result => UNKNOWN, never HEALTHY. Ages are measured
against the DB clock (now() in the same query), not the checker's clock.

Scope: operational checks only. XRP research/backtest results are not inputs or
outputs of this module (keys are rejected by build_ops_report).
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone

_TS = "'YYYY-MM-DD\"T\"HH24:MI:SS.US\"+00:00\"'"

# One read-only statement; every value is returned as text and parsed here.
FRESHNESS_SQL = f"""
SELECT 'LH-WHALE' AS worker, (SELECT state->>'last_cycle_at' FROM lh_whale_state WHERE id = 1) AS ts,
       to_char(now() AT TIME ZONE 'UTC', {_TS}) AS db_now
UNION ALL
SELECT 'LIQUIDITY-LOCAL', (SELECT state->>'last_cycle_at' FROM liquidity_v2_state WHERE id = 1),
       to_char(now() AT TIME ZONE 'UTC', {_TS})
UNION ALL
SELECT 'WHALE', (SELECT to_char(updated_at AT TIME ZONE 'UTC', {_TS}) FROM blue_whale_state WHERE id = 1),
       to_char(now() AT TIME ZONE 'UTC', {_TS})
""".strip()

# Max DB write age per worker (cycle period x ~6, covers transient Binance hiccups).
MAX_AGE_S = {"LH-WHALE": 60.0, "LIQUIDITY-LOCAL": 60.0, "WHALE": 120.0}
ALIASES = {"LIQUIDITY-MONITOR": "LIQUIDITY-LOCAL"}
RESEARCH_KEYS = re.compile(r"backtest|hypothes|strategy_registry|oos|sharpe|bss", re.I)

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|upsert|alter|drop|create|truncate|grant|revoke|copy|vacuum|"
    r"call|do|lock|refresh|reindex|cluster|comment|set|reset|begin|commit|rollback)\b", re.I)


def assert_read_only_sql(sql: str) -> str:
    """Guard: a single SELECT/WITH statement without write/DDL/session keywords."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("empty SQL")
    body = sql.strip().rstrip(";").strip()
    if ";" in body:
        raise ValueError("multiple statements are not allowed")
    if not re.match(r"(?is)^(select|with)\b", body):
        raise ValueError("only SELECT/WITH is allowed")
    stripped = re.sub(r"'(?:[^']|'')*'", "''", body)  # ignore string literals
    m = _FORBIDDEN.search(stripped)
    if m:
        raise ValueError(f"forbidden keyword in read-only check: {m.group(0)}")
    return body


def with_retries(fn, attempts: int = 3, base_delay_s: float = 2.0, sleep=time.sleep):
    """Bounded retries with exponential backoff. Returns (result, error, tries).

    Never raises; after the last failure result is None and error is the repr.
    """
    if attempts < 1 or attempts > 5:
        raise ValueError("attempts must be 1..5")
    err = None
    for i in range(attempts):
        try:
            return fn(), None, i + 1
        except Exception as exc:  # noqa: BLE001 - classified as UNKNOWN by caller
            err = f"{type(exc).__name__}: {exc}"
            if i + 1 < attempts:
                sleep(base_delay_s * (2 ** i))
    return None, err, attempts


def collect_pages(fetch_page, max_pages: int = 20):
    """Bounded pagination. fetch_page(cursor) -> (items, next_cursor or None).

    Returns (items, complete). complete=False when the page cap was hit or a
    cursor repeated; callers must treat an incomplete window as UNKNOWN.
    """
    items, cursor, seen = [], None, set()
    for _ in range(max_pages):
        page, nxt = fetch_page(cursor)
        items.extend(page or [])
        if not nxt:
            return items, True
        if nxt in seen:
            return items, False
        seen.add(nxt)
        cursor = nxt
    return items, False


def _parse(ts):
    if not isinstance(ts, str) or not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc)


def classify_rows(rows, query_error=None) -> dict:
    """rows: iterable of dicts {worker, ts, db_now} from FRESHNESS_SQL."""
    out = {w: {"worker": w, "db_write": "UNKNOWN", "reason": "row_missing"} for w in MAX_AGE_S}
    if query_error is not None or rows is None:
        for r in out.values():
            r["reason"] = "query_failed" if query_error else "no_result"
            if query_error:
                r["error"] = str(query_error)[:200]
        return out
    for row in rows:
        if not isinstance(row, dict) or row.get("worker") not in MAX_AGE_S:
            continue
        w = row["worker"]
        r = out[w]
        if r["reason"] != "row_missing":
            r.update(db_write="UNKNOWN", reason="duplicate_row")
            continue
        now, ts = _parse(row.get("db_now")), _parse(row.get("ts"))
        if now is None:
            r.update(reason="db_now_unparseable")
        elif row.get("ts") in (None, ""):
            r.update(reason="no_timestamp_stored")
        elif ts is None:
            r.update(reason="timestamp_unparseable_or_naive")
        else:
            age = (now - ts).total_seconds()
            r["age_s"] = round(age, 1)
            r["last_write_at"] = ts.isoformat()
            if age < -5:
                r.update(reason="future_timestamp")
            else:
                ok = age <= MAX_AGE_S[w]
                r.update(db_write="FRESH" if ok else "STALE",
                         reason="ok" if ok else f"older_than_{int(MAX_AGE_S[w])}s")
    return out


def combine(endpoint_rows, db_rows) -> list:
    """Merge evidence_gates worker rows with DB freshness; HEALTHY needs both layers.

    endpoint name LIQUIDITY (from /combined/health 'liquidity_monitor') maps to
    LIQUIDITY-LOCAL; LIQUIDITY-MONITOR is emitted as an alias, never separately.
    """
    name_map = {"LIQUIDITY": "LIQUIDITY-LOCAL"}
    ep = {name_map.get(r.get("worker"), r.get("worker")): r for r in (endpoint_rows or [])}
    result = []
    for w in MAX_AGE_S:
        e, d = ep.get(w), db_rows.get(w, {"db_write": "UNKNOWN", "reason": "row_missing"})
        execution = (e or {}).get("execution", "UNKNOWN")
        paused = (e or {}).get("pause") == "PAUSED_BY_CONFIG"
        archived = (e or {}).get("lifecycle") == "ARCHIVED"
        if execution == "OK" and d["db_write"] == "FRESH" and not (e or {}).get("alarms"):
            # ARCHIVED = explicit status from the worker; entries off, heartbeat still proven (it may
            # still manage an open position, so staleness of an archived worker stays an ALARM).
            verdict = "ARCHIVED" if archived else "HEALTHY"
        elif execution == "STALE" or d["db_write"] == "STALE" or (e or {}).get("alarms"):
            verdict = "ALARM"
        else:
            verdict = "UNKNOWN"
        result.append({"worker": w, "verdict": verdict, "execution": execution,
                       "db_write": d["db_write"], "db_reason": d.get("reason"),
                       "db_age_s": d.get("age_s"), "paused_new_entries": paused, "archived": archived})
    for alias, target in ALIASES.items():
        t = next(r for r in result if r["worker"] == target)
        result.append({"worker": alias, "verdict": t["verdict"], "alias_of": target,
                       "note": "no separate worker; liquidity_monitor.snapshot() wraps liquidity_local"})
    return result


RESERVED_KEYS = frozenset({"scope", "overall", "workers"})


def build_ops_report(endpoint_rows, db_rows, extra=None) -> dict:
    extra = dict(extra or {})
    bad = sorted(k for k in extra if RESEARCH_KEYS.search(k))
    if bad:
        raise ValueError(f"research keys do not belong in the ops report: {bad}")
    clash = sorted(k for k in extra if k in RESERVED_KEYS)
    if clash:
        # extra must never override computed verdicts (e.g. overall=HEALTHY over a real UNKNOWN)
        raise ValueError(f"extra may not override computed report keys: {clash}")
    workers = combine(endpoint_rows, db_rows)
    verdicts = {r["verdict"] for r in workers}
    # ARCHIVED is a planned, verified state: it does not lower the overall verdict.
    overall = "ALARM" if "ALARM" in verdicts else ("UNKNOWN" if "UNKNOWN" in verdicts else "HEALTHY")
    return {**extra, "scope": "operational", "overall": overall, "workers": workers}
