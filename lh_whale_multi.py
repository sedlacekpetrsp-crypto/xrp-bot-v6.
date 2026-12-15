"""LH-WHALE-MULTI: PAPER-only extension of LH-WHALE to several liquid crypto pairs.

Owner request 2026-12-14 (chat): "rozšíření té strategie, aby více obchodoval" — chosen option
"Více kryptoměn": the SAME signal and the SAME filters as LH-WHALE (lh_sweep sweep+reclaim,
15m+1h EMA20/50 trend, volume >= 1.05x, futures confirmation 3/3, 120 s entry window, cooldown),
applied to the 30 most liquid pairs (fixed rule, see UNIVERSE). No filter is relaxed. More trades come only from more markets.

Separate account (10 000 USDT) and separate tables (lh_whale_multi_state / lh_whale_multi_trades);
the running LH-WHALE bot, its tables and its epoch are untouched. No exchange order routes.

Differences from LH-WHALE (all conservative):
- costs use the project fee 0.095 % per side plus slippage tiered by liquidity (0.02/0.05/0.10 %),
  LH-WHALE uses 0.05 % + 0.02 %;
- max 5 open positions, max 1 per symbol, max 3 in the same direction (crypto is correlated),
  20 % notional per position, total notional <= balance;
- the signal funnel is persisted per symbol (candles, base signals, 3/3 confirmations, entries,
  skip reasons), so trade frequency can be audited later;
- futures statistics are fetched only when the candle signal exists (bandwidth, issue #98);
  15m/1h klines are refreshed once per closed candle, 5m with 60 bars only.

Inert unless LH_WHALE_MULTI_ENABLED=1 (only the read-only status endpoint is registered).
Deployment requires the owner's SCHVÁLENO in dialog/OWNER_DECISIONS.md.
"""
import asyncio
import copy
import json
import math
import os
import time
from datetime import datetime, timezone

import httpx

import lh_okx_data
import paper_stop_policy
import risk_guard
from lh_sweep import signal_from_closed_candles
from lh_whale import closed, futures_confirmation

PAPER_ONLY = True
BOT = 'LH-WHALE-MULTI'
BUILD = 'LH-WHALE-MULTI-2026-12-14-2'
# Universe fixed BEFORE any strategy result (owner 2026-12-14: 30 pairs). Rule and output:
# research/lh_whale_multi_universe/pick_universe.py, Actions run 49291933338 (2026-12-14 13:00Z):
# Binance spot *USDT TRADING, no stablecoins/fiat/wrapped/gold, active Binance USD-M perp,
# top 30 by 30-day spot quote volume. 30-day volume in USD millions kept for the cost tiers.
UNIVERSE = (('BTCUSDT', 59020), ('ETHUSDT', 22570), ('SOLUSDT', 7492), ('ZECUSDT', 5306), ('XRPUSDT', 3797),
            ('BNBUSDT', 2695), ('NEARUSDT', 2530), ('HYPEUSDT', 1574), ('DOGEUSDT', 1083), ('UNIUSDT', 894),
            ('TRXUSDT', 823), ('ENAUSDT', 809), ('SUIUSDT', 726), ('STRKUSDT', 609), ('ADAUSDT', 568),
            ('LTCUSDT', 558), ('LINKUSDT', 551), ('TAOUSDT', 461), ('AVAXUSDT', 358), ('ASTERUSDT', 338),
            ('AAVEUSDT', 337), ('WLDUSDT', 333), ('TRUMPUSDT', 313), ('PUMPUSDT', 296), ('EDENUSDT', 235),
            ('INITUSDT', 225), ('XPLUSDT', 195), ('ONDOUSDT', 183), ('ATUSDT', 129), ('CKBUSDT', 121))
SYMBOLS = tuple(sym for sym, _ in UNIVERSE)


def _slip_tier(volume_musd):
    # Thinner books cost more: >= 1 bn/30 d 0.02 %, 300 m-1 bn 0.05 %, < 300 m 0.10 % per side.
    return .0002 if volume_musd >= 1000 else .0005 if volume_musd >= 300 else .0010


SLIPS = {sym: _slip_tier(v) for sym, v in UNIVERSE}
FEE, SLIP, RISK, RR = .00095, .0002, .005, 2.5  # SLIP = best tier; per symbol see SLIPS
MAX_OPEN, MAX_SAME_SIDE, NOTIONAL_CAP = 5, 3, .20
# Conservative PAPER funding: every USD-M settlement (00/08/16 UTC) crossed while a position is open is charged
# |0.01 %| of entry notional regardless of side (default Binance rate, never credited) — the bot never earns funding.
FUNDING_RATE, FUNDING_STEP = .0001, 8*3600000
SCAN_CONCURRENCY = 6
START = 10000.
STEP5 = 300000
runtime = {}
_task = None
_futures_retry_at = 0.0
_kline_cache = {}


def iso(ms):
    return datetime.fromtimestamp(ms/1000, timezone.utc).isoformat()


def initial():
    return dict(balance=START, equity=START, peak=START, max_drawdown_pct=0., count=0, wins=0,
                positions={}, seen={}, cooldown={}, trades=[], activated_at=None, last_cycle_at=None,
                funnel={s: dict(candles=0, base_signals=0, confirmed=0, entries=0, skipped={}) for s in SYMBOLS},
                build=BUILD)


def funding(p, now):
    """Funding charged for settlements in (opened, now]; 0 without a known open time or now."""
    opened = p.get('opened_ms')
    if opened is None or now is None or now <= opened:
        return 0.
    n = now//FUNDING_STEP-opened//FUNDING_STEP
    return n*p['entry_price']*p['qty']*FUNDING_RATE


def net(p, price, now=None):
    fill = price*(1-p['direction']*p.get('slip', SLIP))
    fees = (p['entry_price']+fill)*p['qty']*FEE+funding(p, now)
    return p['direction']*(fill-p['entry_price'])*p['qty']-fees, fill, fees


def _skip(s, sym, reason):
    f = s['funnel'].setdefault(sym, dict(candles=0, base_signals=0, confirmed=0, entries=0, skipped={}))
    f['skipped'][reason] = f['skipped'].get(reason, 0)+1


def _valid(q, now):
    return bool(q) and math.isfinite(q.get('price', float('nan'))) and q['price'] > 0 and 0 <= now-q['time'] <= 15000


def advance(state, quotes, analyses, now):
    """Pure state transition. quotes/analyses: {symbol: dict}. Analyses are new closed-candle scans."""
    s = copy.deepcopy(state)
    if s['activated_at'] is None:
        s['activated_at'] = now
    closed_now = set()
    for sym, p in list(s['positions'].items()):
        q = quotes.get(sym)
        if not _valid(q, now):
            continue
        price, side = q['price'], p['direction']
        stop = side*(price-p['stop_loss']) <= 0
        target = side*(price-p['take_profit']) >= 0
        if stop or target:
            pnl, fill, fees = net(p, price, now)
            t = dict(id=p['id'], symbol=sym, side=p['side'], setup='LH_WHALE_MULTI', entry_price=p['entry_price'],
                     exit_price=fill, qty=p['qty'], pnl=pnl, fees=fees, funding=funding(p, now), reason='STOP LOSS' if stop else 'TAKE PROFIT',
                     opened_at=p['opened_at'], closed_at=iso(now), futures_provider=p.get('futures_provider'))
            s['balance'] += pnl; s['count'] += 1; s['wins'] += int(pnl > 0)
            s['trades'].insert(0, t); s['trades'] = s['trades'][:500]
            del s['positions'][sym]
            s['cooldown'][sym] = now+(20 if pnl < 0 else 5)*60000
            closed_now.add(sym)
    for sym in SYMBOLS:
        a = analyses.get(sym)
        if not a:
            continue
        stamp = a['candle']
        if stamp <= s['seen'].get(sym, 0):
            continue
        s['seen'][sym] = stamp
        f = s['funnel'].setdefault(sym, dict(candles=0, base_signals=0, confirmed=0, entries=0, skipped={}))
        f['candles'] += 1
        if a.get('base_signal'):
            f['base_signals'] += 1
        if a.get('signal') not in ('LONG', 'SHORT'):
            if a.get('base_signal'):
                _skip(s, sym, 'futures_not_3of3' if a.get('data_status') == 'available' else 'futures_unavailable')
            continue
        f['confirmed'] += 1
        q = quotes.get(sym)
        side = 1 if a['signal'] == 'LONG' else -1
        same = sum(1 for p in s['positions'].values() if p['direction'] == side)
        if sym in s['positions'] or sym in closed_now:
            _skip(s, sym, 'symbol_busy'); continue
        if not _valid(q, now):
            _skip(s, sym, 'no_quote'); continue
        if stamp < s['activated_at'] or not 0 <= now-stamp <= 120000:
            _skip(s, sym, 'late'); continue
        if now < s['cooldown'].get(sym, 0):
            _skip(s, sym, 'cooldown'); continue
        if same >= MAX_SAME_SIDE:
            _skip(s, sym, 'max_same_side'); continue
        ok, mult = risk_guard.gate(s, s['balance'], now, data_ok=True, open_positions=len(s['positions']),
                                   max_positions=MAX_OPEN, peak=s.get('peak'))
        if not ok:
            _skip(s, sym, 'risk_guard:'+str(s['risk_guard'].get('last_decision'))); continue
        slip = SLIPS.get(sym, .0010)
        entry = q['price']*(1+side*slip); stop = float(a['stop'])
        if not side*(entry-stop) > 0:
            _skip(s, sym, 'stop_wrong_side'); continue
        stopfill = stop*(1-side*slip)
        loss = -side*(stopfill-entry)+FEE*(entry+stopfill)
        used = sum(p['entry_price']*p['qty'] for p in s['positions'].values())
        cap = max(0., min(s['balance']*NOTIONAL_CAP, s['balance']-used))
        qty = min(s['balance']*RISK*mult/loss, cap/entry)
        if not qty > 0:
            _skip(s, sym, 'no_notional_left'); continue
        exitfill = (RR*loss+side*entry+FEE*entry)/(side-FEE)
        target = exitfill/(1-side*slip)
        s['positions'][sym] = dict(id=f'{sym}-{stamp}', symbol=sym, side=a['signal'], direction=side,
                                   entry_price=entry, entry_market=q['price'], qty=qty, stop_loss=stop,
                                   take_profit=target, risk_usdt=qty*loss, opened_at=iso(now), opened_ms=now, signal_candle=stamp,
                                   futures_provider=a.get('futures_provider'), risk_mult=mult, slip=slip)
        paper_stop_policy.apply(s['positions'][sym], FEE, slip)
        f['entries'] += 1
    unreal = 0.
    marked = True
    for sym, p in s['positions'].items():
        q = quotes.get(sym)
        if _valid(q, now):
            unreal += net(p, q['price'], now)[0]
        else:
            marked = False
    if marked:
        s['equity'] = s['balance']+unreal
        s['peak'] = max(s['peak'], s['equity'])
        s['max_drawdown_pct'] = max(s['max_drawdown_pct'], 100*(s['peak']-s['equity'])/s['peak'])
        s['risk_guard'] = risk_guard.update(s.get('risk_guard'), s['equity'], s['peak'], now)
    s['last_cycle_at'] = iso(now)
    return s


# ---------------------------------------------------------------- persistence
def init_db(url):
    from swing_paper import connect
    with connect(url) as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS lh_whale_multi_state (id INTEGER PRIMARY KEY, state JSONB NOT NULL)')
        conn.execute('CREATE TABLE IF NOT EXISTS lh_whale_multi_trades (id TEXT PRIMARY KEY, trade JSONB NOT NULL)')
        conn.execute('INSERT INTO lh_whale_multi_state VALUES (1,%s::jsonb) ON CONFLICT DO NOTHING', (json.dumps(initial()),))


def tick(url, quotes, analyses, now):
    from swing_paper import connect
    with connect(url) as conn:
        state = conn.execute('SELECT state FROM lh_whale_multi_state WHERE id=1 FOR UPDATE').fetchone()[0]
        if state.get('last_cycle_at') and state['last_cycle_at'] >= iso(now):
            return state
        before = state['count']
        state = advance(state, quotes, analyses, now)
        for t in state['trades'][:state['count']-before]:
            conn.execute('INSERT INTO lh_whale_multi_trades VALUES (%s,%s::jsonb) ON CONFLICT (id) DO NOTHING',
                         (t['id'], json.dumps(t)))
        conn.execute('UPDATE lh_whale_multi_state SET state=%s::jsonb WHERE id=1', (json.dumps(state),))
    return state


# ---------------------------------------------------------------- market data
async def _klines(core, sym, interval, minutes, now, limit=250):
    step = minutes*60000
    key = (sym, interval)
    bucket = now//step
    cached = _kline_cache.get(key)
    if cached and cached[0] == bucket:
        return closed(cached[1], minutes, now)
    raw = await core.get_klines(sym, interval, limit)
    rows = closed(raw, minutes, now)  # validate before caching; a bad response is refetched
    _kline_cache[key] = (bucket, raw)
    return rows


async def _binance_stats(client, sym):
    async def get(path):
        r = await client.get('https://fapi.binance.com/futures/data/'+path, params=dict(symbol=sym, period='5m', limit=8))
        r.raise_for_status(); data = r.json()
        if not isinstance(data, list):
            raise ValueError('Neplatná odpověď futures API')
        return data
    return await asyncio.gather(*(get(p) for p in ('openInterestHist', 'topLongShortPositionRatio', 'takerlongshortRatio')))


async def _okx_stats(client, sym, stamp):
    inst = sym[:-4]+'-USDT-SWAP'

    async def get(path):
        r = await client.get(lh_okx_data.BASE+path, params=dict(instId=inst, period='5m', limit=8))
        r.raise_for_status(); data = r.json()
        if not isinstance(data, dict) or data.get('code') != '0':
            raise ValueError('OKX statistics request rejected')
        return data.get('data')
    rows = await asyncio.gather(*(get(p) for p in lh_okx_data.PATHS))
    return lh_okx_data.normalize(*rows, stamp)


async def analyze_symbol(core, client, sym, now=None):
    """Same decision as lh_whale.analyze (local path) for one symbol; futures only when needed."""
    global _futures_retry_at
    now = now or int(time.time()*1000)
    c5 = await _klines(core, sym, '5m', 5, now, limit=60)  # lh_sweep needs 55 closed 5m bars (no EMA on 5m)
    c15 = await _klines(core, sym, '15m', 15, now)
    c1h = await _klines(core, sym, '1h', 60, now)
    stamp = int(c5[-1][6])+1
    sig = signal_from_closed_candles([float(r[2]) for r in c5], [float(r[3]) for r in c5], [float(r[4]) for r in c5],
                                     [float(r[5]) for r in c5], [float(r[4]) for r in c15], [float(r[4]) for r in c1h],
                                     stop_atr=2., rr=RR)
    result = dict(symbol=sym, candle=stamp, signal='WAIT', base_signal=bool(sig),
                  reason='Čekám na sweep + reclaim + 15m/1h trend + volume')
    if not sig:
        return result
    stats, provider = None, 'binance'
    if time.monotonic() >= _futures_retry_at:
        try:
            stats = await _binance_stats(client, sym)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (403, 451):
                raise
            _futures_retry_at = time.monotonic()+900
    if stats is None:
        provider = 'okx'
        try:
            stats = await _okx_stats(client, sym, stamp)
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
            result.update(reason='Futures potvrzení není dostupné', data_status='blocked', futures_provider='unavailable')
            return result
    f = futures_confirmation(*stats, stamp, sig.side)
    f['provider'] = provider
    result.update(data_status='available', futures_provider=provider, futures=f, stop=sig.stop,
                  reason=sig.reason+'; futures potvrzení '+str(f['score'])+'/3')
    if f['score'] == 3:
        result['signal'] = sig.side
    return result


async def worker(core):
    ready = False
    done = {}
    async with httpx.AsyncClient(timeout=8) as client:
        while True:
            try:
                if not ready:
                    await asyncio.to_thread(init_db, core.DATABASE_URL); ready = True
                now = int(time.time()*1000)
                stamp = now//STEP5*STEP5
                analyses = {}
                if now-stamp >= 3000:  # let the exchange publish the closed candle
                    sem = asyncio.Semaphore(SCAN_CONCURRENCY)

                    async def scan(sym):
                        async with sem:
                            try:
                                a = await asyncio.wait_for(analyze_symbol(core, client, sym), timeout=20)
                                if a['candle'] == stamp:
                                    analyses[sym] = a; done[sym] = stamp
                                runtime.setdefault('data_error', {}).pop(sym, None)
                            except Exception as exc:
                                runtime.setdefault('data_error', {})[sym] = type(exc).__name__+': '+str(exc)
                                if now-stamp > 120000:
                                    done[sym] = stamp  # entry window over; stop retrying this candle
                    await asyncio.gather(*(scan(sym) for sym in SYMBOLS if done.get(sym) != stamp))
                state = runtime.get('state') or {}
                need = set((state.get('positions') or {}).keys()) | {k for k, a in analyses.items() if a.get('signal') in ('LONG', 'SHORT')}
                quotes = {}
                for sym in need:
                    try:
                        price = float(await asyncio.wait_for(core.get_live_price(sym, max_age=1), timeout=6))
                        quotes[sym] = dict(price=price, time=int(time.time()*1000))
                    except Exception as exc:
                        runtime.setdefault('data_error', {})[sym] = 'quote '+type(exc).__name__
                s = await asyncio.to_thread(tick, core.DATABASE_URL, quotes, analyses, int(time.time()*1000))
                runtime.update(state=s, quotes=quotes, last_error=None,
                               last_analyses={**runtime.get('last_analyses', {}), **analyses})
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                runtime['last_error'] = type(exc).__name__+': '+str(exc)
                print(BOT, type(exc).__name__, flush=True)
            await asyncio.sleep(5)


def snapshot():
    s = runtime.get('state')
    return dict(bot=BOT, mode='PAPER', build=BUILD, enabled=os.getenv('LH_WHALE_MULTI_ENABLED') == '1',
                running=_task is not None and not _task.done(), symbols=list(SYMBOLS),
                costs=dict(fee_per_side=FEE, slip_per_side=SLIPS, funding_per_8h=FUNDING_RATE), max_open=MAX_OPEN, max_same_side=MAX_SAME_SIDE,
                balance=s['balance'] if s else None, equity=s['equity'] if s else None,
                net_pnl=s['balance']-START if s else None, trades_count=s['count'] if s else 0,
                win_rate=100*s['wins']/s['count'] if s and s['count'] else None,
                positions=list((s or {}).get('positions', {}).values()), trades=s['trades'][:50] if s else [],
                funnel=(s or {}).get('funnel'), max_drawdown_pct=(s or {}).get('max_drawdown_pct'),
                last_cycle_at=(s or {}).get('last_cycle_at'), last_error=runtime.get('last_error'),
                data_error=runtime.get('data_error') or {})


def install(app, core):
    from fastapi.responses import JSONResponse

    @app.get('/lh-whale-multi/status')
    async def status():
        return JSONResponse(snapshot(), headers={'Cache-Control': 'no-store'})

    if os.getenv('LH_WHALE_MULTI_ENABLED') != '1':
        return

    @app.on_event('startup')
    async def start():
        global _task
        if _task is None or _task.done():
            _task = asyncio.create_task(worker(core))

    @app.on_event('shutdown')
    async def stop():
        if _task:
            _task.cancel()
            try:
                await _task
            except asyncio.CancelledError:
                pass
