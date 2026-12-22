"""Could you get the same picks from the final margin alone? Same average minutes for both.
Rule: watch from halftime every game that finished within c points. c and the comparison set on 2025-26."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from dropin.menu import options,pick,price_for
from dropin.windows import surprise,moves
d=pd.read_parquet('/tmp/data/wp.parquet');d=d[d.season>=2026];G={}
for (y,g),x in d.groupby(['season','game_id'],sort=False):
    t=x['min'].to_numpy();q=x.wp.to_numpy();m=x.margin.to_numpy();e=x.elapsed.to_numpy();v=surprise(q);G.setdefault(y,[]).append(dict(t=t,v=v,mv=moves(q),o=options(t,v,e),fin=abs(m[-1]) if x.period_number.max()<=4 else 0,cl=(e>=2580)&(abs(m)<=5),ld=np.r_[0,(np.sign(m[1:])!=np.sign(m[:-1]))]*(m!=0)))
rng=np.random.default_rng(0);R={}
for lab,n,f in(('30min',20,4),('hour',30,3)):
    r=price_for([g['o'] for g in G[2026]],n)
    P={y:np.array([pick(g['o'],r,f) for g in G[y]]) for y in G};M={y:np.array([g['o'][k-1][0] if k else 0 for g,k in zip(G[y],P[y])]) for y in G}
    q=f-1;cost=lambda y,c:np.mean([g['o'][q][0] if g['fin']<=c else 0 for g in G[y]])
    c=min(range(1,40),key=lambda c:abs(cost(2026,c)-M[2026].mean()))
    for y in G:
        A=M[y];B=np.array([g['o'][q][0] if g['fin']<=c else 0 for g in G[y]]);B=B*0+np.where([g['fin']<=c for g in G[y]],A.sum()/max(1,sum(g['fin']<=c for g in G[y])),0) # equalise minutes
        S=lambda k,X:np.array([g[k][g['t']>=g['t'][-1]-x-1e-9].sum() if x else 0 for g,x in zip(G[y],X)],float);w=rng.integers(0,len(A),(2000,len(A)));o={}
        for k in('v','mv','cl','ld'):
            a,b=S(k,A),S(k,B);o[k]=[round(a.sum()/b.sum()-1,3),*np.percentile(a[w].sum(1)/b[w].sum(1)-1,[2.5,97.5]).round(3).tolist()]
        same=np.mean((A>0)==np.array([g['fin']<=c for g in G[y]]));R[f'{lab}|{y}']=dict(margin=c,agree=round(float(same),3),**o);print(lab,y,R[f'{lab}|{y}'])
json.dump(R,open('/tmp/night/trivial_rule.json','w'),indent=1)
