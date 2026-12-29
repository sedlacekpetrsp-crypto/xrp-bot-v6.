"""Read-only market observer. No orders, positions, changes to V3/V4 or synthetic fills.

Dot #195 R1 fixes (Claude, PAPER):
1. Shared durable Binance cooldown: fail-closed sync from DB before the first request of a
   window, immediate shielded persist on 418/429 (also on cancellation/shutdown).
2. Explicit coverage: comparable/new/missing/stale counts; NO_COMPARABLE / PARTIAL instead of a
   false OBSERVED; every window outcome (also UNKNOWN with reason) is persisted when the DB is
   reachable. A window absent from magma_paper_windows is a documented gap, never backfilled.
3. Provenance: per-symbol [lastPrice, closeTime - seen, lastId], sha256 of the raw ticker and
   kline bodies, the closed bars used for watch and per-candidate received time / error.
   symbolStatus is NOT requested -> eligibility is marked unverified; closeTime is the end of the
   rolling 24h interval, not the last trade time -> recency is a filter, not proof of freshness.
"""
import asyncio
import hashlib
import json
import os
import time

import httpx

from research import spot_led_forward as feed
from research import spot_led_forward_v3 as v3
from research.magma_scan import _spot_watch

LIMIT = 12
START = 35_000
STOP = 70_000
STEP = feed.STEP
MIN_COVERAGE = 0.9          # comparable / previous universe; below -> PARTIAL (not a full window)
BAN_PERSIST_TIMEOUT = 3.
SHUTDOWN_PERSIST_TIMEOUT = 8.
NOTES = dict(eligibility="symbolStatus_not_requested",
             recency="closeTime_is_rolling_interval_end_not_last_trade",
             execution="lastPrice_is_not_a_fill")


def millis():
    return time.time_ns() // 1_000_000


def digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def shortlist(tickers, seen, previous):
    # The 24h ticker is only a prefilter. Do not treat change in rolling volume
    # as bar volume. Confirm moves independently with closed spot bars.
    prices, tick = {}, {}
    moves = []
    stale = 0
    end = seen // STEP * STEP
    linked = previous.get("end") == end - STEP
    before = previous.get("prices", {}) if linked else {}
    for row in tickers:
        symbol = row["symbol"]
        if not symbol.endswith("USDT") or symbol[:-4] in v3.EXCLUDED_BASES:
            continue
        if symbol in prices or symbol in tick:
            raise ValueError("duplicate ticker")
        close_time = int(row["closeTime"])
        if not end - STEP <= close_time <= seen:
            stale += 1
            continue
        price = feed.finite(row["lastPrice"])
        if price <= 0 or feed.finite(row["quoteVolume"]) <= 0:
            continue
        prices[symbol] = price
        tick[symbol] = [price, close_time - seen, int(row.get("lastId", -1))]
        if symbol in before:
            move = price / before[symbol] - 1
            if move > 0:
                moves.append((-move, symbol))
    if not prices:
        raise ValueError("empty ticker snapshot")
    comparable = sum(s in before for s in prices)
    coverage = dict(linked=linked, previous=len(before), current=len(prices), comparable=comparable,
                    new=len(prices) - comparable, missing=len(before) - comparable, stale=stale,
                    ratio=round(comparable / len(before), 4) if before else None)
    return prices, tick, [s for _, s in sorted(moves)[:LIMIT]], len(moves), coverage


def window_status(result):
    """WARMUP | NO_COMPARABLE | PARTIAL | OBSERVED. Missing data is never a zero signal."""
    cov = result["coverage"]
    if not cov["linked"]:
        return "WARMUP"
    if cov["comparable"] == 0:
        return "NO_COMPARABLE"
    c = result["candidates"]
    checked = sum(item["watch"] is not None for item in c.values())
    if cov["ratio"] < MIN_COVERAGE or checked < len(c):
        return "PARTIAL"
    return "OBSERVED"


async def guarded_get(client, path, params, url):
    """Shared spot_get; on 418/429 persist the shared ban right away (shielded, survives cancel)."""
    try:
        return await feed.spot_get(client, path, params)
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code in (418, 429) and url:
            try:
                await asyncio.wait_for(asyncio.shield(v3.persist_spot_cooldown(url)), BAN_PERSIST_TIMEOUT)
            except Exception:
                pass  # ban stays in memory; worker error/shutdown path persists again
        raise


def _compact_bars(bars, end):
    return [[int(r[0]), feed.finite(r[4]), feed.finite(r[5]), feed.finite(r[7]), feed.finite(r[9])]
            for r in bars if int(r[0]) < end]


async def observe(client, end, previous, frozen, url=None):
    if not START <= millis() - end < STOP:
        raise ValueError("outside observation window")
    rows = await guarded_get(client, "/api/v3/ticker/24hr", {}, url)
    seen = millis()
    if not START <= seen - end < STOP:
        raise ValueError("late tickers")
    prices, tick, selected, rising, coverage = shortlist(rows, seen, previous)
    result = dict(end=end, seen=seen, prices=prices, tick=tick, rising=rising, coverage=coverage,
                  ticker_sha256=digest(rows), notes=NOTES,
                  warmup=not coverage["linked"], candidates={})
    for symbol in selected:
        item = dict(outside=symbol not in frozen, watch=None, error=None)
        result["candidates"][symbol] = item
        if millis() - end >= STOP:
            item["error"] = "deadline"
            continue
        try:
            bars = await guarded_get(client, "/api/v3/klines",
                                     dict(symbol=symbol, interval="5m", limit=26), url)
            received = millis()
            item.update(received=received, bars_sha256=digest(bars), bars=_compact_bars(bars, end))
            if seen <= received <= end + STOP:
                item.update(watch=_spot_watch(bars, end))
            else:
                item["error"] = "late_bars"
        except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
            item["error"] = type(exc).__name__
    result["status"] = window_status(result)
    return result


def persisted(result):
    """DB payload: provenance-complete, without the duplicated in-memory price map."""
    return {k: v for k, v in result.items() if k != "prices"}


def _insert(url, end, payload):
    with feed.connect(url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS magma_paper_windows "
                     "(bar_ms BIGINT PRIMARY KEY, payload JSONB NOT NULL)")
        row = conn.execute("INSERT INTO magma_paper_windows VALUES (%s,%s::jsonb) "
                           "ON CONFLICT DO NOTHING RETURNING bar_ms",
                           (end, json.dumps(payload, allow_nan=False))).fetchone()
        if not row:
            raise ValueError("duplicate window")


def save(url, result):
    _insert(url, result["end"], persisted(result))


def save_unknown(url, end, reason):
    """Explicit missing window (source/timeout failure). If the DB itself is down this raises
    and the window stays absent: documented gap, no backfill."""
    _insert(url, end, dict(end=end, status="UNKNOWN", reason=reason, recorded=millis(), candidates={}))


def summary(result):
    c = result["candidates"]
    checked = sum(item["watch"] is not None for item in c.values())
    return dict(status=result.get("status") or window_status(result), end=result["end"], seen=result["seen"],
                universe=len(result["prices"]), rising=result["rising"], coverage=result["coverage"],
                selected=len(c), checked=checked,
                candidates={k: {f: v.get(f) for f in ("outside", "watch", "error", "received")}
                            for k, v in c.items()})


async def persist_ban(url, timeout=SHUTDOWN_PERSIST_TIMEOUT):
    from market_data import market
    if market.blocked["binance"] > time.time():
        await asyncio.wait_for(asyncio.shield(v3.persist_spot_cooldown(url)), timeout)


async def worker(url, state):
    previous = {}
    counts = dict(windows=0, saved=0, unknown_saved=0, unsaved=0)
    state.update(counts=counts)
    try:
        while True:
            now = millis()
            end = now // STEP * STEP
            if now >= end + STOP:
                end += STEP
            await asyncio.sleep(max(0, end + START - now) / 1000)
            counts["windows"] += 1
            try:
                # Fail-closed: a DB read failure raises here, before any Binance request.
                await v3.sync_spot_cooldown(url)
                account = await asyncio.to_thread(v3.read_state, url)
                frozen = set(account["universe"])
                if not frozen:
                    raise ValueError("no baseline")
                async with httpx.AsyncClient() as client:
                    result = await asyncio.wait_for(observe(client, end, previous, frozen, url),
                                                    max(0, end + STOP - millis()) / 1000)
                await asyncio.to_thread(save, url, result)
                counts["saved"] += 1
                previous = result
                state.clear()
                state.update(summary(result), error=None, counts=counts)
            except Exception as exc:
                reason = type(exc).__name__
                previous = {}
                state.clear()
                state.update(status="UNKNOWN", end=end, error=reason, counts=counts)
                try:
                    await persist_ban(url)
                except Exception:
                    pass
                try:
                    await asyncio.to_thread(save_unknown, url, end, reason)
                    counts["unknown_saved"] += 1
                except Exception:
                    counts["unsaved"] += 1
            await asyncio.sleep(max(0, end + STEP - millis()) / 1000)
    finally:
        try:
            await persist_ban(url)
        except BaseException:
            print("MAGMA_PAPER shutdown cooldown persistence unavailable", flush=True)


def install(app, core):
    from fastapi.responses import JSONResponse
    state = dict(status="DISABLED")
    task = None

    @app.on_event("startup")
    async def start():
        nonlocal task
        if (os.getenv("RENDER_SERVICE_ID") == feed.SERVICE and
                getattr(core, "DATABASE_URL", None) and
                os.getenv("MAGMA_PAPER_DISABLED") != "1" and (task is None or task.done())):
            state.update(status="STARTING")
            task = asyncio.create_task(worker(core.DATABASE_URL, state))

    @app.on_event("shutdown")
    async def stop():
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    @app.get("/magma-paper/status")
    async def status():
        fresh = 0 <= millis() - state.get("seen", 0) <= STEP + STOP
        return JSONResponse(dict(state, mode="PAPER_OBSERVE_ONLY", orders_enabled=False,
                                 fresh=fresh, liquidation_confirmation=None, notes=NOTES,
                                 running=task is not None and not task.done()),
                            headers={"Cache-Control": "no-store"})
