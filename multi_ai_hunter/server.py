"""Read-only public market feed. Isolated PAPER control, no exchange account."""
import json, os, time, threading, math
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import urlopen
from urllib.parse import urlencode
from hunter import candidate, evaluate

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
    with lock: state[section][s]=d
    print(json.dumps([section,s,d]),flush=True)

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
            if any(d['status']=='ERROR' for d in state['feed'].values()) and t%3600:
                last=None

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ('/','/healthz','/status'):
            self.send_error(404);return
        with lock:
            body=json.dumps({'process':'up'} if self.path=='/healthz' else dict(state,now=time.time()),indent=2).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers();self.wfile.write(body)

if __name__=='__main__':
    server=ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','10000'))),Handler)
    threading.Thread(target=worker,daemon=True).start()
    server.serve_forever()
