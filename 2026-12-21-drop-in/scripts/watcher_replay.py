"""What lead should ring your phone when scores arrive late? Scores checked every 60 seconds, each a minute old, averaged over 8 random starting
offsets. The lead is chosen on 2021-22 to 2024-25: the smallest that catches at least 8 in 10 of the games that got close after being switched off,
at least one real minute early. The seasons since are only scored. The viewer switches off by what is on screen (no delay); only the ring runs on late scores,
and scores from before the switch-off are ignored by their game clock."""
import json,sys;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from joblib import Parallel,delayed
from dropin.watcher import Watcher
K=list(range(3,13))
def polled(e,m,t,every,late,start):
    if not every: return t,np.arange(len(t))
    now=np.arange(start,t[-1]+late+every,every);i=np.searchsorted(t,now-late,side='right')-1;k=i>=0;return now[k],i[k]
def game(e,m,t,every,late,start,add=7):
    """None if never switched off, else (off minute, got close at, end, flipped, {k: ring minute})"""
    L=np.maximum(0,2880-e)/60;o=np.nonzero((e>=1440)&(e<2880)&(np.abs(m)>L+add))[0]
    if len(o)==0: return None
    off=t[o[0]];q=np.nonzero((e>=2700)&(np.abs(m)<=3)&(np.arange(len(e))>o[0]))[0];side=np.sign(m[o[0]]);r={}
    now,i=polled(e,m,t,every,late,start);z=(now>=off)&(L[i]<L[o[0]]);now,i=now[z],i[z];a=np.abs(m[i])
    for k in K:
        z=np.nonzero((a<=k)&(L[i]>.25))[0];r[k]=now[z[0]] if len(z) and now[z[0]]<t[-1] else None
    return off,t[q[0]] if len(q) else None,t[-1],int(np.sign(m[-1])==-side),r,L[o[0]]
def score(G,every,late,seeds):
    S=[]
    for s in range(seeds):
        rng=np.random.default_rng(s);c={k:dict(off=0,close=0,caught=0,rings=0,wasted=0,flips=0,flips_caught=0,warn=[],watch=[]) for k in K}
        for e,m,t in G:
            x=game(e,m,t,every,late,rng.uniform(0,every) if every else 0)
            if x is None: continue
            for k in K:
                d=c[k];r=x[4][k];ok=r is not None and x[1] is not None and x[1]-r>=1
                d['off']+=1;d['close']+=x[1] is not None;d['caught']+=ok;d['rings']+=r is not None;d['wasted']+=r is not None and x[1] is None;d['flips']+=x[3];d['flips_caught']+=x[3] and ok
                if ok: d['warn'].append(x[1]-r)
                if r is not None: d['watch'].append(x[2]-r)
        S.append(c)
    out={}
    for k in K:
        f=lambda n:float(np.mean([c[k][n] for c in S]));miss=[c[k]['close']-c[k]['caught'] for c in S]
        out[k]=dict({n:round(f(n),1) for n in('off','close','caught','rings','wasted','flips','flips_caught')},missed=round(float(np.mean(miss)),1),missed_range=[int(min(miss)),int(max(miss))],warning=round(float(np.mean([np.median(c[k]['warn']) for c in S])),1),watch=round(float(np.mean([np.median(c[k]['watch']) for c in S])),1),watch_mean=round(float(np.mean([np.mean(c[k]['watch']) for c in S])),1))
    return out
if __name__=='__main__':
    d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','elapsed','margin','min'])
    G={n:[(x.elapsed.to_numpy(float),x.margin.to_numpy(float),x['min'].to_numpy(float)) for _,x in d[b].groupby('game_id',sort=False)] for n,b in(('fit',d.season<=2025),('unseen',d.season>=2026),('last',d.season==2026))}
    allc={n:sum(bool(((e>=2700)&(abs(m)<=3)).any() or abs(m[np.searchsorted(e,2700,side='right')-1])<=3) for e,m,_ in v) for n,v in G.items()}
    J=[('fit',1,1,8),('unseen',1,1,8),('last',1,1,8),('fit',0,0,1),('unseen',0,0,1),('unseen',.5,.5,8),('unseen',2,1,8)]
    R=dict(zip([f'{n}|{a}|{b}' for n,a,b,_ in J],Parallel(4)(delayed(score)(G[n],a,b,s) for n,a,b,s in J)))
    pick=min(k for k in K if R['fit|1|1'][k]['caught']>=.8*R['fit|1|1'][k]['close'])
    # the live class must agree with the fast version above
    rng=np.random.default_rng(5);same=n=0
    for e,m,t in G['unseen']:
        for every,late in((0,0),(1,1)):
            st=rng.uniform(0,every) if every else 0;x=game(e,m,t,every,late,st);w=Watcher(add=99,ring_at=pick);off=ring=None
            for a,j in zip(*polled(e,m,t,every,late,st)):
                if x and off is None and a>=x[0]: off=x[0];w.turn_off(x[5])
                if w.update(max(0,2880-e[j])/60,m[j])=='ring' and off is not None and ring is None and a<t[-1]: ring=a
            n+=1;same+=(off,ring)==((x[0],x[4][pick]) if x else (None,None))
    days=int(d[d.season==2026].game_id.nunique());print('pick',pick,'live class agrees',same,'of',n,'all close',allc)
    for q,v in R.items():
        print(q);[print('  ',k,v[k]) for k in (6,pick-1,pick,pick+1)]
    json.dump(dict(pick=pick,agree=[same,n],all_close=allc,runs=R),open('/tmp/night/watcher.json','w'),separators=(',',':'))
