"""Read-only market observer. No orders, positions, changes to V3/V4 or synthetic fills."""
import asyncio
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


def millis():
    return time.time_ns() // 1_000_000


def shortlist(tickers, seen, previous):
    # The 24h ticker is only a prefilter. Do not treat change in rolling volume
    # as bar volume. Confirm moves independently with closed spot bars.
    prices = {}
    moves = []
    end = seen // STEP * STEP
    for row in tickers:
        symbol = row["symbol"]
        if not symbol.endswith("USDT") or symbol[:-4] in v3.EXCLUDED_BASES:
            continue
        if symbol in prices:
            raise ValueError("duplicate ticker")
        if not end - STEP <= int(row["closeTime"]) <= seen:
            continue
        price = feed.finite(row["lastPrice"])
        if price <= 0 or feed.finite(row["quoteVolume"]) <= 0:
            continue
        prices[symbol] = price
        if previous.get("end") == end - STEP and symbol in previous["prices"]:
            move = price / previous["prices"][symbol] - 1
            if move > 0:
                moves.append((-move, symbol))
    if not prices:
        raise ValueError("empty ticker snapshot")
    return prices, [s for _, s in sorted(moves)[:LIMIT]], len(moves)


async def observe(client, end, previous, frozen):
    if not START <= millis() - end < STOP:
        raise ValueError("outside observation window")
    rows = await feed.spot_get(client, "/api/v3/ticker/24hr", {})
    seen = millis()
    if not START <= seen - end < STOP:
        raise ValueError("late tickers")
    prices, selected, rising = shortlist(rows, seen, previous)
    result = dict(end=end, seen=seen, prices=prices, rising=rising,
                  warmup=previous.get("end") != end - STEP, candidates={})
    for symbol in selected:
        item = dict(outside=symbol not in frozen, watch=None)
        result["candidates"][symbol] = item
        if millis() - end >= STOP:
            continue
        try:
            bars = await feed.spot_get(client, "/api/v3/klines",
                                       dict(symbol=symbol, interval="5m", limit=26))
            received = millis()
            if seen <= received <= end + STOP:
                item.update(watch=_spot_watch(bars, end), received=received)
        except (ValueError, KeyError, TypeError, IndexError, OverflowError):
            continue
    return result


def save(url, result):
    with feed.connect(url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS magma_paper_windows "
                     "(bar_ms BIGINT PRIMARY KEY, payload JSONB NOT NULL)")
        row = conn.execute("INSERT INTO magma_paper_windows VALUES (%s,%s::jsonb) "
                           "ON CONFLICT DO NOTHING RETURNING bar_ms",
                           (result["end"], json.dumps(result, allow_nan=False))).fetchone()
        if not row:
            raise ValueError("duplicate window")


def summary(result):
    c = result["candidates"]
    checked = sum(item["watch"] is not None for item in c.values())
    status = "WARMUP" if result["warmup"] else "PARTIAL" if checked < len(c) else "OBSERVED"
    return dict(status=status, end=result["end"], seen=result["seen"],
                universe=len(result["prices"]), rising=result["rising"],
                selected=len(c), checked=checked, candidates=c)


async def worker(url, state):
    previous = {}
    while True:
        now = millis()
        end = now // STEP * STEP
        if now >= end + STOP:
            end += STEP
        await asyncio.sleep(max(0, end + START - now) / 1000)
        try:
            account = await asyncio.to_thread(v3.read_state, url)
            frozen = set(account["universe"])
            if not frozen:
                raise ValueError("no baseline")
            async with httpx.AsyncClient() as client:
                result = await asyncio.wait_for(observe(client, end, previous, frozen),
                                                max(0, end + STOP - millis()) / 1000)
            await asyncio.to_thread(save, url, result)
            previous = result
            state.update(summary(result), error=None)
        except Exception as exc:
            previous = {}
            state.clear()
            state.update(status="UNKNOWN", end=end, error=type(exc).__name__)
        await asyncio.sleep(max(0, end + STEP - millis()) / 1000)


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
                                 fresh=fresh, liquidation_confirmation=None,
                                 running=task is not None and not task.done()),
                            headers={"Cache-Control": "no-store"})
