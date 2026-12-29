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

Dot #195 R2 fixes (Claude, PAPER):
4. Source chronology: a symbol is comparable only if the previous window stored its tick and the
   current tick is not older: closeTime strictly increasing, lastId valid (>= 0) and not
   decreasing, same lastId with a different price is invalid. Otherwise REGRESSED / UNVERIFIED
   (never a move). lastId does not prove trade time. Coverage is two-sided: comparable/previous
   AND comparable/current must both reach MIN_COVERAGE for OBSERVED.
5. Partial evidence is kept: a transport/HTTP error or deadline on one candidate marks only that
   candidate (explicit reason); 418/429 or an active cooldown stops further requests for the
   window (no retry, no backfill), the ban is persisted, already fetched candidates are saved and
   the window is PARTIAL with stop_reason. Each kline GET is bounded by the window deadline.
6. Digests are sha256 of canonical PARSED JSON (raw bytes are not kept by spot_get); tick and
   compact bars carry the inputs needed to recompute filters (closeTime, quoteVolume).

Dot #195 R3 capacity gate (Claude, PAPER):
7. Fail-closed request-weight admission before every window: one /api/v3/ping (weight 1) through
   the shared SPOT_GATE/cooldown reads X-MBX-USED-WEIGHT-1M of this IP. The window runs only if
   used + WINDOW_WEIGHT (80 all-ticker + 2 per kline GET) <= USED_CAP, a fixed conservative cap
   far below the exchange limit, so V3/V4 keep the rest. Missing/invalid header, transport error
   or 418/429 -> the window is skipped (persisted as SKIPPED_CAPACITY with reason), never waited
   for. An already active shared ban keeps the R1 contract (UNKNOWN / MarketDataUnavailable). Active V3 capture is NOT detected directly; the cap is the only reservation.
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
SAFETY_MS = 5_000           # outer bound beyond STOP; per-request deadlines end at STOP
WINDOW_WEIGHT = 80 + 2 * LIMIT   # ticker/24hr without symbol + klines(limit<=100) per candidate
USED_CAP = int(os.getenv("MAGMA_USED_WEIGHT_CAP", "1000"))  # conservative; spot limit is higher
PROBE_TIMEOUT = 5.
NOTES = dict(eligibility="symbolStatus_not_requested",
             recency="closeTime_is_rolling_interval_end_not_last_trade",
             execution="lastPrice_is_not_a_fill",
             digest="sha256_of_canonical_parsed_json_not_raw_bytes",
             last_id="monotonic_source_check_only_not_trade_time")


def millis():
    return time.time_ns() // 1_000_000


def digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _source_check(prev_tick, prev_seen, price, close_time, last_id):
    """'ok' | 'unverified' | 'regressed' for one symbol across two consecutive windows."""
    if prev_tick is None or prev_seen is None or len(prev_tick) < 3:
        return "unverified"
    prev_price, prev_close, prev_id = prev_tick[0], prev_seen + int(prev_tick[1]), int(prev_tick[2])
    if last_id < 0 or prev_id < 0:
        return "unverified"
    if close_time <= prev_close or last_id < prev_id:
        return "regressed"
    if last_id == prev_id and price != prev_price:
        return "regressed"
    return "ok"


def shortlist(tickers, seen, previous):
    # The 24h ticker is only a prefilter. Do not treat change in rolling volume
    # as bar volume. Confirm moves independently with closed spot bars.
    prices, tick = {}, {}
    moves = []
    stale = regressed = unverified = comparable = 0
    end = seen // STEP * STEP
    linked = previous.get("end") == end - STEP
    before = previous.get("prices", {}) if linked else {}
    before_tick = previous.get("tick", {}) if linked else {}
    prev_seen = previous.get("seen") if linked else None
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
        quote = feed.finite(row["quoteVolume"])
        if price <= 0 or quote <= 0:
            continue
        last_id = int(row.get("lastId", -1))
        prices[symbol] = price
        tick[symbol] = [price, close_time - seen, last_id, quote]
        if symbol in before:
            check = _source_check(before_tick.get(symbol), prev_seen, price, close_time, last_id)
            if check == "regressed":
                regressed += 1
                continue
            if check == "unverified":
                unverified += 1
                continue
            comparable += 1
            move = price / before[symbol] - 1
            if move > 0:
                moves.append((-move, symbol))
    if not prices:
        raise ValueError("empty ticker snapshot")
    coverage = dict(linked=linked, previous=len(before), current=len(prices), comparable=comparable,
                    new=sum(s not in before for s in prices),
                    missing=sum(s not in prices for s in before), stale=stale,
                    regressed=regressed, unverified=unverified,
                    ratio=round(comparable / len(before), 4) if before else None,
                    ratio_current=round(comparable / len(prices), 4))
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
    if (cov["ratio"] < MIN_COVERAGE or cov.get("ratio_current", 0) < MIN_COVERAGE
            or checked < len(c) or result.get("stop_reason")):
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


async def capacity(client, url=None):
    """(admitted, used_or_None, reason). Fail-closed: anything unverifiable -> not admitted."""
    from market_data import market, retry_seconds, MarketDataUnavailable
    if market.blocked["binance"] > time.time():
        # unchanged R1 contract: an active shared ban makes the window UNKNOWN (worker except path)
        raise MarketDataUnavailable("binance cooldown")
    try:
        async with feed.SPOT_GATE.lock:
            if market.blocked["binance"] > time.time():
                raise MarketDataUnavailable("binance cooldown")
            await asyncio.sleep(max(0., feed.SPOT_GATE.next - time.monotonic()))
            feed.SPOT_GATE.next = time.monotonic() + feed.SPOT_SPACING
            feed.SPOT_GATE.requests += 1
        r = await client.get(feed.SPOT + "/api/v3/ping", timeout=PROBE_TIMEOUT)
        if r.status_code in (418, 429):
            market.blocked["binance"] = max(market.blocked["binance"], time.time() + retry_seconds(
                r, 3600 if r.status_code == 418 else 60))
            if url:
                try:
                    await asyncio.wait_for(asyncio.shield(v3.persist_spot_cooldown(url)), BAN_PERSIST_TIMEOUT)
                except Exception:
                    pass
            return False, None, f"http_{r.status_code}"
        if r.status_code != 200:
            return False, None, f"http_{r.status_code}"
        used = int(r.headers.get("x-mbx-used-weight-1m", ""))
    except (ValueError, TypeError):
        return False, None, "weight_header_missing"
    except (httpx.HTTPError, OSError) as exc:
        return False, None, type(exc).__name__
    if used < 0:
        return False, None, "weight_header_invalid"
    if used + WINDOW_WEIGHT > USED_CAP:
        return False, used, "capacity_low"
    return True, used, None


def save_skipped(url, end, used, reason):
    _insert(url, end, dict(end=end, status="SKIPPED_CAPACITY", reason=reason, used_weight_1m=used,
                           cap=USED_CAP, window_weight=WINDOW_WEIGHT, recorded=millis(), candidates={}))


def _compact_bars(bars, end):
    return [[int(r[0]), int(r[6]), feed.finite(r[4]), feed.finite(r[5]), feed.finite(r[7]), feed.finite(r[9])]
            for r in bars if int(r[0]) < end]


def _stop_reason(exc):
    from market_data import MarketDataUnavailable
    if isinstance(exc, MarketDataUnavailable):
        return "cooldown"
    if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None \
            and exc.response.status_code in (418, 429):
        return f"http_{exc.response.status_code}"
    return None


async def observe(client, end, previous, frozen, url=None):
    start = millis()
    if not START <= start - end < STOP:
        raise ValueError("outside observation window")
    rows = await asyncio.wait_for(guarded_get(client, "/api/v3/ticker/24hr", {}, url),
                                  (end + STOP - start) / 1000)
    seen = millis()
    if not START <= seen - end < STOP:
        raise ValueError("late tickers")
    prices, tick, selected, rising, coverage = shortlist(rows, seen, previous)
    result = dict(end=end, seen=seen, prices=prices, tick=tick, rising=rising, coverage=coverage,
                  ticker_sha256=digest(rows), notes=NOTES, stop_reason=None,
                  warmup=not coverage["linked"], candidates={})
    for symbol in selected:
        item = dict(outside=symbol not in frozen, watch=None, error=None)
        result["candidates"][symbol] = item
        if result["stop_reason"]:
            item["error"] = "not_requested_" + result["stop_reason"]
            continue
        remaining = end + STOP - millis()
        if remaining <= 0:
            item["error"] = "deadline"
            continue
        try:
            bars = await asyncio.wait_for(
                guarded_get(client, "/api/v3/klines", dict(symbol=symbol, interval="5m", limit=26), url),
                remaining / 1000)
        except asyncio.TimeoutError:
            item["error"] = "deadline"
            continue
        except Exception as exc:
            stop = _stop_reason(exc)
            if stop:
                result["stop_reason"] = stop
                item["error"] = stop
            elif isinstance(exc, httpx.HTTPStatusError) and exc.response is not None:
                item["error"] = f"http_{exc.response.status_code}"
            elif isinstance(exc, (httpx.HTTPError, OSError, ValueError)):
                item["error"] = type(exc).__name__
            else:
                raise
            continue
        received = millis()
        try:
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
    counts = dict(windows=0, saved=0, skipped=0, unknown_saved=0, unsaved=0)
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
                    admitted, used, why = await capacity(client, url)
                    if not admitted:
                        await asyncio.to_thread(save_skipped, url, end, used, why)
                        counts["skipped"] += 1
                        previous = {}   # chronology chain broken; next window is WARMUP
                        state.clear()
                        state.update(status="SKIPPED_CAPACITY", end=end, error=why,
                                     used_weight_1m=used, counts=counts)
                        await asyncio.sleep(max(0, end + STEP - millis()) / 1000)
                        continue
                    # Per-request deadlines live inside observe(); this outer bound is only a
                    # safety net and is deliberately later, so partial evidence is not dropped.
                    result = await asyncio.wait_for(observe(client, end, previous, frozen, url),
                                                    max(0, end + STOP + SAFETY_MS - millis()) / 1000)
                await asyncio.to_thread(save, url, result)
                counts["saved"] += 1
                if result.get("stop_reason"):
                    try:
                        await persist_ban(url)
                    except Exception:
                        pass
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
