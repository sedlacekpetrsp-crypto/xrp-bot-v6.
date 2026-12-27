"""SPOT-LED MULTI 5m V4_ADAPTIVE_EXIT - experimental forward PAPER account (no real orders).

Frozen protocol: research/spot_led_adaptive_exit_protocol.md rev 3a (5371d8c5). Same entries as V3
(same frozen universe and signals, received from V3's full tick, no extra provider requests for entries);
autonomous slots and cash; exits by realizable net P/L and signal evolution instead of a fixed 15 min:
  R1 stop = V3 stop (price -1 % before fees), R2 trailing on net (activation MFE >= +30 bp, exit when
  net <= max(+10, 0.5*MFE)), R3 confirmed signal reversal/fade, R4 funding boundary - 120 s,
  R5 emergency fuse 4 h from fill (not a target). Exits never wait for funding (quarantine instead).
V2/V3 are unchanged (V3 only calls a registered hook after its own commit).
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
import time

from research import spot_led_forward as v2
from research import spot_led_forward_v3 as v3

BUILD = 'SPOT_LED_MULTI_5M_FORWARD_V4_ADAPTIVE'
STATE_TABLE = 'spot_led_multi_forward_v4_adaptive_state'
EVENT_TABLE = 'spot_led_multi_forward_v4_adaptive_events'
STATUS_PATH, TRADES_PATH = '/spot-led-v4/status', '/spot-led-v4/trades'
TITLE = 'SPOT-LED MULTI 5m · V4 · adaptivní výstup'
PROTOCOL = 'research/spot_led_adaptive_exit_protocol.md rev 3a @ 5371d8c5'

# Frozen thresholds (protocol §3). Do not tune.
R2_ACTIVATE_BPS, R2_FLOOR_BPS, R2_GIVEBACK = 30., 10., .5
R4_LEAD_MS = 120_000
R5_FUSE_MS = 4*3600_000


QUEUE_SIZE = 2


def initial():
    s = v2.initial()
    s.update(build=BUILD, universe=[], universe_meta={}, universe_from=None, opportunities=0)
    return s


def exit_policy(p, q, net_bps, funding_ok, sig, loss, funding_crossed):
    """Pure V4 exit decision on a reachable observation (q.at > filled_at, depth and age already
    checked by v2.advance). Returns a reason or None. Order = protocol priority.
    funding_ok = verified in this tick AND no earlier gap/crossing (Dot #186 MAJOR 2)."""
    last = p.get('last_obs_at', p.get('filled_at', p['entry_at']))   # gap measured from the fill (Dot #186 R2 MINOR)
    p['stale_gap_ms'] = max(p.get('stale_gap_ms', 0), q['at']-last)
    p['last_obs_at'] = q['at']
    if funding_ok:   # MFE/MAE audit before any exit, only with verified costs
        p['mfe_bps'] = max(p.get('mfe_bps', net_bps), net_bps); p['mae_bps'] = min(p.get('mae_bps', net_bps), net_bps)
    if loss <= -v2.STOP: return 'R1_STOP'
    if funding_crossed or q['at'] >= p['funding_boundary']-R4_LEAD_MS: return 'R4_FUNDING'
    if q['at'] >= p.get('filled_at', p['entry_at'])+R5_FUSE_MS: return 'R5_FUSE'
    if funding_ok and p['mfe_bps'] >= R2_ACTIVATE_BPS and net_bps <= max(R2_FLOOR_BPS, R2_GIVEBACK*p['mfe_bps']): return 'R2_TRAIL'
    # R3 on a persisted confirmed NEW signal (pending_r3, stored by advance independent of the
    # exit watermark), evaluated on the first reachable quote after its receipt (Dot #186 R2).
    pend = p.get('pending_r3')
    if pend and q['at'] > pend['received_at']:
        p['r3_seen'] = pend['close']; p.pop('pending_r3')
        if pend['side'] == -p['side']: return 'R3_REVERSAL'
        if pend['side'] == 0 and funding_ok and net_bps <= 0: return 'R3_FADE'
    return None


def note_signals(s, signals, now):
    """Persist confirmed new bars for held positions (pending_r3) and count bars that stay
    unconfirmed (r3_missing, at most once per bar; undone if the bar is confirmed later in the
    same entry window), regardless of whether this tick may still run exits."""
    close_now = now//v2.STEP*v2.STEP
    if not 2000 <= now-close_now <= v2.ENTRY_WINDOW: return
    for k, p in s['positions'].items():
        if close_now <= p['signal_close'] or close_now <= p.get('r3_bar_checked', 0): continue
        g = (signals or {}).get(k)
        ok = bool(g) and int(g['close']) == close_now and isinstance(g.get('received_at'), int) and g['received_at'] >= close_now
        if not ok:
            if p.get('r3_missing_bar') != close_now:
                p['r3_missing'] = p.get('r3_missing', 0)+1; p['r3_missing_bar'] = close_now
            continue
        if p.get('r3_missing_bar') == close_now: p['r3_missing'] -= 1; p.pop('r3_missing_bar')
        p['r3_bar_checked'] = close_now
        if close_now > p.get('r3_seen', p['signal_close']):
            p['pending_r3'] = dict(close=close_now, side=int(g['side']), received_at=int(g['received_at']))


def advance(state, quotes, signals, funding, now, exits_only=False, fill_at=None):
    s = copy.deepcopy(state)
    if s.get('build') != BUILD: raise ValueError('State version mismatch')
    if not s.get('universe'): return s, []
    if not exits_only and now > s.get('last_tick', 0): note_signals(s, signals, now)
    s, events = v2.advance(dict(s, build=v2.BUILD), quotes, signals, funding, now, symbols=s['universe'], build=v2.BUILD,
                           exits_only=exits_only, fill_at=fill_at, exit_policy=exit_policy, hold=R5_FUSE_MS)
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


def adopt_universe(url):
    """Copy V3's frozen universe once (read-only on V3); V4 never re-selects."""
    with v2.connect(url) as conn:
        row = conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1 FOR UPDATE').fetchone()
        s = row[0]
        if s.get('universe'): return s
        src = conn.execute(f'SELECT state FROM {v3.STATE_TABLE} WHERE id=1').fetchone()
        if not src or not src[0].get('universe'): return s
        now = int(time.time()*1000)
        s.update(universe=list(src[0]['universe']), universe_meta=src[0].get('universe_meta') or {},
                 universe_from=f"{v3.BUILD} universe_at={src[0].get('universe_at')}",
                 # Immutable pilot calendar anchor (protocol §5): next UTC midnight after adoption.
                 pilot_start=(now//86_400_000+1)*86_400_000, protocol=PROTOCOL)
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
        if not exits_only and s.get('last_tick') == now:
            events = v2.ledger_events(row[0], s, signals, quotes, now, set(s['universe']), 'V4')+events
        events = events+v2.nav_event(s, now, 'V4')
        v2.insert_events(conn, EVENT_TABLE, events)
        s['rev'] = int(row[0].get('rev', 0))+1
        conn.execute(f'UPDATE {STATE_TABLE} SET state=%s::jsonb WHERE id=1', (json.dumps(s, allow_nan=False),))
    return s


async def legs_from_state(st):
    meta = st.get('universe_meta') or {}
    return {k: (meta[k]['inst'], {a: meta[k][a] for a in ('ct', 'lot', 'min')}) for k in st['positions'] if k in meta}


def install(app, core):
    from fastapi.responses import JSONResponse, HTMLResponse
    runtime = {'status': 'STARTING', 'last_error': None, 'state': None, 'verified_at': 0}; tasks = []
    url = getattr(core, 'DATABASE_URL', None)

    # Dot #186 MAJOR 3: V3 never waits for V4 (non-blocking sink, bounded queue dropping the oldest).
    # Completeness is judged offline against V3's own durable SIGNAL ledger: a V3 signal without a V4
    # row is UNKNOWN for the V4 leg (never a no-fill 0). No unbounded in-memory backlog.
    queue = asyncio.Queue(maxsize=QUEUE_SIZE)
    def on_v3_full_tick(quotes, signals, funding, now, v3_state=None):
        if queue.full():
            queue.get_nowait(); runtime['hook_dropped'] = runtime.get('hook_dropped', 0)+1
        queue.put_nowait((quotes, signals, funding, now))

    async def consume():
        while True:
            quotes, signals, funding, now = await queue.get()
            try:
                st = await asyncio.to_thread(commit_tick, url, quotes, signals, funding, now)
                v2.publish_state(runtime, st, status='RUNNING', last_error=None, verified_at=int(time.time()*1000))
            except asyncio.CancelledError: raise
            except Exception as exc:
                runtime['commit_failed'] = runtime.get('commit_failed', 0)+1
                runtime.update(status='WAIT_DATA_OR_DB', last_error=type(exc).__name__)

    @app.on_event('startup')
    async def start():
        if os.getenv('RENDER_SERVICE_ID') != v2.SERVICE or not url:
            runtime['status'] = 'DISABLED_OTHER_SERVICE_OR_NO_DB'; return
        async def boot():
            while True:
                try:
                    await asyncio.to_thread(init_db, url)
                    st = await asyncio.to_thread(adopt_universe, url)
                    if st.get('universe'):
                        v2.publish_state(runtime, st, status='WAITING_FOR_V3_TICK')
                        break
                    runtime.update(status='WAIT_V3_UNIVERSE')
                except asyncio.CancelledError: raise
                except Exception as exc: runtime.update(status='WAIT_DATA_OR_DB', last_error=type(exc).__name__)
                await asyncio.sleep(20)
            v3.FULL_TICK_HOOKS.append(on_v3_full_tick)
            tasks.append(asyncio.create_task(consume()))
            await v2.independent_exit_loop(runtime, url, lambda client, st: legs_from_state(st), read=read_state, commit=commit_tick)
        tasks.append(asyncio.create_task(boot()))

    @app.on_event('shutdown')
    async def stop():
        if on_v3_full_tick in v3.FULL_TICK_HOOKS: v3.FULL_TICK_HOOKS.remove(on_v3_full_tick)
        for t in tasks: await v2.stop_task(t)

    @app.get(TRADES_PATH)
    async def trades():
        if runtime['status'] == 'DISABLED_OTHER_SERVICE_OR_NO_DB':
            return HTMLResponse(v2.trades_html([], None, title=TITLE, status_path=STATUS_PATH), headers={'Cache-Control': 'no-store'})
        try:
            state, events, at = await asyncio.to_thread(v2.trades_snapshot, url, STATE_TABLE, EVENT_TABLE)
        except Exception:
            return HTMLResponse('<!doctype html><meta charset="utf-8"><p>Obchody jsou dočasně nedostupné (databáze).</p><p><a href="/">Zpět</a></p>',
                                status_code=503, headers={'Cache-Control': 'no-store'})
        return HTMLResponse(v2.trades_html(events, state, title=TITLE, status_path=STATUS_PATH, snapshot_at=at), headers={'Cache-Control': 'no-store'})

    @app.get('/spot-led-v4/monitor')
    async def pilot_monitor():
        # Read-only interim data-quality monitor (no performance, no verdict) for scheduled checks.
        from research import spot_led_v4_evaluate as ev
        if runtime['status'] == 'DISABLED_OTHER_SERVICE_OR_NO_DB':
            return JSONResponse(dict(status='DISABLED'), headers={'Cache-Control': 'no-store'})
        try:
            st = await asyncio.to_thread(read_state, url)
            if not st.get('pilot_start'): return JSONResponse(dict(status='NOT_STARTED'), headers={'Cache-Control': 'no-store'})
            v3e = await asyncio.to_thread(ev.load, url, v3.EVENT_TABLE); v4e = await asyncio.to_thread(ev.load, url, EVENT_TABLE)
            fresh = 0 <= int(time.time()*1000)-runtime['verified_at'] < 90000
            out = ev.monitor(v3e, v4e, int(st['pilot_start']), int(time.time()*1000),
                             dict(healthy=bool(fresh and runtime['status'] == 'RUNNING')))
            return JSONResponse(out, headers={'Cache-Control': 'no-store'})
        except Exception as exc:
            return JSONResponse(dict(status='STOP', reasons=[f'monitor error {type(exc).__name__}']), status_code=503,
                                headers={'Cache-Control': 'no-store'})

    @app.get(STATUS_PATH)
    async def status():
        s = runtime.get('state'); fresh = 0 <= int(time.time()*1000)-runtime['verified_at'] < 90000
        return JSONResponse(dict(build=BUILD, protocol=PROTOCOL, mode='EXPERIMENTAL_PAPER_UNVALIDATED', orders_enabled=False,
                                 universe_size=len((s or {}).get('universe') or []), healthy=bool(fresh and runtime['status'] == 'RUNNING'),
                                 status=runtime['status'], last_error=runtime['last_error'], verified_at=runtime['verified_at'], account=s,
                                 exit_monitor={k: runtime.get(k) for k in ('exit_verified_at', 'exit_error', 'exit_cycle_ms', 'exit_funding_missing', 'exit_quote_missing')},
                                 accounting_provisional=v2.account_provisional(s), unresolved_quarantine_pnl=v2.quarantine_pnl(s),
                                 funding_diag=v2.FUNDING_DIAG, capture_diag_v3_shared=v2.capture_summary('v3'),
                                 quarantine=v2.quarantine_stats(s), hook_dropped=runtime.get('hook_dropped', 0), commit_failed=runtime.get('commit_failed', 0),
                                 limitations='Entries identical to V3 (same signals, own slots/cash); exits R1-R5 per frozen protocol. Paper only, not validated.'),
                            headers={'Cache-Control': 'no-store'})


CARD = '''<div class="card" id="spotLedV4"><h3>SPOT-LED MULTI 5m · V4 · adaptivní výstup · experimentální PAPER</h3>
<p>Stejné vstupy jako V3, výstup podle čistého zisku a signálu (bez pevných 15 min) · počáteční virtuální účet 10 000 USDT · bez skutečných objednávek.</p>
<p id="spotLedV4Info">Čekám na ověření dat…</p><p id="spotLedV4Q"></p><a href="/spot-led-v4/trades">Seznam obchodů</a> · <a href="/spot-led-v4/status">Technický detail</a></div>
<script>(()=>{let seq=0;async function refresh(){let my=++seq;let e=document.getElementById('spotLedV4Info'),g=document.getElementById('spotLedV4Q');try{let r=await fetch('/spot-led-v4/status',{cache:'no-store'});let d=await r.json();if(my!==seq)return;let a=d.account;if(!a||!d.healthy){e.textContent='Čeká / neověřený stav dat';if(g)g.textContent='';return;}let n=v=>Number(v).toLocaleString('cs-CZ',{maximumFractionDigits:2});let day=a.daily[new Date().toISOString().slice(0,10)];e.textContent=(a.halted?'Pozastaveny nové vstupy':'Běží PAPER')+' · otevřeno '+Object.keys(a.positions).length+' · uzavřeno dnes (UTC) '+(day?day.closed:0)+' · celkem '+a.trades+(a.incomplete_cost_trades?' (karanténa '+a.incomplete_cost_trades+')':'')+' · čisté P/L (bez karantény) '+n(a.net_pnl)+' USDT';'''+v2.QUARANTINE_JS+'''}catch(x){if(my!==seq)return;e.textContent='Stav nedostupný';}}refresh();setInterval(()=>{if(!document.hidden)refresh()},20000)})();</script>'''


def enhance(html):
    if 'id="spotLedV4"' in html: return html
    marker = '<div class="card muted" id="health">'
    return html.replace(marker, CARD+marker, 1) if marker in html else html.replace('</body>', CARD+'</body>', 1)
