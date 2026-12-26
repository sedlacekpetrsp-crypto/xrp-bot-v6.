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


def missed_events(signals, now, why):
    """Signal ids of a tick V4 did not process: recorded as SIGNAL_MISSED (UNKNOWN), not as a no-fill."""
    out = []
    for k, g in sorted((signals or {}).items()):
        if not g or not int(g.get('side', 0)): continue
        close = int(g['close'])
        out.append(dict(id=f'{k}:{close}:signal', kind='SIGNAL_MISSED', symbol=k, at=now, signal_id=f'{k}:{close}',
                        side=int(g['side']), v4_outcome='UNKNOWN_' + why, terminal=False, opened=False))
    return out


def initial():
    s = v2.initial()
    s.update(build=BUILD, universe=[], universe_meta={}, universe_from=None, opportunities=0)
    return s


def exit_policy(p, q, net_bps, funding_ok, sig, loss, funding_crossed):
    """Pure V4 exit decision on a reachable observation (q.at > filled_at, depth and age already
    checked by v2.advance). Returns a reason or None. Order = protocol priority.
    funding_ok = verified in this tick AND no earlier gap/crossing (Dot #186 MAJOR 2)."""
    last = p.get('last_obs_at')
    if last is not None: p['stale_gap_ms'] = max(p.get('stale_gap_ms', 0), q['at']-last)
    p['last_obs_at'] = q['at']
    if funding_ok:   # MFE/MAE audit before any exit, only with verified costs
        p['mfe_bps'] = max(p.get('mfe_bps', net_bps), net_bps); p['mae_bps'] = min(p.get('mae_bps', net_bps), net_bps)
    if loss <= -v2.STOP: return 'R1_STOP'
    if funding_crossed or q['at'] >= p['funding_boundary']-R4_LEAD_MS: return 'R4_FUNDING'
    if q['at'] >= p.get('filled_at', p['entry_at'])+R5_FUSE_MS: return 'R5_FUSE'
    if funding_ok and p['mfe_bps'] >= R2_ACTIVATE_BPS and net_bps <= max(R2_FLOOR_BPS, R2_GIVEBACK*p['mfe_bps']): return 'R2_TRAIL'
    # R3 only on a confirmed NEW signal: newer bar, candles received after its close, quote after receipt.
    if sig and int(sig['close']) > p.get('r3_seen', p['signal_close']) and not (
            isinstance(sig.get('received_at'), int) and sig['received_at'] >= int(sig['close']) and q['at'] > sig['received_at']):
        p['r3_missing'] = p.get('r3_missing', 0)+1   # unconfirmed new bar: never treated as 0
    if sig and isinstance(sig.get('received_at'), int):
        close = int(sig['close'])
        if close > p.get('r3_seen', p['signal_close']) and sig['received_at'] >= close and q['at'] > sig['received_at']:
            p['r3_seen'] = close
            side = int(sig['side'])
            if side == -p['side']: return 'R3_REVERSAL'
            if side == 0 and funding_ok and net_bps <= 0: return 'R3_FADE'
    return None


def advance(state, quotes, signals, funding, now, exits_only=False, fill_at=None, v3_outcomes=None):
    s = copy.deepcopy(state)
    if s.get('build') != BUILD: raise ValueError('State version mismatch')
    if not s.get('universe'): return s, []
    ledger = []
    if not exits_only and now > s.get('last_tick', 0):
        # Opportunity ledger (protocol §1/§5): every new non-zero signal in the entry window gets a
        # PIT signal_id event, whether or not V4 fills it (A_all denominator; unfilled counts as 0).
        for k in sorted(signals):
            g = signals[k]
            if not g or k not in s['universe'] or not int(g.get('side', 0)): continue
            close = int(g['close'])
            if close != now//v2.STEP*v2.STEP or not 2000 <= now-close <= v2.ENTRY_WINDOW or close <= s['last_signal'].get(k, 0): continue
            rq = quotes.get(k) or {}
            ledger.append(dict(id=f'{k}:{close}:signal', kind='SIGNAL', symbol=k, at=now, signal_id=f'{k}:{close}',
                               side=int(g['side']), received_at=g.get('received_at'), source='V3_FULL_TICK',
                               quote_time=rq.get('time'), bid=rq.get('bidPrice'), ask=rq.get('askPrice'),
                               v3_outcome=(v3_outcomes or {}).get(k, 'UNKNOWN') if v3_outcomes is not None else 'UNKNOWN'))
        s['opportunities'] = s.get('opportunities', 0)+len(ledger)
    s, events = v2.advance(dict(s, build=v2.BUILD), quotes, signals, funding, now, symbols=s['universe'], build=v2.BUILD,
                           exits_only=exits_only, fill_at=fill_at, exit_policy=exit_policy, hold=R5_FUSE_MS)
    s['build'] = BUILD
    out = s.get('last_tick_outcomes') or {}
    for e in ledger:
        e['v4_outcome'] = out.get(e['symbol'], 'not_evaluated')
        e['opened'] = e['v4_outcome'] == 'OPEN'
        e['terminal'] = e['v4_outcome'] != 'no_valid_quote'   # no quote: same bar may retry
    return s, ledger+events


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
        s.update(universe=list(src[0]['universe']), universe_meta=src[0].get('universe_meta') or {},
                 universe_from=f"{v3.BUILD} universe_at={src[0].get('universe_at')}")
        conn.execute(f'UPDATE {STATE_TABLE} SET state=%s::jsonb WHERE id=1', (json.dumps(s, allow_nan=False),))
        return s


SIGNAL_UPSERT = (f"INSERT INTO {EVENT_TABLE} AS t VALUES (%s,%s::jsonb) ON CONFLICT (id) DO UPDATE SET event = "
                 f"CASE WHEN (t.event->>'terminal')::bool THEN t.event || jsonb_build_object('late_attempts', COALESCE((t.event->>'late_attempts')::int,0)+1) "
                 f"ELSE EXCLUDED.event || jsonb_build_object('attempts', COALESCE((t.event->>'attempts')::int,1)+1, 'first_at', COALESCE(t.event->'first_at', t.event->'at')) END")


def commit_tick(url, quotes, signals, funding, now, exits_only=False, v3_outcomes=None, extra_events=()):
    with v2.connect(url) as conn:
        row = conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1 FOR UPDATE').fetchone()
        if not row: raise ValueError('Missing PAPER account')
        wall = int(time.time()*1000)
        quotes = v2.inputs_at_commit(quotes, now, wall, exits_only)
        s, events = advance(row[0], quotes, signals, funding, now, exits_only=exits_only, fill_at=wall, v3_outcomes=v3_outcomes)
        for e in list(extra_events)+events:
            # Dot #186 MAJOR 1: one SIGNAL row per signal_id; a retry in the same bar updates it
            # (attempts, final outcome) instead of a duplicate key rolling back a valid OPEN.
            sql = SIGNAL_UPSERT if e['kind'] in ('SIGNAL', 'SIGNAL_MISSED') else f'INSERT INTO {EVENT_TABLE} VALUES (%s,%s::jsonb)'
            conn.execute(sql, (e['id'], json.dumps(e, allow_nan=False)))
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

    # Dot #186 MAJOR 3: V3 never waits for V4. V3 calls a non-blocking sink; a bounded queue (2)
    # drops the OLDEST tick and records its non-zero signal ids as SIGNAL_MISSED (never as no-fill 0).
    queue = asyncio.Queue(maxsize=QUEUE_SIZE); missed = []
    def on_v3_full_tick(quotes, signals, funding, now, v3_state=None):
        item = (quotes, signals, funding, now, (v3_state or {}).get('last_tick_outcomes'))
        if queue.full():
            old = queue.get_nowait()
            missed.extend(missed_events(old[1], old[3], 'V4_QUEUE_FULL'))
            runtime['hook_dropped'] = runtime.get('hook_dropped', 0)+1
        queue.put_nowait(item)

    async def consume():
        while True:
            quotes, signals, funding, now, v3o = await queue.get()
            extra = list(missed); missed.clear()
            try:
                st = await asyncio.to_thread(commit_tick, url, quotes, signals, funding, now, False, v3o, extra)
                v2.publish_state(runtime, st, status='RUNNING', last_error=None, verified_at=int(time.time()*1000))
            except asyncio.CancelledError: raise
            except Exception as exc:
                missed.extend(extra+missed_events(signals, now, 'V4_COMMIT_FAILED'))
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

    @app.get(STATUS_PATH)
    async def status():
        s = runtime.get('state'); fresh = 0 <= int(time.time()*1000)-runtime['verified_at'] < 90000
        return JSONResponse(dict(build=BUILD, protocol=PROTOCOL, mode='EXPERIMENTAL_PAPER_UNVALIDATED', orders_enabled=False,
                                 universe_size=len((s or {}).get('universe') or []), healthy=bool(fresh and runtime['status'] == 'RUNNING'),
                                 status=runtime['status'], last_error=runtime['last_error'], verified_at=runtime['verified_at'], account=s,
                                 exit_monitor={k: runtime.get(k) for k in ('exit_verified_at', 'exit_error', 'exit_cycle_ms', 'exit_funding_missing', 'exit_quote_missing')},
                                 accounting_provisional=v2.account_provisional(s), unresolved_quarantine_pnl=v2.quarantine_pnl(s),
                                 quarantine=v2.quarantine_stats(s), hook_dropped=runtime.get('hook_dropped', 0),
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
