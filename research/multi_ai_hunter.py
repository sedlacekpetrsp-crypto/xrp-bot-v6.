"""Read-only public market feed. Isolated PAPER control, no exchange account."""
import json, os, time, threading, math
from concurrent.futures import ThreadPoolExecutor
import queue
from urllib.request import urlopen
from urllib.parse import urlencode
"""Offline paired PAPER evaluator. No network or order interface."""
from math import isfinite
from statistics import median

def candidate(buy, sell, history, spread_bp):
    if len(history)!=24 or not all(isfinite(x) and x>=0 for x in [buy,sell,spread_bp,*history]):
        return False
    total=buy+sell
    return (median(history)>0 and total>=2*median(history)
            and buy-sell>=0.35*total and spread_bp<=5)

def evaluate(rows, slip_bp=2):
    if slip_bp not in (2,4): raise ValueError('slippage')
    rate=(9.5+slip_bp)/10000
    names=('rules','single','team')
    pnl=dict.fromkeys(names,0.)
    count=dict.fromkeys(names,0)
    missing=0
    seen=set()
    for r in rows:
        t=r['close']
        key=(t,r['symbol'])
        if key in seen or t%3600 or r['symbol'] not in ('BTCUSDT','ETHUSDT','SOLUSDT','XRPUSDT'):
            raise ValueError('duplicate or invalid hour/symbol')
        seen.add(key)
        if not candidate(r['buy'],r['sell'],r['history'],r['spread_bp']): continue
        a,b=r['ask'],r['bid_exit']
        if not (0<a< float('inf') and 0<b<float('inf') and t+30<=r['entry_ts']<t+31
                and t+3570<=r['exit_ts']<t+3571):
            raise ValueError('missing or invalid execution')
        votes=[]
        for role in ('chatgpt','grok','claude','dot'):
            v=r['votes'].get(role)
            votes.append(v['allow'] if v and t<=v['received']<t+30 and type(v['allow']) is bool else None)
        missing+=None in votes
        trade=500*((b/a)*(1-rate)-(1+rate))
        for name,allow in zip(names,(True,votes[0],all(votes))):
            cost=0 if name=='rules' else r[name+'_cost']
            if not isfinite(cost) or cost<0: raise ValueError('cost')
            pnl[name]-=cost
            if allow:
                count[name]+=1
                pnl[name]+=trade
    return dict(net_usdt=pnl,trades=count,incomplete=missing,
                team_minus_rules=pnl['team']-pnl['rules'],team_minus_single=pnl['team']-pnl['single'])



symbols=['BTCUSDT','ETHUSDT','SOLUSDT','XRPUSDT']
state={'mode':'PAPER','AI':'OFF_NO_VOTES','orders_enabled':False,'feed':{},'control':{}}
lock=threading.Lock()

def get(path,**params):
    for host in ('data-api.binance.vision','api.binance.com'):
        try:
            with urlopen('https://'+host+'/api/v3/'+path+'?'+urlencode(params),timeout=3) as f:
                return json.load(f)
        except Exception as e:
            error=type(e).__name__+' '+str(getattr(e,'code',''))
    raise RuntimeError(error)

def book(s):
    d=get('depth',symbol=s,limit=20)
    ts=time.time()
    b,a=float(d['bids'][0][0]),float(d['asks'][0][0])
    if not 0<b<=a<math.inf: raise ValueError('book')
    return d,ts,20000*(a-b)/(a+b)

def fill(levels,amount,buy):
    result=0
    for p,q in levels:
        p,q=float(p),float(q)
        if not (0<p<math.inf and 0<q<math.inf): raise ValueError('level')
        take=min(amount,q*p if buy else q)
        result+=take/p if buy else take*p
        amount-=take
        if amount<=0: return result
    raise ValueError('depth')

def scan(s,t):
    _,ts,spread=book(s)
    k=get('klines',symbol=s,interval='15m',endTime=t*1000-1,limit=25)
    if len(k)!=25 or any(x[0]!=(t-(25-i)*900)*1000 or x[6]!=x[0]+899999 for i,x in enumerate(k)):
        raise ValueError('gap')
    buy=float(k[-1][10]); sell=float(k[-1][7])-buy
    history=[float(x[7]) for x in k[:-1]]
    if not all(math.isfinite(v) and v>=0 for v in [buy,sell,*history]): raise ValueError('volume')
    eligible=t%3600==0 and t<=ts<t+1 and time.time()<t+30
    r=dict(symbol=s,close=t,buy=buy,sell=sell,history=history,spread_bp=spread)
    signal=candidate(buy,sell,history,spread)
    return r,dict(quote_ts=ts,close=t,spread_bp=round(spread,4),volume_usdt=buy+sell,
                  status=('SIGNAL' if signal else 'NO_SIGNAL') if eligible else 'PREVIEW')

def report(section,s,d):
    with lock:
        state[section][s]=d
        if section=='feed' and d['close']%3600==0:
            state.setdefault('hour',{})[s]=d
    print("HUNTER_V1",json.dumps([section,s,d]),flush=True)
    try: events.put_nowait((section,s,d))
    except queue.Full: state['archive']='QUEUE_FULL'

def wait_until(target):
    time.sleep(max(0,target-time.time()))

def control(r):
    s,t=r['symbol'],r['close']
    try:
        wait_until(t+30)
        d,start,_=book(s)
        if not t+30<=start<t+31: raise ValueError('entry_window')
        qty=fill(d['asks'],500,True)
        report('control',s,dict(close=t,status='PAPER_OPEN',ask=500/qty))
        wait_until(t+3570)
        d,end,_=book(s)
        bid=fill(d['bids'],qty,False)/qty
        row=dict(r,entry_ts=start,exit_ts=end,ask=500/qty,bid_exit=bid,votes={},single_cost=0,team_cost=0)
        report('control',s,dict(close=t,status='PAPER_CLOSED',row=row,
               rules_net_usdt=evaluate([row])['net_usdt']['rules'],
               stress_usdt=evaluate([row],4)['net_usdt']['rules']))
    except Exception as e:
        report('control',s,dict(close=t,status='INVALID',reason=str(e)[:50]))

def update(s,t):
    try:
        r,d=scan(s,t)
        report('feed',s,d)
        if d['status']=='SIGNAL':
            threading.Thread(target=control,args=(r,),daemon=True).start()
    except Exception as e:
        report('feed',s,dict(close=t,status='ERROR',reason=str(e)[:50]))

def worker():
    with ThreadPoolExecutor(4) as pool:
        last=None
        while True:
            now=time.time()
            t=int(now)//900*900
            if last!=t:
                list(pool.map(lambda s:update(s,t),symbols))
                last=t
            wait_until(min(t+900,(int(time.time())//60+1)*60))
            if any(d['status']=='ERROR' for d in state['feed'].values()):
                last=None

events=queue.Queue(128)

def archive():
    # Keep disk I/O off the timing-sensitive quote threads and main event loop.
    url=os.getenv('DATABASE_URL')
    if not url:
        state['archive']='NO_DATABASE'
        return
    import psycopg
    ready=False
    while True:
        section,s,d=events.get()
        for attempt in range(3):
            try:
                with psycopg.connect(url,connect_timeout=4) as db:
                    db.execute("SET LOCAL statement_timeout = '4s'")
                    if not ready:
                        db.execute("""CREATE TABLE IF NOT EXISTS multi_ai_hunter_v1_paper_events(
                        candle bigint, symbol text, kind text, status text, payload jsonb,
                        recorded_at timestamptz default now(), primary key(candle,symbol,kind,status))""")
                    db.execute("""INSERT INTO multi_ai_hunter_v1_paper_events
                    (candle,symbol,kind,status,payload) VALUES (%s,%s,%s,%s,%s::jsonb)
                    ON CONFLICT DO NOTHING""",(d['close'],s,section,d['status'],json.dumps(d)))
                if not ready: print('HUNTER_V1 archive connected',flush=True)
                ready=True
                state['archive']='POSTGRES'
                break
            except Exception as exc:
                state['archive']='ERROR'
                print('HUNTER_V1 archive error',type(exc).__name__,flush=True)
                time.sleep(3*(attempt+1))

def supervise():
    while True:
        try: worker()
        except Exception as e: print('HUNTER_V1 restart',type(e).__name__,flush=True)
        time.sleep(10)

def install(app):
    from fastapi.responses import JSONResponse
    @app.get('/multi-ai-hunter/status')
    async def status():
        with lock:
            return JSONResponse(dict(state,now=time.time(),running=getattr(app.state,'hunter_started',False)),
                                headers={'Cache-Control':'no-store'})
    @app.on_event('startup')
    async def start():
        if getattr(app.state,'hunter_started',False): return
        for task in (archive,supervise):
            threading.Thread(target=task,daemon=True,name='hunter-'+task.__name__).start()
        app.state.hunter_started=True
        print('HUNTER_V1 PAPER started',flush=True)

CARD="""<div class="card" id="multiAiHunterV1" style="border:2px solid #2dd4bf">
<h3>MULTI-AI HUNTER V1 · PAPER</h3>
<div id="hunterFeedV1">Ověřuji tržní data…</div>
<div class="muted">BTC · ETH · SOL · XRP | Spot bez páky | Kontrola každou celou hodinu</div>
<div id="hunterTradesV1"></div>
<div class="muted">Simulace podle pravidel · Hlasování AI vypnuto</div>
<a href="/multi-ai-hunter/status" style="color:#2dd4bf">Detail dat a simulací</a></div>
<script>
(()=>{async function updateHunter(){
const line=document.getElementById('hunterFeedV1'), info=document.getElementById('hunterTradesV1');
try{
const r=await fetch('/multi-ai-hunter/status',{cache:'no-store'});
const d=await r.json(),rows=Object.values(d.feed),ok=rows.filter(x=>x.quote_ts && d.now-x.quote_ts<960);
const last=Math.max(...ok.map(x=>x.quote_ts));
line.textContent='Aktuální data '+ok.length+'/4'+(ok.length?' · '+new Date(last*1000).toLocaleTimeString('cs-CZ'):'')+' · Archiv '+(d.archive==='POSTGRES'?'aktivní':'neověřen');
const trades=Object.values(d.control);
info.textContent='Otevřeno '+trades.filter(x=>x.status==='PAPER_OPEN').length+' · Poslední hodinové signály '+Object.values(d.hour||{}).filter(x=>x.status==='SIGNAL'&&d.now-x.close<3600).length;
}catch(e){line.textContent='Data nejsou dostupná';info.textContent='';}}
updateHunter();setInterval(()=>{if(!document.hidden)updateHunter()},30000)})();
</script>"""

def enhance(html):
    marker='<div class="card muted" id="health">'
    if marker in html: return html.replace(marker,CARD+marker,1)
    return html.replace('</body>',CARD+'</body>',1)
