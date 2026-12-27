"""Experimental PAPER only — SPOT-LED MULTI 5m V3 (60 pairs). Public GET data, no order API.

Same signal rule, costs and risk limits as V2_OKX (research/spot_led_forward.py); only the
universe differs: up to 60 USDT pairs chosen ONCE by a fixed rule at first start and frozen
in the account state (point-in-time, recorded with timestamp):
  Binance spot USDT pairs ranked by 24h quote volume, excluding stablecoins/wrapped/gold,
  that also have a live OKX USDT linear swap listed for >= 14 days.
Adds a signal funnel (which of the three conditions failed). Separate account/tables;
runs alongside V2 as a parallel experiment. Not a claim of profitability or cadence.
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
import time

from research import spot_led_forward as v2

BUILD = 'SPOT_LED_MULTI_5M_FORWARD_V3_60'
STATE_TABLE = 'spot_led_multi_forward_v3_60_state'
EVENT_TABLE = 'spot_led_multi_forward_v3_60_events'
UNIVERSE_SIZE = 60
MIN_LISTING_AGE = 14*86400_000
EXCLUDED_BASES = frozenset(('USDC','FDUSD','TUSD','DAI','USDP','USDE','PYUSD','EUR','AEUR','EURI','BUSD','USD1',
                            'XUSD','RLUSD','BFUSD','USDS','PAXG','XAUT','WBTC','WBETH','STETH','WSTETH','BNSOL'))
STATUS_PATH, TRADES_PATH = '/spot-led-v3/status', '/spot-led-v3/trades'
TITLE = 'SPOT-LED MULTI 5m · V3 · 60 párů'


def initial():
    s = v2.initial()
    s.update(build=BUILD, universe=[], universe_at=None, universe_rule=None,
             funnel=dict(observed=0, move=0, flow=0, lag=0, move_flow=0, move_lag=0, flow_lag=0, all=0))
    return s


MAX_PRICE_GAP = .02


def select_universe(spot_24h, okx_instruments, now, size=UNIVERSE_SIZE, okx_last=None):
    """Pure, deterministic universe rule. Returns (symbols, {symbol: okx instrument meta}).
    okx_last: {instId: last price}; if given, a pair is kept only when Binance lastPrice and
    OKX last differ by <= 2 % (guards against the same ticker meaning different assets)."""
    okx = {}
    for row in okx_instruments:
        try:
            inst_id = str(row['instId']); base, quote, kind = inst_id.split('-')
            if (quote != 'USDT' or kind != 'SWAP' or row.get('state') != 'live' or row.get('instType') != 'SWAP'
                or row.get('ctType') != 'linear' or row.get('settleCcy') != 'USDT' or row.get('ctValCcy') != base):
                continue
            listed = int(row.get('listTime') or 0)
            if listed <= 0 or now - listed < MIN_LISTING_AGE: continue
            ct, lot, mn = v2.finite(row['ctVal']), v2.finite(row['lotSz']), v2.finite(row['minSz'])
            if ct > 0 and lot > 0 and mn > 0: okx[base+'USDT'] = dict(inst=inst_id, ct=ct, lot=lot, min=mn)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    ranked = []
    for row in spot_24h:
        try:
            sym = str(row['symbol'])
            if not sym.endswith('USDT') or sym[:-4] in EXCLUDED_BASES or sym not in okx: continue
            qv = v2.finite(row['quoteVolume'])
            if okx_last is not None:
                a, o = v2.finite(row['lastPrice']), v2.finite(okx_last.get(okx[sym]['inst'], 'nan'))
                if not (a > 0 and o > 0 and abs(a/o-1) <= MAX_PRICE_GAP): continue
            if qv > 0 and int(row.get('closeTime') or now) >= now - 86400_000: ranked.append((-qv, sym))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    chosen = [s for _, s in sorted(ranked)[:size]]
    return chosen, {k: okx[k] for k in chosen}


def funnel_update(s, signals, now):
    """Count, for each newly observed final 5m pair, which signal conditions held."""
    f = s['funnel']
    close = now//v2.STEP*v2.STEP
    if not 2000 <= now-close <= v2.ENTRY_WINDOW: return
    for k, sig in signals.items():
        seen = s.setdefault('funnel_last', {})
        if not sig or int(sig['close']) != close or close <= seen.get(k, 0): continue
        seen[k] = close
        rs, rp, share = sig['spot_return'], sig['perp_return'], sig['taker_buy_share']
        up, down = rs > .002, rs < -.002
        move = up or down
        flow = (share > .65) if up else (share < .35) if down else (share > .65 or share < .35)
        lag = (rp < .001) if up else (rp > -.001) if down else False
        f['observed'] += 1
        for name, ok in (('move', move), ('flow', flow), ('lag', lag), ('move_flow', move and flow),
                         ('move_lag', move and lag), ('flow_lag', flow and lag), ('all', move and flow and lag)):
            if ok: f[name] += 1


def advance(state, quotes, signals, funding, now, exits_only=False, fill_at=None):
    s = copy.deepcopy(state)
    if s.get('build') != BUILD: raise ValueError('State version mismatch')
    # Same monotonic guards as v2.advance (separate exit/entry clocks); funnel only on full ticks.
    if exits_only:
        if now <= s.get('last_exit_tick', s.get('last_tick', 0)): return s, []
    else:
        if now <= s.get('last_tick', 0): return s, []
        funnel_update(s, signals, now)
    s, events = v2.advance(dict(s, build=v2.BUILD), quotes, signals, funding, now, symbols=s['universe'], build=v2.BUILD,
                           exits_only=exits_only, fill_at=fill_at)
    s['build'] = BUILD
    return s, events


# ---------------- database (own tables only) ----------------
def init_db(url):
    with v2.connect(url) as conn:
        conn.execute(f'CREATE TABLE IF NOT EXISTS {STATE_TABLE} (id INTEGER PRIMARY KEY,state JSONB NOT NULL)')
        conn.execute(f'CREATE TABLE IF NOT EXISTS {EVENT_TABLE} (id TEXT PRIMARY KEY,event JSONB NOT NULL)')
        conn.execute(f'INSERT INTO {STATE_TABLE} VALUES (1,%s::jsonb) ON CONFLICT DO NOTHING', (json.dumps(initial(), allow_nan=False),))


def read_state(url):
    with v2.connect(url) as conn:
        row = conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1').fetchone()
        if not row: raise ValueError('Missing PAPER account')
        return row[0]


def save_universe(url, symbols, meta, now):
    with v2.connect(url) as conn:
        row = conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1 FOR UPDATE').fetchone()
        if not row: raise ValueError('Missing PAPER account')
        s = row[0]
        if s.get('universe'): return s  # frozen: never re-selected
        s.update(universe=list(symbols), universe_meta=meta, universe_at=now,
                 universe_rule=f'Binance spot USDT top {UNIVERSE_SIZE} by 24h quoteVolume, excl. stable/wrapped/gold, '
                               f'with live OKX USDT linear swap listed >= 14 d and |Binance last / OKX last - 1| <= 2 %')
        conn.execute(f'UPDATE {STATE_TABLE} SET state=%s::jsonb WHERE id=1', (json.dumps(s, allow_nan=False),))
        return s


def commit_tick(url, quotes, signals, funding, now, exits_only=False):
    with v2.connect(url) as conn:
        row = conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1 FOR UPDATE').fetchone()
        if not row: raise ValueError('Missing PAPER account')
        wall = int(time.time()*1000)
        quotes = v2.inputs_at_commit(quotes, now, wall, exits_only)
        funding = v2.funding_at_commit(funding, wall)
        s, events = advance(row[0], quotes, signals, funding, now, exits_only=exits_only, fill_at=wall)
        # Durable PIT signal ledger of the V3 leg, same transaction (Dot #186 R2); trading unchanged.
        if not exits_only and s.get('last_tick') == now:
            events = v2.ledger_events(row[0], s, signals, quotes, now, set(s.get('universe') or []), 'V3')+events
        events = events+v2.nav_event(s, now, 'V3')
        v2.insert_events(conn, EVENT_TABLE, events)
        s['rev'] = int(row[0].get('rev', 0))+1   # monotonic revision under the row lock (Dot #183 MAJOR 2)
        conn.execute(f'UPDATE {STATE_TABLE} SET state=%s::jsonb WHERE id=1', (json.dumps(s, allow_nan=False),))
    return s


def recent_events(url, limit=200):
    with v2.connect(url) as conn:
        rows = conn.execute(f"SELECT event FROM {EVENT_TABLE} ORDER BY (event->>'at')::bigint DESC, id DESC LIMIT %s", (int(limit),)).fetchall()
    return [r[0] for r in rows]


# ---------------- network (public GET only) ----------------
SPOT_GATE = v2.SPOT_GATE
spot_get = v2.spot_get


async def build_universe(client, now):
    spot = await spot_get(client, '/api/v3/ticker/24hr', {})
    insts = await v2.okx_get(client, '/api/v5/public/instruments', {'instType': 'SWAP'})
    tick = await v2.okx_get(client, '/api/v5/market/tickers', {'instType': 'SWAP'})
    if not isinstance(spot, list): raise ValueError('Bad spot 24h snapshot')
    last = {r.get('instId'): r.get('last') for r in tick if isinstance(r, dict)}
    symbols, meta = select_universe(spot, insts, now, okx_last=last)
    if len(symbols) < 12: raise ValueError('Universe too small')
    return symbols, meta


_meta_cache = {'at': 0., 'meta': {}}


async def refresh_meta(client, universe, frozen):
    """Symbols stay frozen; contract size / lot / min are refreshed hourly from OKX (like V2)."""
    if time.time()-_meta_cache['at'] > v2.INSTRUMENT_TTL or not _meta_cache['meta']:
        rows = await v2.okx_get(client, '/api/v5/public/instruments', {'instType': 'SWAP'})
        by = {r.get('instId'): r for r in rows if isinstance(r, dict)}
        meta = {}
        for k in universe:
            r = by.get(frozen[k]['inst'])
            try:
                if r and r.get('state') == 'live' and r.get('ctType') == 'linear' and r.get('settleCcy') == 'USDT' and r.get('ctValCcy') == k[:-4]:
                    ct, lot, mn = v2.finite(r['ctVal']), v2.finite(r['lotSz']), v2.finite(r['minSz'])
                    if ct > 0 and lot > 0 and mn > 0: meta[k] = dict(inst=frozen[k]['inst'], ct=ct, lot=lot, min=mn)
            except (KeyError, TypeError, ValueError, OverflowError): continue
        _meta_cache.update(at=time.time(), meta=meta)
    return _meta_cache['meta']


async def capture(client, universe, meta, open_symbols, on_ban=None):
    """on_ban: awaited right when a Binance 418/429 is seen (before sibling requests finish),
    so the ban is persisted without waiting for the whole gather (Dot PR177 crash window)."""
    banned = []

    async def spot_checked(k):
        try:
            return await spot_get(client, '/api/v3/klines', {'symbol': k, 'interval': '5m', 'limit': 3})
        except httpx.HTTPStatusError as exc:
            if on_ban is not None and not banned and getattr(exc.response, 'status_code', 0) in (418, 429):
                banned.append(1)
                try: await asyncio.wait_for(asyncio.shield(on_ban()), timeout=3.)
                except Exception: pass  # ban stays in memory; outer error path persists again
            raise

    """Bulk OKX tickers every tick; funding only for open positions and fresh signals;
    paired Binance spot / OKX swap candles only 2-75 s after a 5m close."""
    import httpx
    from market_data import market

    def quotes_from(tick):
        by = {r.get('instId'): r for r in tick if isinstance(r, dict)}
        return {k: q for k in universe if k in meta and (q := v2.okx_quote(by.get(meta[k]['inst'], {}),
                                                              {a: meta[k][a] for a in ('ct', 'lot', 'min')})) is not None}

    async def funding_for(keys):
        out = {}
        for k in keys:
            if k not in meta: continue
            try:
                rows = await v2.fetch_funding(client, meta[k]['inst'])
                if rows and isinstance(rows[0], dict) and rows[0].get('instId') == meta[k]['inst']:
                    out[k] = rows[0]; v2.cache_funding(meta[k]['inst'], rows[0])
            except ValueError: v2.record_funding('http_or_reject', k); continue
            except httpx.HTTPStatusError as exc:
                if exc.response is not None and exc.response.status_code == 429: v2.record_funding('http_429', k); raise
                v2.record_funding('http_or_reject', k); continue
            except httpx.TransportError: v2.record_funding('transport', k); continue
        return out

    quotes = quotes_from(await v2.okx_get(client, '/api/v5/market/tickers', {'instType': 'SWAP'}))
    rawf = await funding_for(sorted(open_symbols))
    now = int(time.time()*1000); signals = {}
    initial_funding = {k: v for k, r in rawf.items() if (v := v2.valid_funding(r, now, k)) is not None}
    # Capture diagnostics for the 60-pair leg V3/V4 actually trade on (Dot DOT-20261227-1100 MAJOR 1).
    in_window = 2000 <= now % v2.STEP <= v2.ENTRY_WINDOW; win = now//v2.STEP*v2.STEP
    present = [k for k in universe if k in meta]; absent = [k for k in universe if k not in meta]
    if in_window and market.blocked['binance'] > time.time():
        v2.capture_window('v3', win, present, absent, skipped='binance_blocked')
    if in_window and market.blocked['binance'] <= time.time():
        v2.capture_window('v3', win, present, absent)
        gate = asyncio.Semaphore(8)

        async def pair(k):
            t0 = time.monotonic()
            try:
                async with gate:
                    waited = (time.monotonic()-t0)*1000
                    if market.blocked['binance'] > time.time(): v2.record_capture('v3', 'binance_blocked', k, win, waited); return k, None
                    a, c = await asyncio.gather(
                        spot_checked(k),
                        v2.okx_get(client, '/api/v5/market/candles', {'instId': meta[k]['inst'], 'bar': '5m', 'limit': 4}))
                    v = v2.closed_pair(a, v2.okx_rows(c), int(time.time()*1000))
                    v2.record_capture('v3', 'ok' if v is not None else 'not_closed_or_late', k, win, waited, v['close'] if v else None)
                    return k, v
            except (ValueError, KeyError, TypeError, OverflowError): v2.record_capture('v3', 'bad_bars', k, win); return k, None
            except BaseException as exc:
                st = getattr(getattr(exc, 'response', None), 'status_code', None)
                v2.record_capture('v3', f'http_{st}' if st else type(exc).__name__, k, win); raise
        for result in await asyncio.gather(*(pair(k) for k in universe if k in meta), return_exceptions=True):
            if isinstance(result, BaseException):
                if getattr(getattr(result, 'response', None), 'status_code', 0) in (418, 429): raise result
                continue
            k, v = result
            if v is not None: signals[k] = v
        quotes = quotes_from(await v2.okx_get(client, '/api/v5/market/tickers', {'instType': 'SWAP'}))
        rawf = await funding_for(sorted(set(open_symbols) | {k for k, v in signals.items() if v['side']}))
    now = int(time.time()*1000)
    funding = v2.Funding({k: min(v, initial_funding.get(k, v)) for k, r in rawf.items() if (v := v2.valid_funding(r, now, k)) is not None})
    funding.src = {k: v2.funding_src(rawf[k]) for k in funding}
    if in_window: v2.capture_finalize('v3', win, quotes, signals, funding)
    return quotes, signals, funding, now


async def sync_spot_cooldown(url):
    """Fail-closed: merge the durable shared Binance deadline into the in-memory guard
    BEFORE any V3 spot request. A read failure raises (no request is made this tick)."""
    from market_data import market
    deadline = max(await asyncio.to_thread(v2.read_cooldown, url), market.blocked['binance'])
    market.blocked['binance'] = deadline
    return deadline


async def persist_spot_cooldown(url):
    """V3 also persists a live ban itself (idempotent max-save into the shared V2 field),
    so a 418/429 seen only by V3 survives a restart even if V2 never wrote it."""
    from market_data import market
    deadline = market.blocked['binance']
    if deadline > time.time(): await asyncio.to_thread(v2.persist_cooldown, url, deadline)


async def legs_from_state(st):
    meta = st.get('universe_meta') or {}
    return {k: (meta[k]['inst'], {a: meta[k][a] for a in ('ct', 'lot', 'min')}) for k in st['positions'] if k in meta}


async def worker(runtime, url):
    import httpx
    ready = False
    exits = None
    async def legs_of(client, st): return await legs_from_state(st)
    try:
        while True:
            try:
                async with httpx.AsyncClient(timeout=8., limits=httpx.Limits(max_connections=12, max_keepalive_connections=6)) as client:
                    while True:
                        if not ready:
                            await asyncio.to_thread(v2.init_db, url)  # shared durable cooldown row exists
                            await asyncio.to_thread(init_db, url); ready = True
                        if exits is None or exits.done():
                            exits = asyncio.create_task(v2.independent_exit_loop(runtime, url, legs_of, read=read_state, commit=commit_tick))
                        await persist_spot_cooldown(url)
                        await sync_spot_cooldown(url)
                        state = await asyncio.to_thread(read_state, url)
                        if not state.get('universe'):
                            symbols, meta = await build_universe(client, int(time.time()*1000))
                            state = await asyncio.to_thread(save_universe, url, symbols, meta, int(time.time()*1000))
                        universe = state['universe']
                        meta = await refresh_meta(client, universe, state['universe_meta'])
                        quotes, signals, funding, now = await capture(client, universe, meta, list(state['positions']),
                                                                      on_ban=lambda: persist_spot_cooldown(url))
                        state = await asyncio.to_thread(commit_tick, url, quotes, signals, funding, now)
                        run_full_tick_hooks(quotes, signals, funding, now, state)
                        v2.publish_state(runtime, state, status='RUNNING' if state.get('fresh_quotes', 0) > 0 else 'WAIT_DATA',
                                         last_error=None, verified_at=int(time.time()*1000))
                        await asyncio.sleep(20)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                runtime.update(status='WAIT_DATA_OR_DB', last_error=type(exc).__name__)
                if ready:
                    try:
                        await persist_spot_cooldown(url)
                        state = await asyncio.to_thread(commit_tick, url, {}, {}, {}, int(time.time()*1000))
                        v2.publish_state(runtime, state)
                    except Exception:
                        runtime.update(last_error='CaptureAndPersistenceUnavailable')
                await asyncio.sleep(20)
    finally:
        if exits is not None: await v2.stop_task(exits)
        if ready:
            try:
                await asyncio.wait_for(asyncio.shield(persist_spot_cooldown(url)), timeout=8.)
            except Exception:
                print('SPOT_LED_FORWARD_V3 shutdown cooldown persistence unavailable', flush=True)


FULL_TICK_HOOKS = []   # NON-BLOCKING sync sinks(quotes, signals, funding, now, v3_state); V3 never waits (Dot #186 MAJOR 3)


def run_full_tick_hooks(quotes, signals, funding, now, v3_state=None):
    for hook in list(FULL_TICK_HOOKS):
        try: hook(quotes, signals, funding, now, v3_state)
        except Exception: pass   # a hook never affects V3


def install(app, core):
    from fastapi.responses import JSONResponse, HTMLResponse
    runtime = {'status': 'STARTING', 'last_error': None, 'state': None, 'verified_at': 0}; task = None

    @app.on_event('startup')
    async def start():
        nonlocal task
        if os.getenv('RENDER_SERVICE_ID') != v2.SERVICE or not getattr(core, 'DATABASE_URL', None):
            runtime['status'] = 'DISABLED_OTHER_SERVICE_OR_NO_DB'; return
        if task is None or task.done(): task = asyncio.create_task(worker(runtime, core.DATABASE_URL))

    @app.on_event('shutdown')
    async def stop():
        if task is not None:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass

    @app.get(TRADES_PATH)
    async def trades():
        if runtime['status'] == 'DISABLED_OTHER_SERVICE_OR_NO_DB':
            return HTMLResponse(v2.trades_html([], None, title=TITLE, status_path=STATUS_PATH), headers={'Cache-Control': 'no-store'})
        try:
            state, events, at = await asyncio.to_thread(v2.trades_snapshot, core.DATABASE_URL, STATE_TABLE, EVENT_TABLE)
        except Exception:
            return HTMLResponse('<!doctype html><meta charset="utf-8"><p>Obchody jsou dočasně nedostupné (databáze).</p><p><a href="/">Zpět</a></p>',
                                status_code=503, headers={'Cache-Control': 'no-store'})
        return HTMLResponse(v2.trades_html(events, state, title=TITLE, status_path=STATUS_PATH, snapshot_at=at), headers={'Cache-Control': 'no-store'})

    @app.get(STATUS_PATH)
    async def status():
        s = runtime.get('state'); fresh = 0 <= int(time.time()*1000)-runtime['verified_at'] < 90000
        return JSONResponse(dict(build=BUILD, mode='EXPERIMENTAL_PAPER_UNVALIDATED', orders_enabled=False,
                                 universe_size=len((s or {}).get('universe') or []), running=bool(task and not task.done()),
                                 healthy=bool(fresh and runtime['status'] == 'RUNNING'), status=runtime['status'],
                                 last_error=runtime['last_error'], verified_at=runtime['verified_at'], account=s,
                                 exit_monitor={k:runtime.get(k) for k in ('exit_verified_at','exit_error','exit_cycle_ms','exit_funding_missing','exit_quote_missing')},
                                 accounting_provisional=v2.account_provisional(s), unresolved_quarantine_pnl=v2.quarantine_pnl(s),
                                 funding_diag=v2.FUNDING_DIAG, capture_diag=v2.capture_summary('v3'), exit_verified_at=runtime.get('exit_verified_at'), exit_error=runtime.get('exit_error'),
                                 quarantine=v2.quarantine_stats(s),
                                 spot_requests=SPOT_GATE.requests, okx_requests=v2.OKX_GATE.requests,
                                 limitations='Same rule/costs/risk as V2_OKX on a frozen 60-pair universe (rule in account.universe_rule). '
                                             'Funnel counts which conditions held. Paper only, not validated.'),
                            headers={'Cache-Control': 'no-store'})


CARD = '''<div class="card" id="spotLedV3"><h3>SPOT-LED MULTI 5m · V3 · 60 párů · experimentální PAPER · kontrolní baseline (fixní 15 min)</h3>
<p>Stejná pravidla jako V2, širší výběr párů (zmrazený při startu) · počáteční virtuální účet 10 000 USDT · bez skutečných objednávek.</p>
<p id="spotLedV3Info">Čekám na ověření dat…</p><p id="spotLedV3Q"></p><p id="spotLedV3Funnel"></p><a href="/spot-led-v3/trades">Seznam obchodů</a> · <a href="/spot-led-v3/status">Technický detail</a></div>
<script>(()=>{let seq=0;async function refresh(){let my=++seq;let e=document.getElementById('spotLedV3Info'),f=document.getElementById('spotLedV3Funnel'),g=document.getElementById('spotLedV3Q');let clear=()=>{if(g){g.textContent='';g.style.color='';}if(f){f.textContent='';}};try{let r=await fetch('/spot-led-v3/status',{cache:'no-store'});let d=await r.json();if(my!==seq)return;let a=d.account;if(!a||!d.healthy){e.textContent='Čeká / neověřený stav dat';clear();return;}let n=v=>Number(v).toLocaleString('cs-CZ',{maximumFractionDigits:2});let day=a.daily[new Date().toISOString().slice(0,10)];e.textContent=(a.halted?'Pozastaveny nové vstupy':'Běží PAPER')+' · data '+a.fresh_quotes+'/'+d.universe_size+' · otevřeno '+Object.keys(a.positions).length+' · uzavřeno dnes (UTC) '+(day?day.closed:0)+' · celkem '+a.trades+(a.incomplete_cost_trades?' (karanténa '+a.incomplete_cost_trades+')':'')+' · čisté P/L (bez karantény) '+n(a.net_pnl)+' USDT';'''+v2.QUARANTINE_JS+'''let u=a.funnel||{};f.textContent='Trychtýř: zkontrolováno '+(u.observed||0)+' · pohyb ≥0,2 % '+(u.move||0)+' · převaha nákupů/prodejů '+(u.flow||0)+' · pohyb+převaha '+(u.move_flow||0)+' · všechny 3 podmínky '+(u.all||0);}catch(x){if(my!==seq)return;e.textContent='Stav nedostupný';clear();}}refresh();setInterval(()=>{if(!document.hidden)refresh()},20000)})();</script>'''


def enhance(html):
    if 'id="spotLedV3"' in html: return html
    marker = '<div class="card muted" id="health">'
    return html.replace(marker, CARD+marker, 1) if marker in html else html.replace('</body>', CARD+'</body>', 1)

