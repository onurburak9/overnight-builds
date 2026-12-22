"""What can be guessed from everything list.json ships about a game before a reveal, plus the interval
for exact starts, plus whether 'close at the end' shifts by season or yardstick."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score as auc
from dropin.menu import options,pick,price_for
from dropin.windows import surprise,worth_start
d=pd.read_parquet('/tmp/data/wp.parquet');d=d[d.season>=2023];F=[4,3,1];G={}
for (y,g),x in d.groupby(['season','game_id'],sort=False):
    t=x['min'].to_numpy();v=surprise(x.wp.to_numpy());G.setdefault(y,[]).append((t,v,options(t,v,x.elapsed.to_numpy()),abs(x.margin.iloc[-1]),int(x.period_number.max()>4),int(x.home_win.iloc[0]),x.home_team_spread.iloc[0]))
pr=[price_for([g[2] for g in G[2026]],n) for n in(20,30,45)]
P={y:np.array([[pick(g[2],r,f) for r,f in zip(pr,F)] for g in G[y]]) for y in G};R={}
rng=np.random.default_rng(0);tr=[2023,2024,2025]
X=lambda y,p=True:np.array([[g[6],abs(g[6]),*(P[y][i] if p else [])] for i,g in enumerate(G[y])])
for nm,f in dict(winner=lambda g:g[5],overtime=lambda g:g[4],within5=lambda g:int(g[3]<=5)).items():
    y0=np.concatenate([[f(g) for g in G[y]] for y in tr])
    for Y in(2026,2027):
        z=np.array([f(g) for g in G[Y]]);a=LogisticRegression().fit(np.concatenate([X(y,False) for y in tr]),y0).predict_proba(X(Y,False))[:,1]
        b=RandomForestClassifier(300,min_samples_leaf=20,random_state=0,n_jobs=-1).fit(np.concatenate([X(y) for y in tr]),y0).predict_proba(X(Y))[:,1]
        di=[auc(z[w],b[w])-auc(z[w],a[w]) for w in rng.integers(0,len(z),(500,len(z))) if 0<z[w].sum()<len(z)]
        R[f'{nm}|{Y}']=dict(pregame=round(auc(z,a),3),shipped=round(auc(z,b),3),lift_ci=np.percentile(di,[2.5,97.5]).round(3).tolist());print(nm,Y,R[f'{nm}|{Y}'])
for Y in(2026,2027):
    for lab,r,f in zip(('30min','hour','evening'),pr,F):
        ch=[g for g in G[Y] if pick(g[2],r,f)];Mo=np.mean([g[2][pick(g[2],r,f)-1][0] for g in ch]);a,z=0,.5
        for _ in range(30):
            q=(a+z)/2;a,z=(q,z) if np.mean([g[0][-1]-worth_start(g[0],g[1],q) for g in ch])>Mo else (a,q)
        e=np.array([g[1][g[0]>=worth_start(g[0],g[1],z)].sum() for g in ch]);x=np.array([g[1][g[0]>=g[0][-1]-Mo].sum() for g in ch]);w=rng.integers(0,len(ch),(2000,len(ch)))
        R[f'exact|{Y}|{lab}']=dict(gain=round(e.mean()/x.mean()-1,3),ci=np.percentile(e[w].mean(1)/x[w].mean(1)-1,[2.5,97.5]).round(3).tolist(),avg_minutes=round(float(Mo)));print('exact',Y,lab,R[f'exact|{Y}|{lab}'])
json.dump(R,open('/tmp/night/shipped_leak.json','w'),indent=1)
s=pd.read_parquet('/tmp/data/still.parquet')
for l,k in((10,12),(15,24),(8,6)):
    z=s[s.lead.between(l-2,l+2)&(s.left==k)].groupby('season').live.agg(['mean','size']);z['se']=np.sqrt(z['mean']*(1-z['mean'])/z['size']);print(f'about {l} up, {k} left by season',z.round(3).to_dict('index'))
