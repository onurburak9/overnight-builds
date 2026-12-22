"""Useful start times are spoilers. How coarse must they be, and what does coarseness cost?
Rule: watch from s to the end, s = best of the menu under a price per minute, or skip the game.
Price set on 2025-26 for a 30 minute average; numbers for the season given (default 2025-26)."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score as auc
from dropin import windows as W
Y=int(sys.argv[1]) if len(sys.argv)>1 else 2026
d=pd.read_parquet('/tmp/data/wp.parquet')
D={}
for (s,_),g in d[d.season>=2023].groupby(['season','game_id'],sort=False):
    D.setdefault(s,[]).append((g['min'].to_numpy(),W.surprise(g.wp.to_numpy()),g.elapsed.to_numpy(),abs(g.margin.iloc[-1]),int(g.period_number.max()>4),g.home_win.iloc[0],g.home_team_spread.iloc[0]))
M={'any play':None,'any play to Q4 6:00':list(range(0,2521,5)),'every 3 min to Q4 6:00':list(range(0,2521,180)),'quarter starts + Q4 6:00':[0,720,1440,2160,2520],'quarter starts':[0,720,1440,2160],'Q3, Q4':[1440,2160],'Q4 only':[2160]}
def pack(gs,menu):
    out=[]
    for t,v,e,*_ in gs:
        c=np.r_[np.cumsum(v[::-1])[::-1],0]
        if menu is None: i=np.arange(len(t))
        else: i=np.minimum(np.searchsorted(e,menu),len(t)-1)
        out.append((t[-1]-t[i],c[i],e[i]))
    return out
def choose(P,r):
    A=[]
    for m,c,e in P:
        z=c-r*m;k=len(z)-1-int(np.argmax(z[::-1]))
        A.append((m[k],c[k],e[k]) if z[k]>0 and m[k]>0 else (0,0,-1))
    return np.array(A)
R={}
for nm,menu in M.items():
    P=pack(D[2026],menu);lo,hi=0,.3
    for _ in range(22):
        r=(lo+hi)/2;lo,hi=(r,hi) if choose(P,r)[:,0].mean()>30 else (lo,r)
    old=choose(pack(D[2023]+D[2024]+D[2025],menu),r);new=choose(pack(D[Y],menu),r)
    fx=np.mean([v[t>=t[-1]-new[:,0].mean()].sum() for t,v,*_ in D[Y]])
    x=dict(minutes=round(new[:,0].mean(),1),drama=round(new[:,1].mean(),3),vs_fixed=round(new[:,1].mean()/fx-1,3),skip=round((new[:,2]<0).mean(),2))
    for k,ix,f in(('ot',4,int),('close',3,lambda q:int(q<=5)),('winner',5,int)):
        O=D[2023]+D[2024]+D[2025];y=np.array([f(g[ix]) for g in O]);z=np.array([f(g[ix]) for g in D[Y]])
        X=lambda c,G:np.c_[c[:,2],[g[6] for g in G]];B=lambda G:np.c_[[g[6] for g in G]]
        rf=lambda:RandomForestClassifier(200,min_samples_leaf=20,random_state=0,n_jobs=-1)
        x[k]=round(auc(z,rf().fit(X(old,O),y).predict_proba(X(new,D[Y]))[:,1]),2);x[k+'_pre']=round(auc(z,rf().fit(B(O),y).predict_proba(B(D[Y]))[:,1]),2)
    ot=np.array([g[4] for g in D[Y]]);s=new[:,2];x['p_ot_top']=round(max((ot[s==u].mean(),u) for u in np.unique(s) if (s==u).sum()>=25)[0],2) if menu and len(menu)<20 else None
    R[nm]=x;print(nm.ljust(26),x)
json.dump({k:{a:(None if b is None else float(b)) for a,b in v.items()} for k,v in R.items()},open(f'/tmp/night/frontier_{Y}.json','w'),indent=1)
