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

if __name__=='__main__':
    import json,sys
    with open(sys.argv[1],encoding='utf8') as f: rows=json.load(f)
    for bp in (2,4): print(bp,evaluate(rows,bp))
