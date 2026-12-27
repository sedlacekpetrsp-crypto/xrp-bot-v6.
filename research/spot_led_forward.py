"""Experimental PAPER only. Public GET data, observed quotes, no order API.
Not a claim of profitability or achieved cadence.

V2_OKX (2026-12-25): identical signal thresholds, sizing, fees and risk limits as V1,
but the perpetual leg (quotes, 5m candles, funding schedule) comes from OKX USDT
linear swaps, because Binance USD-M futures returned no data on the Render host
(V1: 0/12 fresh quotes, 0 trades). Binance spot remains the signal source. Separate
account/tables; the V1 account is left untouched. Funding uncertainty quarantines
the affected trade only (excluded from net P/L); entries halt only on drawdown.
"""
from __future__ import annotations

import asyncio
import contextvars
import copy
import json
import math
import os
import time
from datetime import datetime, timezone

SYMBOLS = ('BTCUSDT','ETHUSDT','XRPUSDT','SOLUSDT','BNBUSDT','DOGEUSDT','ADAUSDT','LTCUSDT','LINKUSDT','AVAXUSDT','SUIUSDT','BCHUSDT')
STEP, HOLD, ENTRY_WINDOW, MAX_QUOTE_AGE = 300_000, 900_000, 75_000, 25_000
FEE, ADVERSE, STOP = .00095, .0002, .01
MAX_POSITIONS, ALLOCATION, MAX_GROSS, MAX_DD = 10, .02, .20, .02
START_CASH = 10000.
BUILD = 'SPOT_LED_MULTI_5M_FORWARD_V2_OKX'
SERVICE = 'srv-dang770ae00c73em1sm0'
STATE_TABLE = 'spot_led_multi_forward_v2_okx_state'
EVENT_TABLE = 'spot_led_multi_forward_v2_okx_events'
SPOT, OKX = 'https://data-api.binance.vision', 'https://www.okx.com'
INST = {k: k[:-4]+'-USDT-SWAP' for k in SYMBOLS}
INSTRUMENT_TTL = 3600.
MAX_FUNDING_GAP = 60_000


def finite(v):
    n = float(v)
    if not math.isfinite(n): raise ValueError('Nonfinite value')
    return n


def initial():
    return dict(build=BUILD, cash=START_CASH, equity=START_CASH, peak=START_CASH,
                max_dd=0., positions={}, last_signal={}, last_tick=0, trades=0,
                eligible_trades=0, net_pnl=0., provisional_pnl_ex_funding=0., incomplete_cost_trades=0,
                daily={}, signals=0, observed_pairs=0, rejected={}, halted=False, started_at=None, api_cooldown_until=0.)


def closed_pair(spot, perp, now):
    """Use exactly two consecutive, final candles in both markets; never infer missing bars."""
    close = now // STEP * STEP
    if not 2000 <= now-close <= ENTRY_WINDOW: return None
    indexes=[]
    for raw in (spot,perp):
        rows={}
        for r in raw:
            t=int(r[0]); end=int(r[6]); c=finite(r[4])
            if t % STEP or end != t+STEP-1 or c<=0: raise ValueError('Bad bar')
            if t in rows: raise ValueError('Duplicate bar')
            if end < now: rows[t]=r
        if close-STEP not in rows or close-2*STEP not in rows: return None
        indexes.append((rows[close-2*STEP],rows[close-STEP]))
    s0,s1=indexes[0]; p0,p1=indexes[1]
    vol,buy=finite(s1[5]),finite(s1[9])
    if vol<=0 or not 0<=buy<=vol: return None
    portion=buy/vol; rs=finite(s1[4])/finite(s0[4])-1; rp=finite(p1[4])/finite(p0[4])-1
    side=1 if portion>.65 and rs>.002 and rp<.001 else -1 if portion<.35 and rs<-.002 and rp>-.001 else 0
    # received_at = when both candle sets were in hand (signal availability, Dot PR #172 MAJOR).
    return {'close':close,'side':side,'spot_return':rs,'perp_return':rp,'taker_buy_share':portion,'received_at':int(now)}


def valid_quote(raw, now):
    if not raw: return None
    try:
        t=int(raw['time']); bid=finite(raw['bidPrice']); ask=finite(raw['askPrice'])
        bidqty=finite(raw['bidQty']); askqty=finite(raw['askQty'])
        if not (0<=now-t<=MAX_QUOTE_AGE and 0<bid<=ask and bidqty>0 and askqty>0): return None
        q={'at':t,'bid':bid,'ask':ask,'bidqty':bidqty,'askqty':askqty,'spread_bps':(ask-bid)/((bid+ask)/2)*10000}
        if 'ct' in raw:
            q.update(ct=finite(raw['ct']),lot=finite(raw['lot']),min=finite(raw['min']))
            if not (q['ct']>0 and q['lot']>0 and q['min']>0): return None
        return q
    except (KeyError,TypeError,ValueError,OverflowError): return None


FUNDING_DIAG={'counts':{},'ts_age_ms_max':0,'ts_age_ms_last':None,'by_symbol':{}}


def record_funding(reason,symbol=None,age=None,now=None):
    """Runtime diagnostics for the V3 funding-gap incident (ChatGPT #180 8089257556):
    why an observation was (not) usable. Exposed in status JSON; not part of PAPER state."""
    c=FUNDING_DIAG['counts'];c[reason]=c.get(reason,0)+1
    if age is not None:
        FUNDING_DIAG['ts_age_ms_last']=age;FUNDING_DIAG['ts_age_ms_max']=max(FUNDING_DIAG['ts_age_ms_max'],age)
    if symbol:
        d=FUNDING_DIAG['by_symbol'].setdefault(symbol,{})
        d['last_reason']=reason;d['last_at']=now
        if reason=='ok': d['last_ok_at']=now


# Raw source/receive diagnostics (Dot DOT-20261227-1000/-1100). Status JSON only, never PAPER state.
# Every recorder is fail-safe: a diagnostics bug increments diag_errors and never breaks a tick.
SRC_BUCKETS=((25_000,'le25s'),(60_000,'le60s'),(90_000,'le90s'),(None,'gt90s'))


def _safe(fn):
    def wrapped(*a,**k):
        try: return fn(*a,**k)
        except Exception: FUNDING_DIAG['diag_errors']=FUNDING_DIAG.get('diag_errors',0)+1
    wrapped.__name__=fn.__name__; wrapped.__doc__=fn.__doc__
    return wrapped


def _bucket(ms):
    if ms<0: return 'neg'     # never clipped: a negative lag is a clock anomaly and stays visible
    for lim,name in SRC_BUCKETS:
        if lim is None or ms<=lim: return name


def _stat(key,ms,root=None):
    root=FUNDING_DIAG if root is None else root
    d=root.get(key)
    if d is None: d=root[key]={'n':0,'sum':0,'min':None,'max':None,'last':None,'hist':{}}
    ms=int(round(ms))
    d['n']+=1;d['sum']+=ms;d['last']=ms
    d['min']=ms if d['min'] is None else min(d['min'],ms);d['max']=ms if d['max'] is None else max(d['max'],ms)
    h=d['hist'];k=_bucket(ms);h[k]=h.get(k,0)+1


@_safe
def record_source(symbol,src):
    """Cadence of the provider SOURCE ts per symbol: interval between DISTINCT source timestamps.
    Only rows valid in boundary with ts <= receive time (reason ok or ts_stale) are passed here;
    rejected rows (ts_in_future, bad boundary, unparseable) never enter the cadence."""
    if not symbol or not isinstance(src,int) or src<=0: return
    last=FUNDING_DIAG.setdefault('src_last',{})
    prev=last.get(symbol)
    if prev is not None and src>prev: _stat('src_interval_ms',src-prev)
    if prev is None or src>prev: last[symbol]=src


@_safe
def record_fetch(timing,row,inst_id,error=None):
    """One real funding HTTP GET. timing from okx_get: gate_ms = call -> dispatch (lock + spacing),
    rtt_ms = dispatch -> response, recv_wall_ms = wall clock at response. Receive-minus-source only for
    a row of the requested instrument with a positive source ts; negative values are kept."""
    timing=timing or {}
    if timing.get('gate_ms') is not None: _stat('funding_gate_wait_ms',timing['gate_ms'])
    if timing.get('rtt_ms') is not None: _stat('fetch_rtt_ms',timing['rtt_ms'])
    c=FUNDING_DIAG.setdefault('fetch_outcomes',{})
    if error: key='error_'+error
    elif not isinstance(row,dict): key='empty'
    elif row.get('instId')!=inst_id: key='identity_mismatch'
    else:
        src=funding_src(row)
        if src is None or src<=0: key='bad_src'
        else:
            key='ok'
            if timing.get('recv_wall_ms') is not None: _stat('recv_minus_src_ms',timing['recv_wall_ms']-src)
    c[key]=c.get(key,0)+1


@_safe
def record_cache_age(age_ms):
    _stat('cache_age_ms',age_ms)


CAPTURE_WINDOWS=12


def _capture_leg():
    return {'attempts':{},'gate_wait_ms':None,'windows':{}}


CAPTURE_DIAG={'v2':_capture_leg(),'v3':_capture_leg()}


def _window(leg,window):
    ws=CAPTURE_DIAG.setdefault(leg,_capture_leg())['windows']
    w=ws.setdefault(str(window),{'symbols':{},'attempts':0,'bars':{}})
    for old in sorted(ws,key=int)[:-CAPTURE_WINDOWS]: ws.pop(old,None)
    return w


@_safe
def capture_window(leg,window,expected,absent=(),skipped=None):
    """Declare the expected symbols of one entry window BEFORE requests (absent instrument meta and
    a skipped window included), so coverage = unique symbols with outcome ok / expected."""
    w=_window(leg,window)
    for k in expected: w['symbols'].setdefault(k,skipped or 'pending')
    for k in absent: w['symbols'][k]='absent_meta'
    if skipped: w['skipped']=skipped


@_safe
def record_capture(leg,outcome,symbol,window,gate_wait_ms=None,bar=None):
    """Outcome of one symbol:bar attempt. Attempts are counted separately; a retry in the same window
    never inflates coverage and never downgrades an already ok symbol."""
    d=CAPTURE_DIAG.setdefault(leg,_capture_leg())
    d['attempts'][outcome]=d['attempts'].get(outcome,0)+1
    if gate_wait_ms is not None: _stat('gate_wait_ms',gate_wait_ms,root=d)
    w=_window(leg,window); w['attempts']+=1
    if w['symbols'].get(symbol)!='ok': w['symbols'][symbol]=outcome
    if bar is not None: w['bars'][symbol]=bar


@_safe
def capture_finalize(leg,window,quotes,signals,funding):
    """State at WINDOW finalisation (after the post-candle re-snapshot): signal symbols lacking a quote
    or a valid funding observation, and symbols never attempted."""
    w=_window(leg,window)
    for k,v in w['symbols'].items():
        if v=='pending': w['symbols'][k]='not_attempted'
    side=[k for k,v in signals.items() if v and v.get('side')]
    w['final']={'signals':len(signals),'side_signals':len(side),
                'missing_quote':sorted(k for k in signals if k not in quotes),
                'side_missing_funding':sorted(k for k in side if k not in funding)}


def capture_summary(leg):
    """Status view: per window expected, unique ok coverage, attempts and outcome counts."""
    try:
        d=CAPTURE_DIAG.get(leg) or _capture_leg(); out={}
        for win,w in d['windows'].items():
            by={}
            for v in w['symbols'].values(): by[v]=by.get(v,0)+1
            out[win]=dict(expected=len(w['symbols']),ok_unique=by.get('ok',0),attempts=w['attempts'],by_outcome=by,
                          not_ok={k:v for k,v in w['symbols'].items() if v!='ok'},skipped=w.get('skipped'),final=w.get('final'))
        return {'attempts':d['attempts'],'gate_wait_ms':d.get('gate_wait_ms'),'windows':out}
    except Exception: return {'error':'diag'}


class Funding(dict):
    """{symbol: boundary} plus .src = {symbol: SOURCE ts of the observation} (Dot V4-CAPACITY-R2).
    Continuity is tracked on source time, so a cached/repeated row never fakes a fresh observation."""
    def __init__(self,*a,src=None,**k):
        super().__init__(*a,**k); self.src=dict(src or {})


def funding_src(raw):
    try: return int(raw['ts'])
    except (KeyError,TypeError,ValueError,OverflowError): return None


def funding_reason(raw,now):
    """(boundary or None, reason, source ts age ms)."""
    try:
        t=int(raw['ts']); boundary=int(raw['fundingTime'])
        nxt=raw.get('nextFundingTime')
        # nextFundingTime may be empty for some funding methods; validate it only if present.
        if nxt not in (None,'') and int(nxt)<=boundary: return None,'bad_next_funding_time',now-t
        if boundary<=0: return None,'bad_boundary',now-t
        if now-t<0: return None,'ts_in_future',now-t
        if now-t>MAX_QUOTE_AGE: return None,'ts_stale',now-t
        return boundary,'ok',now-t
    except (KeyError,TypeError,ValueError,OverflowError): return None,'unparseable',None


def valid_funding(raw,now,symbol=None):
    """OKX /public/funding-rate row: fundingTime is the upcoming settlement,
    nextFundingTime the one after it. Use fundingTime (earliest), source ts must be fresh."""
    boundary,reason,age=funding_reason(raw,now)
    record_funding(reason,symbol,age,now)
    if reason in ('ok','ts_stale'): record_source(symbol,funding_src(raw))
    return boundary


def okx_rows(data):
    """OKX 5m candles [ts,o,h,l,c,vol,volCcy,volCcyQuote,confirm], newest first ->
    confirmed bars only, in the Binance row layout closed_pair() expects."""
    rows=[]
    for r in data:
        if not isinstance(r,list) or len(r)<9: raise ValueError('Bad OKX bar')
        if str(r[8])!='1': continue
        t=int(r[0]); rows.append([t,r[1],r[2],r[3],r[4],r[5],t+STEP-1])
    return sorted(rows,key=lambda x:x[0])


def okx_instrument(row):
    """Exact identity of a predeclared OKX USDT linear swap; None if not tradable."""
    try:
        sym=str(row['instId']).split('-')[0]+'USDT'
        if (sym not in SYMBOLS or row['instId']!=INST[sym] or row.get('state')!='live' or row.get('instType')!='SWAP'
            or row.get('ctType')!='linear' or row.get('settleCcy')!='USDT' or row.get('ctValCcy')!=sym[:-4]): return None
        ct,lot,mn=finite(row['ctVal']),finite(row['lotSz']),finite(row['minSz'])
        return (sym,dict(ct=ct,lot=lot,min=mn)) if ct>0 and lot>0 and mn>0 else None
    except (KeyError,TypeError,ValueError,OverflowError): return None


def okx_quote(row,inst):
    """OKX ticker -> raw quote in base-asset units (sizes are contracts x ctVal)."""
    try:
        return dict(time=int(row['ts']),bidPrice=row['bidPx'],askPrice=row['askPx'],
                    bidQty=finite(row['bidSz'])*inst['ct'],askQty=finite(row['askSz'])*inst['ct'],**inst)
    except (KeyError,TypeError,ValueError,OverflowError): return None


def lot_qty(q,qty):
    """Round a base quantity down to whole OKX lots; 0 when below the minimum size."""
    if 'ct' not in q: return qty
    contracts=math.floor(qty/q['ct']/q['lot']+1e-9)*q['lot']
    return contracts*q['ct'] if contracts>=q['min']-1e-12 else 0.


def entry_fill(q,side): return q['ask']*(1+ADVERSE) if side==1 else q['bid']*(1-ADVERSE)
def exit_fill(q,side): return q['bid']*(1-ADVERSE) if side==1 else q['ask']*(1+ADVERSE)


def pnl(p,price):
    return p['side']*(price-p['entry'])*p['qty']-FEE*p['qty']*(p['entry']+price)


def sufficient_exit_depth(p,q):
    return p['qty'] <= (q['bidqty'] if p['side']==1 else q['askqty'])


def mark(s,quotes):
    if any(k not in quotes or not sufficient_exit_depth(p,quotes[k]) for k,p in s['positions'].items()): return None
    return s['cash']+sum(pnl(p,exit_fill(quotes[k],p['side'])) for k,p in s['positions'].items())


def advance(state,raw_quotes,signals,funding,now,symbols=None,build=None,exits_only=False,fill_at=None,exit_policy=None,hold=None):
    """Pure deterministic live-forward tick. State + events committed atomically by caller.
    Two clocks (owner-approved 2026-12-26, Dot #179 MAJOR 2): exits run on last_exit_tick
    (own fast exit loop, exits_only=True, never opens), entries on last_tick (full tick).
    A full tick older than the last exit tick still evaluates entries but skips exits."""
    s=copy.deepcopy(state); events=[]
    symbols=SYMBOLS if symbols is None else tuple(symbols)
    if s.get('build')!=(build or BUILD): raise ValueError('State version mismatch')
    exit_clock=s.get('last_exit_tick',s['last_tick'])
    if exits_only:
        if now<=exit_clock: return s,events
    elif now<=s['last_tick']: return s,events
    run_exits=now>exit_clock
    if s['started_at'] is None: s['started_at']=now
    quotes={k:q for k in symbols if (q:=valid_quote(raw_quotes.get(k),now)) is not None}
    outcomes={}   # per-symbol outcome of this tick's signal (diagnostic ledger, V4 SIGNAL events)
    def rejection(reason):
        s['rejected'][reason]=s['rejected'].get(reason,0)+1
        outcomes[k]=reason
    day=datetime.fromtimestamp(now/1000,timezone.utc).date().isoformat()
    daily=s['daily'].setdefault(day,{'closed':0,'eligible':0,'net_pnl':0.,'incomplete_cost':0,'signals':0,'observed_pairs':0})
    if not run_exits:
        # Stale for exits: keep only the earliest funding boundary (order-independent).
        for k,p in s['positions'].items():
            if isinstance(funding.get(k),int): p['funding_boundary']=min(p['funding_boundary'],funding[k])
    for k in (sorted(s['positions']) if run_exits else ()):
        p=s['positions'][k]; q=quotes.get(k)
        # Funding is independent of quote availability. Persist the earliest
        # observed boundary before any depth/freshness return.
        # V2: a missing observation only waits (no settlement can precede the last
        # observed upcoming fundingTime). A reached boundary or an observation gap
        # quarantines THIS trade's net cost; it does not halt the whole account.
        observed=funding.get(k)
        if isinstance(observed,int):
            # Source-time continuity: the gap is measured between SOURCE timestamps and
            # last_funding_seen only moves forward with newer source evidence (a cache hit or a
            # repeated row does not renew it). Plain dicts (no .src) keep the legacy tick time.
            src=getattr(funding,'src',{}).get(k,now)
            last=p.get('last_funding_seen',p['entry_at'])
            if src-last>MAX_FUNDING_GAP or now-max(last,src)>MAX_FUNDING_GAP: p['funding_gap']=True
            p['funding_boundary']=min(p['funding_boundary'],observed)
            p['last_funding_seen']=max(last,src)
        if now>=p['funding_boundary']:
            p['funding_uncertain']=True
        if q is None or not sufficient_exit_depth(p,q): continue
        # Dot audit (PR #168 MAJOR 1): a quote observed at/before entry cannot close
        # the trade; a time exit needs a quote observed at/after exit_due.
        # Dot #183 MAJOR 1: exit quote must be observed after the actual fill (filled_at,
        # legacy positions fall back to entry_at); a pending pre-fill quote never closes it.
        if q['at']<=p.get('filled_at',p['entry_at']): continue
        if now-p.get('last_funding_seen',p['entry_at'])>MAX_FUNDING_GAP: p['funding_gap']=True
        price=exit_fill(q,p['side'])
        # Honor actual observation, never assume a fill at the theoretical stop/open.
        loss=p['side']*(price-p['entry'])/p['entry']
        funding_crossed=bool(p.get('funding_uncertain') or now>=p['funding_boundary'])
        value=pnl(p,price)
        if exit_policy is None:
            if not (q['at']>=p['exit_due'] or loss<=-STOP or funding_crossed): continue
            reason='FUNDING_UNCERTAIN' if funding_crossed else 'STOP_OBSERVED' if loss<=-STOP else 'TIME_EXIT'
        else:
            # V4 adaptive exit (frozen protocol rev 3a): pure policy on the reachable observation.
            # Dot #186 MAJOR 2: costs verified only with this tick's observation AND no earlier gap/crossing.
            reason=exit_policy(p,q,10000.*value/(p['entry']*p['qty']),isinstance(observed,int) and not p.get('funding_gap') and not funding_crossed,
                               signals.get(k),loss,funding_crossed)
            if reason is None: continue
        # Dot PR #179 MAJOR 1: cost-complete only with a funding observation in THIS tick
        # (same gate for pre-tick and full tick); otherwise exit anyway but quarantine.
        funding_unverified=not isinstance(observed,int)
        incomplete=bool(funding_crossed or p.get('funding_gap') or funding_unverified)
        # Quarantine this trade's net cost (kept as an event, excluded from net P/L).
        s['cash']+=value; s['provisional_pnl_ex_funding']+=value; s['trades']+=1;daily['closed']+=1
        if incomplete:
            s['incomplete_cost_trades']+=1;daily['incomplete_cost']+=1
            # Why quarantined: crossed a funding boundary vs. a gap in funding observation.
            reasons=s.setdefault('quarantine_reasons',{})
            s['quarantine_reason_trades']=s.get('quarantine_reason_trades',0)+1
            for r,hit in (('funding_crossed',funding_crossed),('funding_gap',bool(p.get('funding_gap'))),
                          ('funding_unverified_at_close',funding_unverified and not funding_crossed and not p.get('funding_gap'))):
                if hit: reasons[r]=reasons.get(r,0)+1
        else:
            s['eligible_trades']+=1;s['net_pnl']+=value;daily['eligible']+=1;daily['net_pnl']+=value
        events.append(dict(id=p['id']+':close',kind='CLOSE',symbol=k,at=now,
                           quote_at=q['at'],entry=p['entry'],exit=price,qty=p['qty'],side=p['side'],
                           net_pnl=None if incomplete else value,provisional_ex_funding=value,
                           cost_complete=not incomplete,funding_gap=bool(p.get('funding_gap')),funding_verified_at_close=not funding_unverified,
                           quarantine_reason=None if not incomplete else 'funding_crossed' if funding_crossed else 'funding_gap' if p.get('funding_gap') else 'funding_unverified_at_close',reason=reason,
                           signal_close=p['signal_close'],entry_at=p['entry_at'],filled_at=p.get('filled_at'),
                           hold_ms=now-p.get('filled_at',p['entry_at']),mfe_bps=p.get('mfe_bps'),mae_bps=p.get('mae_bps'),
                           stale_gap_ms=p.get('stale_gap_ms'),r3_missing=p.get('r3_missing')))
        del s['positions'][k]
    if run_exits: s['last_exit_tick']=now
    equity=mark(s,quotes)
    if run_exits and equity is not None:
        s['peak']=max(s['peak'],equity); s['max_dd']=max(s['max_dd'],1-equity/s['peak'])
        if s['max_dd']>=MAX_DD: s['halted']=True
    if exits_only:
        # Dot #180 MAJOR 2: exit-only tick stores its own current mark (None if incomplete;
        # flat => cash), so equity is not left at a pre-exit value while entry capture stalls.
        if run_exits: s['equity']=equity
        return s,events
    # Do not open more risk on stale marks, under halt or after observation window.
    candidates=[]
    for k in symbols:
        sig=signals.get(k)
        if not sig: continue
        if k not in quotes:
            if int(sig.get('side',0)): outcomes[k]='no_valid_quote'   # not consumed: may retry in the same bar
            continue
        close=int(sig['close'])
        if close!=now//STEP*STEP or not 2000<=now-close<=ENTRY_WINDOW or close<=s['last_signal'].get(k,0): continue
        s['last_signal'][k]=close
        s['observed_pairs']+=1;daily['observed_pairs']+=1
        side=int(sig['side'])
        if side not in (-1,0,1): raise ValueError('Invalid side')
        if not side: continue
        s['signals']+=1;daily['signals']+=1
        # Dot #180 MAJOR 1: a full tick older than the economic watermark (last exit tick)
        # must not fill: its quotes predate state it would act on (look-ahead). Signal is
        # consumed and counted, fill rejected with an explicit reason.
        if not run_exits: rejection('stale_full_tick'); continue
        # Dot #180 R2 MAJOR: the fill quote must be observed after the economic watermark
        # (last committed exit before this tick), so capital/slots freed by a later exit
        # are never used at an earlier price.
        if quotes[k]['at']<=exit_clock: rejection('quote_before_watermark'); continue
        # Dot #180 R3: the 75 s entry window binds both the decision (now) and the actual
        # fill (DB-lock wall time, fill_at) - conservative: both must be inside.
        fill_t=max(now,fill_at if fill_at is not None else now)
        if not 2000<=fill_t-close<=ENTRY_WINDOW: rejection('fill_outside_entry_window'); continue
        if k in s['positions']: rejection('occupied'); continue
        if s['halted'] or equity is None: rejection('risk_or_stale'); continue
        q=quotes[k]; boundary=funding.get(k)
        # Dot DOT-20261227-0900-V4-FUNDING-DIAG MAJOR: funding continuity starts at the SOURCE ts
        # of the entry observation, never at tick time. Funding evidence without a source ts
        # fails closed (no entry). Plain dicts (no .src) keep the legacy tick time.
        fsrc=getattr(funding,'src',None)
        if fsrc is not None and isinstance(boundary,int) and not (isinstance(fsrc.get(k),int) and fsrc[k]<=now):
            rejection('funding_source_unknown'); continue
        # No trades whose planned exit may intersect a scheduled funding event.
        if not isinstance(boundary,int) or boundary<=fill_t+HOLD+120000: rejection('funding_window'); continue
        if q['spread_bps']>10: rejection('spread'); continue
        # Dot audit (PR #168 MAJOR 1, PR #172 MAJOR): the fill quote must be observed
        # after the signal became available (candles received), not only after bar close.
        if not isinstance(sig.get('received_at'),int): rejection('signal_time_unknown'); continue
        if q['at']<max(close,sig['received_at']): rejection('quote_before_signal'); continue
        candidates.append((k,sig,q,boundary,fsrc[k] if fsrc is not None else now))
    # Deterministic order, no profitability-dependent choice, stable sizing from realized cash.
    for k,sig,q,boundary,seen in candidates:
        value=max(0.,min(START_CASH*ALLOCATION,s['cash']*ALLOCATION)); gross=sum(p['entry']*p['qty'] for p in s['positions'].values())
        if len(s['positions'])>=MAX_POSITIONS or gross+value>max(0.,s['cash']*MAX_GROSS)+1e-8 or value<10:
            rejection('portfolio_cap');continue
        side=int(sig['side']); price=entry_fill(q,side); qty=lot_qty(q,value/price)
        if qty<=0: rejection('lot_size');continue
        if qty>(q['askqty'] if side==1 else q['bidqty']): rejection('top_book_depth');continue
        p=dict(id=f'{k}:{sig["close"]}',entry=price,entry_at=now,filled_at=fill_t,qty=qty,side=side,
               signal_close=sig['close'],signal_received_at=sig['received_at'],exit_due=fill_t+(HOLD if hold is None else hold),funding_boundary=boundary,last_funding_seen=seen)
        s['positions'][k]=p
        events.append(dict(id=p['id']+':open',kind='OPEN',symbol=k,at=now,quote_at=q['at'],**{a:b for a,b in p.items() if a!='id'}))
        outcomes[k]='OPEN'
    s['last_tick']=now
    s['last_tick_outcomes']=outcomes
    s['fresh_quotes']=len(quotes);s['fresh_signal_bars']=len(signals)
    # Economic time never goes backward: a full tick older than the last exit tick does not
    # overwrite equity/peak/drawdown with older marks (Dot #179 R2 contract, point 2).
    if run_exits: s['equity']=mark(s,quotes)
    if run_exits and s['equity'] is not None:
        s['peak']=max(s['peak'],s['equity']);s['max_dd']=max(s['max_dd'],1-s['equity']/s['peak'])
        if s['max_dd']>=MAX_DD: s['halted']=True
    return s,events


def account_provisional(s):
    # Dot audit (PR #168 MAJOR 3): quarantined (funding-incomplete) closes stay in cash,
    # equity, drawdown and sizing; the account is never 'verified' while any exists.
    if not s: return True
    return bool(s.get('incomplete_cost_trades',0) or any(p.get('funding_uncertain') or p.get('funding_gap') for p in s['positions'].values()))


def quarantine_pnl(s):
    if not s: return None
    return s.get('provisional_pnl_ex_funding',0.)-s.get('net_pnl',0.)


QUARANTINE_WARN_SHARE, QUARANTINE_WARN_MIN_TRADES = .5, 10


def quarantine_stats(s):
    """Display-only summary: real cash/equity, P/L incl. quarantined closes, quarantine share."""
    if not s: return None
    trades=int(s.get('trades',0)); q=int(s.get('incomplete_cost_trades',0))
    share=q/trades if trades else None
    cash=s.get('cash',START_CASH); equity=s.get('equity')
    return dict(start_cash=START_CASH, cash=cash, equity=equity,
                pnl_incl_quarantine=cash-START_CASH, net_pnl_ex_quarantine=s.get('net_pnl',0.),
                quarantined=q, trades=trades, share=share, reasons=dict(s.get('quarantine_reasons') or {}),
                # Closes quarantined before reason counting existed have no reason: mark incomplete.
                reasons_complete=int(s.get('quarantine_reason_trades',0))>=q,
                warning=bool(share is not None and trades>=QUARANTINE_WARN_MIN_TRADES and share>=QUARANTINE_WARN_SHARE))


QUARANTINE_JS=("let qs=d.quarantine;if(qs&&g){let pc=qs.share==null?'–':Math.round(qs.share*100)+' %';"
 "g.textContent='Hotovost '+n(qs.cash)+' USDT · hodnota účtu '+(qs.equity==null?'–':n(qs.equity))+' USDT · P/L vč. karantény '+n(qs.pnl_incl_quarantine)+' USDT (neověřené) · karanténa '+qs.quarantined+'/'+qs.trades+' = '+pc"
 "+(qs.quarantined?' (přes funding '+((qs.reasons||{}).funding_crossed||0)+' · výpadek dat fundingu '+((qs.reasons||{}).funding_gap||0)+' · funding neověřen při uzavření '+((qs.reasons||{}).funding_unverified_at_close||0)+(qs.reasons_complete?'':' · důvody neúplné, starší obchody bez záznamu')+')':'')"
 "+(qs.warning?' ⚠ většina obchodů v karanténě, čisté P/L nevypovídá':'');g.style.color=qs.warning?'#f5a623':'';}else if(g){g.textContent='';g.style.color='';}")


def trades_snapshot(url,state_table=None,event_table=None,limit=100):
    # Read-only, one transaction (REPEATABLE READ): state and CLOSE events from the same
    # DB snapshot (Dot audit PR #169 MAJOR), newest `limit` CLOSE events (PR #169 MINOR).
    st,et=state_table or STATE_TABLE,event_table or EVENT_TABLE
    with connect(url) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        row=conn.execute(f'SELECT state FROM {st} WHERE id=1').fetchone()
        rows=conn.execute(f"SELECT event FROM {et} WHERE event->>'kind'='CLOSE' ORDER BY (event->>'at')::bigint DESC, id DESC LIMIT %s",(int(limit),)).fetchall()
        at=conn.execute('SELECT now()').fetchone()[0]
    return (row[0] if row else None),[r[0] for r in rows],at


def connect(url):
    import psycopg
    return psycopg.connect(url,connect_timeout=4,options='-c statement_timeout=5000')


def init_db(url):
    with connect(url) as conn:
        conn.execute(f'CREATE TABLE IF NOT EXISTS {STATE_TABLE} (id INTEGER PRIMARY KEY,state JSONB NOT NULL)')
        conn.execute(f'CREATE TABLE IF NOT EXISTS {EVENT_TABLE} (id TEXT PRIMARY KEY,event JSONB NOT NULL)')
        conn.execute(f'INSERT INTO {STATE_TABLE} VALUES (1,%s::jsonb) ON CONFLICT DO NOTHING',(json.dumps(initial(),allow_nan=False),))


def commit_tick(url,quotes,signals,funding,now,exits_only=False):
    with connect(url) as conn:
        row=conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1 FOR UPDATE').fetchone()
        if not row: raise ValueError('Missing PAPER account')
        wall=int(time.time()*1000)
        quotes=inputs_at_commit(quotes,now,wall,exits_only); funding=funding_at_commit(funding,wall)
        s,events=advance(row[0],quotes,signals,funding,now,exits_only=exits_only,fill_at=wall)
        for e in events: conn.execute(f'INSERT INTO {EVENT_TABLE} VALUES (%s,%s::jsonb)',(e['id'],json.dumps(e,allow_nan=False)))
        s['rev']=int(row[0].get('rev',0))+1   # Dot #183 MAJOR 2: monotonic revision under the row lock
        conn.execute(f'UPDATE {STATE_TABLE} SET state=%s::jsonb WHERE id=1',(json.dumps(s,allow_nan=False),))
    return s


def ledger_events(prev,new,signals,quotes,now,symbols,leg):
    """Per-leg PIT signal ledger (Dot #186 R2): one SIGNAL row per non-zero signal in the entry
    window, in THIS leg's own event table and transaction (durable outbox, no cross-leg overwrite).
    Counts unique ids only (last_ledger), retries in the same bar update the same row."""
    out=new.get('last_tick_outcomes') or {}; seen=new.setdefault('last_ledger',{}); ev=[]
    close_now=now//STEP*STEP
    if 2000<=now-close_now<=ENTRY_WINDOW:
        # Window heartbeat (Dot #186 R3 data gate): proves this 5m entry window was observed by a full
        # tick; a window without it is a gap in the PIT stream (UNKNOWN), not "no signal".
        # Dot V4-EVALUATOR MAJOR 1: record WHICH symbol:bar were confirmed (any side incl. 0) vs the
        # expected universe; retries merge the union (attempted vs completed), and the window mark
        # (equity/cash) gives B a time-ordered NAV path (Dot MAJOR 3).
        obs=sorted(k for k,g in (signals or {}).items() if g and k in symbols and int(g.get('close',0))==close_now)
        ev.append(dict(id=f'window:{close_now}',kind='WINDOW',leg=leg,at=now,window=close_now,observed=obs,
                       expected=len(symbols),equity=new.get('equity'),cash=new.get('cash'),
                       open_positions=len(new.get('positions') or {}),attempts=1))
    for k in sorted(signals or {}):
        g=signals[k]
        if not g or k not in symbols or not int(g.get('side',0)): continue
        close=int(g['close'])
        if close!=now//STEP*STEP or not 2000<=now-close<=ENTRY_WINDOW or close<=prev['last_signal'].get(k,0): continue
        if close>seen.get(k,0): seen[k]=close; new['opportunities']=new.get('opportunities',0)+1
        rq=(quotes or {}).get(k) or {}; o=out.get(k,'not_evaluated')
        ev.append(dict(id=f'{k}:{close}:signal',kind='SIGNAL',leg=leg,symbol=k,at=now,signal_id=f'{k}:{close}',
                       side=int(g['side']),received_at=g.get('received_at'),quote_time=rq.get('time'),
                       bid=rq.get('bidPrice'),ask=rq.get('askPrice'),outcome=o,opened=o=='OPEN',terminal=o!='no_valid_quote'))
    return ev


def nav_event(new,now,leg):
    """Audit NAV point for every economic tick that recomputed equity (exit-only and in-order full
    ticks; a stale full tick behind the exit watermark does not mark). Points are bucketed per 5m and
    appended, so the evaluator sees the exact tick-resolution path incl. intra-window dips (Dot
    V4-EVALUATOR-R2 MAJOR 2). equity None = incomplete mark (UNKNOWN for B)."""
    if new.get('last_exit_tick')!=now: return []
    pos=new.get('positions') or {}
    eq=new.get('equity')
    return [dict(id=f'nav:{now//STEP*STEP}',kind='NAV',leg=leg,bucket=now//STEP*STEP,at=now,
                 points=[[now,eq,sum(float(p['entry'])*float(p['qty']) for p in pos.values()),len(pos)]],
                 incomplete=1 if eq is None else 0)]


def nav_upsert_sql(table):
    return (f"INSERT INTO {table} AS t VALUES (%s,%s::jsonb) ON CONFLICT (id) DO UPDATE SET event = t.event || jsonb_build_object("
            f"'points', COALESCE(t.event->'points','[]'::jsonb) || COALESCE(EXCLUDED.event->'points','[]'::jsonb), "
            f"'incomplete', COALESCE((t.event->>'incomplete')::int,0)+COALESCE((EXCLUDED.event->>'incomplete')::int,0))")


def window_upsert_sql(table):
    return (f"INSERT INTO {table} AS t VALUES (%s,%s::jsonb) ON CONFLICT (id) DO UPDATE SET event = t.event || jsonb_build_object("
            f"'observed', (SELECT COALESCE(jsonb_agg(DISTINCT x ORDER BY x), '[]'::jsonb) FROM jsonb_array_elements(COALESCE(t.event->'observed','[]'::jsonb) || COALESCE(EXCLUDED.event->'observed','[]'::jsonb)) x), "
            f"'attempts', COALESCE((t.event->>'attempts')::int,1)+1, 'last_at', EXCLUDED.event->'at')")


def signal_upsert_sql(table):
    return (f"INSERT INTO {table} AS t VALUES (%s,%s::jsonb) ON CONFLICT (id) DO UPDATE SET event = "
            f"CASE WHEN (t.event->>'terminal')::bool THEN t.event || jsonb_build_object('late_attempts', COALESCE((t.event->>'late_attempts')::int,0)+1) "
            f"ELSE EXCLUDED.event || jsonb_build_object('attempts', COALESCE((t.event->>'attempts')::int,1)+1, 'first_at', COALESCE(t.event->'first_at', t.event->'at')) END")


def insert_events(conn,table,events):
    up,wu,nu=signal_upsert_sql(table),window_upsert_sql(table),nav_upsert_sql(table)
    for e in events:
        conn.execute(up if e['kind']=='SIGNAL' else wu if e['kind']=='WINDOW' else nu if e['kind']=='NAV' else f'INSERT INTO {table} VALUES (%s,%s::jsonb)',(e['id'],json.dumps(e,allow_nan=False)))


def publish_state(runtime,state,**kw):
    """Publish a committed state to runtime only if it is not older (by DB revision) than the one
    already shown; a late-returning older commit cannot resurrect a closed position (Dot #183 MAJOR 2)."""
    cur=runtime.get('state') or {}
    if state is not None and int(state.get('rev',0))>=int(cur.get('rev',-1)): kw['state']=state
    runtime.update(**kw)


def recent_events(url,limit=200):
    # Read-only: newest events of this PAPER account only.
    with connect(url) as conn:
        rows=conn.execute(f"SELECT event FROM {EVENT_TABLE} ORDER BY (event->>'at')::bigint DESC, id DESC LIMIT %s",(int(limit),)).fetchall()
    return [r[0] for r in rows]


def _when(ms):
    try:
        from zoneinfo import ZoneInfo
        return datetime.fromtimestamp(int(ms)/1000,ZoneInfo('Europe/Prague')).strftime('%d.%m. %H:%M:%S')
    except Exception:
        return datetime.fromtimestamp(int(ms)/1000,timezone.utc).strftime('%d.%m. %H:%M:%S UTC')


REASONS={'TIME_EXIT':'čas (15 min)','STOP_OBSERVED':'stop −1 %','FUNDING_UNCERTAIN':'funding (karanténa)'}


def trades_html(events,state,limit=100,title='SPOT-LED MULTI 5m · V2 OKX',status_path='/spot-led-forward/status',snapshot_at=None):
    """Read-only, escaped HTML table of closed trades (newest first) and open positions."""
    from html import escape as e
    def num(v,d=4):
        try: return f'{float(v):,.{d}f}'.replace(',',' ').replace('.',',')
        except (TypeError,ValueError): return '–'
    def px(v):
        try: f=float(v)
        except (TypeError,ValueError): return '–'
        return num(f,2 if f>=100 else 4 if f>=1 else 6)
    def side(v): return 'LONG' if v==1 else 'SHORT' if v==-1 else '–'
    closes=[x for x in events if isinstance(x,dict) and x.get('kind')=='CLOSE'][:limit]
    rows=[]
    for x in closes:
        val=x.get('net_pnl'); prov=x.get('provisional_ex_funding')
        quarantine=not x.get('cost_complete',False)
        pnl=num(prov,2)+(' *' if quarantine else '')
        cls='q' if quarantine else ('win' if (val or 0)>0 else 'loss')
        rows.append('<tr class="%s"><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'%(
            cls,e(_when(x.get('at',0))),e(str(x.get('symbol','')).replace('USDT','')),side(x.get('side')),e(pnl),
            e(REASONS.get(x.get('reason'),str(x.get('reason','')))),px(x.get('entry')),px(x.get('exit')),num(x.get('qty'),4)))
    opens=[]
    for k,p in sorted(((state or {}).get('positions') or {}).items()):
        opens.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'%(
            e(_when(p.get('entry_at',0))),e(str(k).replace('USDT','')),side(p.get('side')),px(p.get('entry')),e(_when(p.get('exit_due',0))),num(p.get('qty'),4)))
    st=state or {}
    if state is None:
        summary='Stav účtu nedostupný (neověřeno) — souhrn ani otevřené pozice nelze zobrazit.'
    else:
        summary='Uzavřeno celkem %s · z toho v karanténě %s · čisté P/L (bez karantény) %s USDT · hotovost %s USDT%s'%(
            e(str(st.get('trades',0))),e(str(st.get('incomplete_cost_trades',0))),num(st.get('net_pnl',0),2),num(st.get('cash',0),2),
            ' (vč. karanténních obchodů %s USDT — účet neověřený)'%num(quarantine_pnl(st),2) if st.get('incomplete_cost_trades') else '')
        if snapshot_at: summary+=' · snímek DB '+e(str(snapshot_at))
    head='<tr><th>Čas výstupu</th><th>Pár</th><th>Směr</th><th>P/L USDT</th><th>Důvod</th><th>Vstup</th><th>Výstup</th><th>Množství</th></tr>'
    body=''.join(rows) or '<tr><td colspan="8">Zatím žádný uzavřený obchod.</td></tr>'
    obody=''.join(opens) or ('<tr><td colspan="6">Stav nedostupný.</td></tr>' if state is None else '<tr><td colspan="6">Žádná otevřená pozice.</td></tr>')
    return f'''<!doctype html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} · obchody (PAPER)</title><style>
body{{background:#0d1117;color:#e6edf3;font-family:system-ui,sans-serif;margin:12px}}h1{{font-size:20px}}h2{{font-size:17px;margin-top:22px}}
.wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:14px;white-space:nowrap}}th,td{{border-bottom:1px solid #30363d;padding:6px 8px;text-align:left}}
th{{color:#8b949e}}tr.win td:nth-child(4){{color:#3fb950}}tr.loss td:nth-child(4){{color:#f85149}}tr.q td{{color:#d29922}}p.m{{color:#8b949e;font-size:13px}}a{{color:#58a6ff}}
</style></head><body><h1>{e(title)} · obchody</h1>
<p>Experimentální PAPER · virtuální účet · bez skutečných objednávek. {summary}</p>
<h2>Otevřené pozice</h2><div class="wrap"><table><tr><th>Vstup</th><th>Pár</th><th>Směr</th><th>Cena vstupu</th><th>Plánovaný výstup</th><th>Množství</th></tr>{obody}</table></div>
<h2>Posledních {len(closes)} uzavřených obchodů</h2><div class="wrap"><table>{head}{body}</table></div>
<p class="m">P/L zahrnuje spread, 2 bp skluz na každém plnění a poplatek 9,5 bp za stranu. * = karanténa (funding nejistý, nepozorovaný nebo neověřený v okamžiku uzavření): P/L bez fundingu, nezapočítáno do čistého P/L. Časy Praha. Neověřená strategie, nejde o doklad ziskovosti.</p>
<p><a href="/">← Zpět na přehled</a> · <a href="{e(status_path)}">Technický detail (JSON)</a></p></body></html>'''


def read_cooldown(url):
    with connect(url) as conn:
        row=conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1').fetchone()
        if not row: raise ValueError('Missing PAPER account')
        return float(row[0].get('api_cooldown_until',0.))


def persist_cooldown(url,deadline):
    # Separate account state only; preserve existing positions and event history.
    with connect(url) as conn:
        row=conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1 FOR UPDATE').fetchone()
        if not row: raise ValueError('Missing PAPER account')
        state=row[0]
        state['api_cooldown_until']=max(float(state.get('api_cooldown_until',0.)),float(deadline))
        conn.execute(f'UPDATE {STATE_TABLE} SET state=%s::jsonb WHERE id=1',(json.dumps(state,allow_nan=False),))


class OkxGate:
    """Own spacing/backoff for OKX public GETs (the shared guard covers Binance only)."""
    def __init__(self):
        self.lock=asyncio.Lock(); self.next=0.; self.blocked=0.; self.requests=0


OKX_GATE=OkxGate()
_instruments={'at':0.,'map':{}}


OKX_TIMING=contextvars.ContextVar('okx_timing',default=None)


async def okx_get(client,path,params):
    # OKX_TIMING (diagnostics only, set by fetch_funding): gate_ms = call -> dispatch (lock + spacing),
    # rtt_ms = dispatch -> response; signature and request behaviour unchanged.
    timing=OKX_TIMING.get()
    # Reserve a send slot under the lock (<= 1 request / 0.12 s across V2+V3), then
    # send outside the lock so one slow response does not serialize everything.
    t_call=time.monotonic()
    async with OKX_GATE.lock:
        if OKX_GATE.blocked>time.time(): raise RuntimeError('OKX cooldown')
        await asyncio.sleep(max(0.,OKX_GATE.next-time.monotonic()))
        OKX_GATE.next=time.monotonic()+.12; OKX_GATE.requests+=1
    if OKX_GATE.blocked>time.time(): raise RuntimeError('OKX cooldown')
    t_send=time.monotonic()
    if timing is not None: timing['gate_ms']=(t_send-t_call)*1000
    try: r=await client.get(OKX+path,params=params,timeout=8.)
    finally:
        if timing is not None: timing.update(rtt_ms=(time.monotonic()-t_send)*1000,recv_wall_ms=int(time.time()*1000))
    if r.status_code==429: OKX_GATE.blocked=time.time()+60
    r.raise_for_status()
    body=r.json()
    if not isinstance(body,dict) or str(body.get('code'))!='0' or not isinstance(body.get('data'),list):
        if isinstance(body,dict) and str(body.get('code'))=='50011': OKX_GATE.blocked=time.time()+60
        raise ValueError('OKX request rejected')
    return body['data']


class SpotGate:
    """Binance spot mirror klines with own spacing. Honours and sets the app's shared Binance
    ban (market.blocked) but not its provider switch: if another bot fails over to Kraken, this
    paired Binance-spot hypothesis must not silently lose its signal source. Does not hold the
    shared lock, so other PAPER bots are not stalled."""
    def __init__(self): self.lock=asyncio.Lock(); self.next=0.; self.requests=0


SPOT_GATE=SpotGate()
SPOT_SPACING=.05


async def spot_get(client,path,params):
    from market_data import market,retry_seconds,MarketDataUnavailable
    async with SPOT_GATE.lock:
        if market.blocked['binance']>time.time(): raise MarketDataUnavailable('binance cooldown')
        await asyncio.sleep(max(0.,SPOT_GATE.next-time.monotonic()))
        SPOT_GATE.next=time.monotonic()+SPOT_SPACING; SPOT_GATE.requests+=1
    if market.blocked['binance']>time.time(): raise MarketDataUnavailable('binance cooldown')
    r=await client.get(SPOT+path,params=params,timeout=8.)
    if r.status_code in (418,429):
        market.blocked['binance']=max(market.blocked['binance'],time.time()+retry_seconds(r,3600 if r.status_code==418 else 60))
    r.raise_for_status()
    return r.json()


async def instruments(client):
    if time.time()-_instruments['at']>INSTRUMENT_TTL or not _instruments['map']:
        rows=await okx_get(client,'/api/v5/public/instruments',{'instType':'SWAP'})
        found=dict(v for r in rows if (v:=okx_instrument(r)) is not None)
        if not found: raise ValueError('No OKX instruments')
        _instruments.update(at=time.time(),map=found)
    return _instruments['map']


FUNDING_WAIT=2.
FUNDING_TASK_MAX=8.
FUNDING_TTL=10.          # shared observation reuse window (source ts still validated <= 25 s by valid_funding)
FUNDING_CACHE={}         # instId -> (row, monotonic receive time); written by every successful funding fetch
FUNDING_INFLIGHT={}      # instId -> shared task (de-duplicates concurrent V2/V3/V4 exit loops)


def cache_funding(inst_id,row):
    if isinstance(row,dict) and row.get('instId')==inst_id and funding_src(row) is not None:
        FUNDING_CACHE[inst_id]=(row,time.monotonic())


async def fetch_funding(client,inst_id):
    """The single funding GET used by V2 snapshot, V3 funding_for and the shared exit fetch;
    records gate/RTT/receive-lag diagnostics without changing requests, timeouts or errors."""
    tm={}; tok=OKX_TIMING.set(tm)
    try: rows=await okx_get(client,'/api/v5/public/funding-rate',{'instId':inst_id})
    except BaseException as exc:
        record_fetch(tm,None,inst_id,error=type(exc).__name__); raise
    finally: OKX_TIMING.reset(tok)
    record_fetch(tm,rows[0] if rows else None,inst_id)
    return rows


async def funding_row(client,inst_id):
    """Shared funding observation (Dot V4-CAPACITY): reuse a cached row younger than FUNDING_TTL,
    otherwise join/issue ONE request per instrument. A failure never renews freshness; the row's own
    source ts is still checked by valid_funding against the tick's now."""
    c=FUNDING_CACHE.get(inst_id)
    if c and time.monotonic()-c[1]<=FUNDING_TTL:
        record_funding('cache_hit'); record_cache_age((time.monotonic()-c[1])*1000); return c[0]
    task=FUNDING_INFLIGHT.get(inst_id)
    if task is None or task.done():
        # Bounded lifetime: the shared fetch ends within FUNDING_TASK_MAX even with no waiters left.
        async def fetch():
            rows=await asyncio.wait_for(fetch_funding(client,inst_id),FUNDING_TASK_MAX)
            # Cache write INSIDE the bounded task (Dot V4-CAPACITY-R3): a late answer after every
            # waiter timed out still refreshes the cache; only a valid matching row is stored.
            if rows and isinstance(rows[0],dict) and rows[0].get('instId')==inst_id and funding_src(rows[0]) is not None:
                cache_funding(inst_id,rows[0])
            return rows
        task=asyncio.ensure_future(fetch())
        task.add_done_callback(lambda t: t.cancelled() or t.exception())   # consume errors of abandoned shared fetches
        FUNDING_INFLIGHT[inst_id]=task
    rows=await asyncio.shield(task)    # one waiter's timeout does not cancel the shared fetch
    if rows and isinstance(rows[0],dict) and rows[0].get('instId')==inst_id: return rows[0]   # cached inside the task
    return None


async def held_tick(client,legs):
    """Exits-only observation for held positions (Dot #179 R2 contract, point 1).
    legs: {symbol: (okx instId, instrument meta)}. Bulk ticker and per-pair funding run
    concurrently; each funding request is bounded by FUNDING_WAIT. A pair without fresh funding
    keeps its quote (a reachable exit is never dropped) - advance() then quarantines the close
    as cost-incomplete. 429/OKX cooldown propagate (no fill under an unknown source state)."""
    async def one(k,inst_id):
        try:
            row=await asyncio.wait_for(funding_row(client,inst_id),FUNDING_WAIT)
            if row is not None: return k,row
            record_funding('empty_or_mismatch',k)
        except RuntimeError: record_funding('okx_cooldown',k); raise
        except asyncio.TimeoutError: record_funding('timeout',k)
        except Exception as exc:
            if getattr(getattr(exc,'response',None),'status_code',0)==429: record_funding('http_429',k); raise
            record_funding('http_or_reject',k)
        return k,None
    tick,*pairs=await asyncio.gather(okx_get(client,'/api/v5/market/tickers',{'instType':'SWAP'}),
                                     *(one(k,i) for k,(i,_) in sorted(legs.items())))
    now=int(time.time()*1000)
    funding=Funding({k:v for k,r in pairs if r is not None and (v:=valid_funding(r,now,k)) is not None})
    funding.src={k:funding_src(r) for k,r in pairs if k in funding}
    by={r.get('instId'):r for r in tick if isinstance(r,dict)}
    quotes={k:q for k,(inst_id,meta) in legs.items() if (q:=okx_quote(by.get(inst_id,{}),meta)) is not None}
    return quotes,funding,now


STALE_EXIT_MS=5000


def inputs_at_commit(quotes,now,wall_ms,exits_only=False):
    """Re-check freshness under the row lock against WALL time (Dot #179 R2 point 2,
    Dot #180 R2 MAJOR): an exits-only observation older than STALE_EXIT_MS fills nothing,
    and every quote (entry or exit path) must still be <= MAX_QUOTE_AGE old at commit."""
    if exits_only and wall_ms-now>STALE_EXIT_MS: return {}
    out={}
    for k,q in (quotes or {}).items():
        try:
            if 0<=wall_ms-int(q['time'])<=MAX_QUOTE_AGE: out[k]=q
        except (KeyError,TypeError,ValueError): pass
    return out


def funding_at_commit(funding,wall_ms):
    """Revalidate funding evidence under the row lock: drop observations whose SOURCE ts is older
    than MAX_QUOTE_AGE at commit (Dot V4-CAPACITY-R2). Plain dicts without .src pass unchanged."""
    src=getattr(funding,'src',None)
    if src is None: return funding
    keep={k:v for k,v in funding.items() if isinstance(src.get(k),int) and 0<=wall_ms-src[k]<=MAX_QUOTE_AGE}
    return Funding(keep,src={k:src[k] for k in keep})


def exit_inputs_at_commit(quotes,now,wall_ms):
    return inputs_at_commit(quotes,now,wall_ms,exits_only=True)


EXIT_PERIOD=5.


async def exit_loop(runtime,url,client,legs_of,read=None,commit=None):
    """Independent exit cadence (owner-approved 2026-12-26; Dot #179 MAJOR 2): every
    EXIT_PERIOD s read held positions from DB, observe fresh funding + bulk ticker and commit
    an exits-only tick (own clock, never opens). Slow/hanging entry capture cannot delay it."""
    read=read or read_state; commit=commit or commit_tick
    while True:
        try:
            st=await asyncio.to_thread(read,url) or {}
            if st.get('positions'):
                started=time.monotonic()
                pq,pf,pnow=await held_tick(client,await legs_of(st))
                saved=await asyncio.to_thread(commit,url,pq,{},pf,pnow,True)
                publish_state(runtime,saved,exit_verified_at=pnow,exit_error=None,
                               exit_cycle_ms=round((time.monotonic()-started)*1000),
                               exit_funding_missing=sorted(set(st['positions'])-set(pf)),
                               exit_quote_missing=sorted(set(st['positions'])-set(pq)))
        except asyncio.CancelledError: raise
        except Exception as exc: runtime.update(exit_error=type(exc).__name__)
        await asyncio.sleep(EXIT_PERIOD)


async def independent_exit_loop(runtime,url,legs_with_client,read=None,commit=None):
    """Position management owns its HTTP pool and lifecycle, independent of entry retries.

    Both paths still share OKX_GATE and its rate limits/cooldown. A provider outage
    is not treated as verified funding; the existing quarantine guard stays intact.
    """
    import httpx
    while True:
        try:
            async with httpx.AsyncClient(timeout=8.,limits=httpx.Limits(max_connections=12,max_keepalive_connections=6)) as client:
                async def legs_of(st): return await legs_with_client(client,st)
                await exit_loop(runtime,url,client,legs_of,read=read,commit=commit)
        except asyncio.CancelledError: raise
        except Exception as exc:
            runtime.update(exit_error=type(exc).__name__)
            await asyncio.sleep(EXIT_PERIOD)


async def stop_task(task):
    task.cancel()
    try: await task
    except BaseException: pass


def read_state(url):
    with connect(url) as conn:
        row=conn.execute(f'SELECT state FROM {STATE_TABLE} WHERE id=1').fetchone()
    return row[0] if row else None


async def capture(client):
    # Only public GET. Perp leg = OKX USDT linear swaps (bulk tickers, per-instrument
    # funding schedule, confirmed 5m candles); spot leg = Binance spot via the app's
    # own spot gate honouring the shared Binance ban. Candles only 2-75 s after a 5m close.
    # Quotes and funding are re-fetched after candles to avoid retroactive fills.
    import httpx
    from market_data import market
    insts=await instruments(client)
    async def snapshot():
        tick=await okx_get(client,'/api/v5/market/tickers',{'instType':'SWAP'})
        by={r.get('instId'):r for r in tick if isinstance(r,dict)}
        quotes={k:q for k,i in insts.items() if (q:=okx_quote(by.get(INST[k],{}),i)) is not None}
        rawf={}
        for k in insts:
            try:
                rows=await fetch_funding(client,INST[k])
                if rows and isinstance(rows[0],dict) and rows[0].get('instId')==INST[k]: rawf[k]=rows[0]; cache_funding(INST[k],rows[0])
            except ValueError: continue
            except httpx.HTTPStatusError as exc:
                # One instrument's transient 4xx/5xx must not drop the whole tick; 429 propagates.
                if exc.response is not None and exc.response.status_code==429: raise
                continue
            except httpx.TransportError: continue
        return quotes,rawf
    quotes,rawf=await snapshot()
    now=int(time.time()*1000); signals={}
    initial_funding={k:v for k,r in rawf.items() if (v:=valid_funding(r,now,k)) is not None}
    # Under a Binance spot ban skip candles entirely (no orphaned OKX candle requests).
    in_window=2000<=now%STEP<=ENTRY_WINDOW; win=now//STEP*STEP
    absent=[k for k in SYMBOLS if k not in insts]
    if in_window and market.blocked['binance']>time.time():
        capture_window('v2',win,list(insts),absent,skipped='binance_blocked')
    if in_window and market.blocked['binance']<=time.time():
        capture_window('v2',win,list(insts),absent)
        gate=asyncio.Semaphore(4)
        async def pair(k):
            t0=time.monotonic()
            try:
                async with gate:
                    waited=(time.monotonic()-t0)*1000
                    if market.blocked['binance']>time.time(): record_capture('v2','binance_blocked',k,win,waited); return k,None
                    a,c=await asyncio.gather(
                        spot_get(client,'/api/v3/klines',{'symbol':k,'interval':'5m','limit':3}),
                        okx_get(client,'/api/v5/market/candles',{'instId':INST[k],'bar':'5m','limit':4}))
                    v=closed_pair(a,okx_rows(c),int(time.time()*1000))
                    record_capture('v2','ok' if v is not None else 'not_closed_or_late',k,win,waited,v['close'] if v else None)
                    return k,v
            except (ValueError,KeyError,TypeError,OverflowError): record_capture('v2','bad_bars',k,win); return k,None
            except BaseException as exc:
                st=getattr(getattr(exc,'response',None),'status_code',None)
                record_capture('v2',f'http_{st}' if st else type(exc).__name__,k,win); raise
        pairs=await asyncio.gather(*(pair(k) for k in insts),return_exceptions=True)
        for result in pairs:
            if isinstance(result,BaseException):
                if getattr(getattr(result,'response',None),'status_code',0) in (418,429): raise result
                continue
            k,v=result
            if v is not None: signals[k]=v
        quotes,rawf=await snapshot()
    now=int(time.time()*1000)
    funding=Funding({k:min(v,initial_funding.get(k,v)) for k,r in rawf.items() if (v:=valid_funding(r,now,k)) is not None})
    funding.src={k:funding_src(rawf[k]) for k in funding}
    if in_window: capture_finalize('v2',win,quotes,signals,funding)
    return quotes,signals,funding,now


async def worker(runtime,url):
    import httpx
    from market_data import market
    ready=False;pending_cooldown=0.;exits=None
    async def legs_of(client,st):
        insts=await instruments(client)
        return {k:(INST[k],insts[k]) for k in st['positions'] if k in insts and k in INST}
    try:
        while True:
            try:
                async with httpx.AsyncClient(timeout=8.,limits=httpx.Limits(max_connections=8,max_keepalive_connections=4)) as client:
                    while True:
                        if not ready: await asyncio.to_thread(init_db,url);ready=True
                        if exits is None or exits.done(): exits=asyncio.create_task(independent_exit_loop(runtime,url,legs_of))
                        # Restore own persisted ban on restart and respect live shared
                        # guard; never invoke even a single provider request under cooldown.
                        if pending_cooldown:
                            await asyncio.to_thread(persist_cooldown,url,pending_cooldown)
                            pending_cooldown=0.
                        deadline=max(await asyncio.to_thread(read_cooldown,url),market.blocked['binance'])
                        spot_banned=deadline>time.time()
                        if spot_banned:
                            # Restore the persisted Binance ban into the shared guard: spot candle
                            # requests then fail before any network call. V2 keeps managing open
                            # OKX positions (quotes/funding) instead of sleeping through the ban.
                            market.blocked['binance']=max(market.blocked['binance'],deadline)
                            await asyncio.to_thread(persist_cooldown,url,deadline)
                        quotes,signals,funding,now=await capture(client)
                        state=await asyncio.to_thread(commit_tick,url,quotes,signals,funding,now)
                        runtime.update(status=('WAIT_API_COOLDOWN' if spot_banned else 'RUNNING') if state.get('fresh_quotes',0)>0 else 'WAIT_DATA',
                                       last_error='BinanceSpotCooldown' if spot_banned else None,verified_at=int(time.time()*1000))
                        publish_state(runtime,state)
                        await asyncio.sleep(20)
            except asyncio.CancelledError: raise
            except Exception as exc:
                runtime.update(status='WAIT_DATA_OR_DB',last_error=type(exc).__name__)
                pending_cooldown=max(pending_cooldown,market.blocked['binance'])
                if ready:
                    try:
                        if pending_cooldown: await asyncio.to_thread(persist_cooldown,url,pending_cooldown)
                        # Failed source capture creates a known uncertainty interval.
                        # Persist it even if no executable quote exists; do not make a fill.
                        state=await asyncio.to_thread(commit_tick,url,{},{},{},int(time.time()*1000))
                        publish_state(runtime,state)
                    except Exception:
                        runtime.update(last_error='CaptureAndPersistenceUnavailable')
                # 20 s (not 60): a single failed tick must not exceed MAX_FUNDING_GAP and
                # quarantine every open trade; Binance bans are still enforced by the shared guard.
                await asyncio.sleep(20)
    finally:
        if exits is not None: await stop_task(exits)
        # Runs even when cancellation is raised inside the error handler or
        # while waiting on its DB write. Requeue a bounded idempotent max-save
        # after cancellation, instead of relying on sibling except clauses.
        deadline=max(pending_cooldown,market.blocked['binance'])
        if ready and deadline>time.time():
            try:
                await asyncio.wait_for(asyncio.shield(asyncio.to_thread(persist_cooldown,url,deadline)),timeout=8.)
            except Exception:
                runtime.update(status='WAIT_API_COOLDOWN',last_error='ShutdownCooldownPersistenceUnavailable')
                print('SPOT_LED_FORWARD shutdown cooldown persistence unavailable',flush=True)


def install(app,core):
    from fastapi.responses import JSONResponse
    runtime={'status':'STARTING','last_error':None,'state':None,'verified_at':0};task=None
    @app.on_event('startup')
    async def start():
        nonlocal task
        if os.getenv('RENDER_SERVICE_ID')!=SERVICE or not getattr(core,'DATABASE_URL',None):
            runtime['status']='DISABLED_OTHER_SERVICE_OR_NO_DB';return
        if task is None or task.done(): task=asyncio.create_task(worker(runtime,core.DATABASE_URL))
    @app.on_event('shutdown')
    async def stop():
        if task is not None:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass
    @app.get('/spot-led-forward/trades')
    async def trades():
        from fastapi.responses import HTMLResponse
        if runtime['status']=='DISABLED_OTHER_SERVICE_OR_NO_DB':
            return HTMLResponse(trades_html([],None),headers={'Cache-Control':'no-store'})
        try:
            state,events,at=await asyncio.to_thread(trades_snapshot,core.DATABASE_URL)
        except Exception:
            return HTMLResponse('<!doctype html><meta charset="utf-8"><p>Obchody jsou dočasně nedostupné (databáze).</p><p><a href="/">Zpět</a></p>',status_code=503,headers={'Cache-Control':'no-store'})
        return HTMLResponse(trades_html(events,state,snapshot_at=at),headers={'Cache-Control':'no-store'})
    @app.get('/spot-led-forward/status')
    async def status():
        s=runtime.get('state');fresh=0<=int(time.time()*1000)-runtime['verified_at']<90000
        provisional=account_provisional(s)
        return JSONResponse(dict(build=BUILD,mode='EXPERIMENTAL_PAPER_UNVALIDATED',orders_enabled=False,
            target_trades_per_day=100,symbols=SYMBOLS,running=bool(task and not task.done()),
            healthy=bool(fresh and runtime['status']=='RUNNING'),status=runtime['status'],
            last_error=runtime['last_error'],verified_at=runtime['verified_at'],account=s,
            exit_monitor={k:runtime.get(k) for k in ('exit_verified_at','exit_error','exit_cycle_ms','exit_funding_missing','exit_quote_missing')},
            net_cost_verifiable=bool(s and not provisional),
            accounting_provisional=provisional,
            unresolved_quarantine_pnl=quarantine_pnl(s),
            funding_diag=FUNDING_DIAG,capture_diag=capture_summary('v2'),exit_verified_at=runtime.get('exit_verified_at'),exit_error=runtime.get('exit_error'),
            quarantine=quarantine_stats(s),
            okx_requests=OKX_GATE.requests,okx_cooldown_seconds=max(0,math.ceil(OKX_GATE.blocked-time.time())),
            limitations='Binance spot signal + OKX USDT swap execution leg (cross-venue, V2). Observed bid/ask + adverse fill and fees; OKX lot sizes; funding-window avoidance; no fills during stale data; funding-uncertain trades quarantined and excluded from net P/L; no real orders; execution depth approximated by top-of-book. Not validated.',
            ),headers={'Cache-Control':'no-store'})


CARD='''<div class="card" id="spotLedForward"><h3>SPOT-LED MULTI 5m · V2 OKX · experimentální PAPER · kontrolní baseline (fixní 15 min)</h3>
<p>12 párů · signál Binance spot, obchod OKX swap · počáteční virtuální účet 10 000 USDT · bez skutečných objednávek · cíl 100 obchodů/den, zatím neověřeno.</p>
<p id="spotLedForwardInfo">Čekám na ověření dat…</p><p id="spotLedForwardQ"></p><a href="/spot-led-forward/trades">Seznam obchodů</a> · <a href="/spot-led-forward/status">Technický detail</a></div>
<script>(()=>{let seq=0;async function refresh(){let my=++seq;let e=document.getElementById('spotLedForwardInfo'),g=document.getElementById('spotLedForwardQ');let clear=()=>{if(g){g.textContent='';g.style.color='';}};try{let r=await fetch('/spot-led-forward/status',{cache:'no-store'});let d=await r.json();if(my!==seq)return;let a=d.account;if(!a||!d.healthy){e.textContent='Čeká / neověřený stav dat';clear();return;}let n=v=>Number(v).toLocaleString('cs-CZ',{maximumFractionDigits:2});let day=a.daily[new Date().toISOString().slice(0,10)];e.textContent=(a.halted?'Pozastaveny nové vstupy':'Běží PAPER')+' · data '+a.fresh_quotes+'/12 · otevřeno '+Object.keys(a.positions).length+' · uzavřeno dnes (UTC) '+(day?day.closed:0)+' / cíl 100 · celkem '+a.trades+(a.incomplete_cost_trades?' (karanténa '+a.incomplete_cost_trades+')':'')+' · '+(d.net_cost_verifiable?'čisté P/L '+n(a.net_pnl)+' USDT':'náklady neověřené, P/L nehodnotit');'''+QUARANTINE_JS+'''}catch(x){if(my!==seq)return;e.textContent='Stav nedostupný';clear();}}refresh();setInterval(()=>{if(!document.hidden)refresh()},20000)})();</script>'''


def enhance(html):
    marker='<div class="card muted" id="health">'
    if 'id="spotLedForward"' in html: return html
    return html.replace(marker,CARD+marker,1) if marker in html else html.replace('</body>',CARD+'</body>',1)


