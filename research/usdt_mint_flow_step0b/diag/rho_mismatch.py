"""Diagnostika MISMATCH ρ pokusu 3 (post-hoc, mimo frozen kód): stejná data, dvě cesty agregace x.
int = recount.py ((ΔC_ETH+ΔC_TRON)/1e6), perchain = audit.py (ΔC_ETH/1e6 + ΔC_TRON/1e6, float). Spouštět z kořene repa."""
import sys,json,gzip
sys.path.insert(0,'.')
import research.usdt_mint_flow_step0b.recount as R
out=sys.argv[1] if len(sys.argv)>1 else 'research/usdt_mint_flow_step0b/run'
src=json.load(open(f'{out}/sources.json'))
eth=R.state_flows(json.loads(gzip.decompress(open(f'{out}/state_eth.json.gz','rb').read())))
tr=R.flows(json.loads(gzip.decompress(open(f'{out}/events_tron.json.gz','rb').read())),set(src['TRON']['treasury']),R.ZERO['TRON'])
xi={o:(eth[o]+tr[o])/1e6 for o in eth}          # recount
xa={o:eth[o]/1e6+tr[o]/1e6 for o in eth}        # audit-styl (po řetězcích)
diff=[o for o in xi if xi[o]!=xa[o]]
print('dni s rozdilnym float x:',len(diff), 'max abs', max(abs(xi[o]-xa[o]) for o in diff) if diff else 0)
from collections import Counter
for name,x in (('int',xi),('perchain',xa)):
    vals=[x[o] for o in range(R.P0-1,R.P1)]
    c=Counter(vals); print(name,'ties(nonzero groups)',sum(1 for v,k in c.items() if k>1 and v!=0))
# recompute rho both ways
from math import log
braw=open(src['btc']['file'],'rb').read()
c={R.date.fromisoformat(l.split(',')[0]).toordinal():float(l.split(',')[1]) for l in gzip.decompress(braw).decode().splitlines()}
for name,x in (('int',xi),('perchain',xa)):
    a,b1,b7=[],[],[]
    for o in range(R.P0,R.P1+1):
        if not all(k in c for k in (o-1,o-2,o-8)): continue
        a.append(x[o-1]); b1.append(log(c[o-1]/c[o-2])); b7.append(log(c[o-1]/c[o-8]))
    ra=R.ranks(a); print(name, round(R.corr(ra,R.ranks(b1)),9), round(R.corr(ra,R.ranks(b7)),9))
