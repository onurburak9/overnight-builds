"""What ring.py does on real games, read through its own parser as ESPN-shaped boards, once a minute with minute-old scores.
Four ways to leave: by the rule of 7, never having turned it on, at the first lead of 15 in the first half, and at the first lead of 10 after halftime.
Every way is scored on 2021-25 ('fit', where the settings were chosen) and on the seasons since ('unseen'). A close finish: within 3 in the last 3 minutes or
overtime, after leaving. Caught: a ring at least 1 real minute before that, and at most 25 before. Also with a feed that fails: 1 request in 5, and one 10-minute outage."""
import json,sys,itertools;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from multiprocessing import get_context
import ring
from ring import Ring,Caller,parse
def shown(c): return f'{int(c)//60}:{int(c)%60:02d}' if c>=60 else f'{c:.1f}'
def board(p,c,h,a,state='in'):
    return dict(events=[dict(id='1',date='2026-01-01T00:00Z',competitions=[dict(competitors=[dict(homeAway='home',score=str(int(h)),team=dict(abbreviation='H')),dict(homeAway='away',score=str(int(a)),team=dict(abbreviation='A'))],status=dict(clock=c,displayClock=shown(c),period=int(p),type=dict(name='X',state=state)))])])
def left_at(e,m,how):
    L=(2880-e)/60;a=np.abs(m)
    z={'rule':(e>=1440)&(e<2880)&(a>L+7),'never on':e>=0,'15 in the first half':(e<1440)&(a>=15),'10 after halftime':(e>=1440)&(e<2160)&(a>=10)}[how];i=np.nonzero(z)[0];return i[0] if len(i) else None
def one(g,how,s,n,trouble='',late=6,gap=8,rearm=5,early=24,fast=True):
    e,m,t,p,c,h,a=g;o=left_at(e,m,how)
    if o is None: return None
    rng=np.random.default_rng([s,n]);off=t[o];q=np.nonzero((e>=2700)&(np.abs(m)<=3)&(np.arange(len(e))>o))[0]
    now=np.arange(rng.uniform(0,1),t[-1],1.);i=np.searchsorted(t,now-1,side='right')-1;z=(now>=off)&(i>=0)&(e[np.maximum(i,0)]>=e[o]);now,i=now[z],i[z];bad=np.zeros(len(now),bool)
    if trouble=='1 in 5 fail': bad=rng.random(len(now))<.2
    if trouble=='10 minutes out' and len(now): x=rng.uniform(off,t[-1]);bad=(now>=x)&(now<x+10)
    rings=[];lost=0;E,M,P=(e/60).tolist(),m.tolist(),p.tolist()
    if fast:
        w=Caller();w.LATE,w.GAP,w.REARM,w.EARLY=late,gap,rearm,early;rings+=[off]*(w.update(E[o],M[o],P[o])=='ring')      # already close when you start it: it says so at once
        for x,j in zip(now.tolist(),i.tolist()):
            if w.update(E[j],M[j],P[j])=='ring': rings.append(x)
    else:
        b=lambda j:parse(board(p[j],c[j],h[j],a[j]));r=Ring(b(o)['1']);y=r.step(b(o));rings+=[off]*bool(y and 'worth' in y)
        for x,j,k in zip(now,i,bad):
            y=r.step(None if k else b(j));lost+=bool(y and "can't see" in y)
            if y and 'worth' in y: rings.append(x)
    got=t[q[0]] if len(q) else None
    return dict(close=got is not None,caught=got is not None and any(1<=got-x<=25 for x in rings),rang=bool(rings),n=len(rings),idle=bool(rings) and got is None,told=bool(lost))
HOW=['rule','never on','15 in the first half','10 after halftime']
ALL={}
def task(x): n,h,seeds,k=x;return score(ALL[n],h,seeds,**k)
def run(J):
    with get_context('fork').Pool(4) as p: return p.map(task,J,chunksize=1)          # fork: the games are shared, not copied
def score(G,how,seeds,**k):
    S=[y for s in range(seeds) for y in (one(g,how,s,n,**k) for n,g in enumerate(G)) if y];f=lambda c:sum(y[c] for y in S)/seeds
    return {c:round(float(f(c)),1) for c in('close','caught','rang','n','idle','told')}|dict(games=round(len(S)/seeds))
if __name__=='__main__':
    d=pd.read_parquet('/tmp/data/states.parquet',columns=['season','game_id','elapsed','margin','min','period_number','clock_s','home_score','away_score'])
    ALL.update({n:[tuple(x[c].to_numpy(float) for c in('elapsed','margin','min','period_number','clock_s','home_score','away_score')) for _,x in d[b].groupby('game_id',sort=False)] for n,b in(('fit',d.season<=2025),('unseen',d.season>=2026))})
    if 'grid' in sys.argv:
        K=list(itertools.product((5,6,8),(5,8),(5,),(0,24)));R=iter(run([('fit',h,1,dict(late=l,gap=x,rearm=r,early=y)) for l,x,r,y in K for h in HOW]))
        for k in K:
            print(k,*[f"{h}: caught {v['caught']/v['close']:.1%} rings/game {v['n']/v['games']:.2f} idle {v['idle']/v['rang']:.0%}" for h in HOW for v in [next(R)]],sep=' | ')
        sys.exit()
    J=[(n,h,'') for n in ALL for h in HOW]+[('unseen','rule',x) for x in('1 in 5 fail','10 minutes out')]+[('unseen','never on',x) for x in('1 in 5 fail','10 minutes out')]
    R=dict(zip(['|'.join(j) for j in J],run([(n,h,1 if n=='fit' else 2,dict(trouble=x,fast=False)) for n,h,x in J])))
    for k,v in R.items(): print(k,v)
    json.dump(R,open('/tmp/night/ring_replay.json','w'),indent=1)
