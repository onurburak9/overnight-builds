"""(1) Per-game starts vs a fixed last-N rule at the SAME average watching time.
(2) What the pre-reveal information gives away. Tuned on 2025-26; pass 2027 for this season."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_predict
from sklearn.metrics import roc_auc_score as auc
from dropin import windows as W
d=pd.read_parquet('/tmp/data/wp.parquet');rng=np.random.default_rng(0)
games=[(s,g['min'].to_numpy(),W.surprise(g.wp.to_numpy()),g.elapsed.to_numpy(),abs(g.margin.iloc[-1]),g.period_number.max()>4,g.home_win.iloc[0],g.home_team_spread.iloc[0]) for (s,_),g in d[d.season>=2023].groupby(['season','game_id'],sort=False)]
def total(gs,rule):
    """minutes and drama per game under a rule t,v -> start"""
    a=[(t[-1]-(s:=rule(t,v)),v[t>=s].sum()) for _,t,v,*_ in gs];return np.array(a)
def leaks(gs,tiers):
    X=[];
    for _,t,v,e,*_ in gs:
        cap=2760 # never point later than Q4 2:00
        row=[np.searchsorted(tiers,v.sum())]
        for n in(10,20,30,45):
            s,_b=W.best(t,v,n);row.append(min(e[np.searchsorted(t,s)],cap)//120)
        X.append(row)
    return np.array(X,float)
R={}
past=[g for g in games if g[0]==2026];now=[g for g in games if g[0]==2027];old=[g for g in games if g[0]<=2025]
for N in(20,30,45):
    lo,hi=0,.2
    for _ in range(25):  # rate giving mean N minutes on 2026
        r=(lo+hi)/2;m=total(past,lambda t,v:W.worth_start(t,v,r))[:,0].mean();lo,hi=(r,hi) if m>N else (lo,r)
    a=total(now,lambda t,v:W.worth_start(t,v,r));M=a[:,0].mean()
    lo2,hi2=0,150
    f=total(now,lambda t,v:t[-1]-M)
    # fixed rule is given exactly the same average minutes
    df=a[:,1]-f[:,1];b=rng.integers(0,len(df),(2000,len(df)));ci=np.percentile(a[b,1].mean(1)/f[b,1].mean(1)-1,[2.5,97.5])
    R[N]=dict(rate=round(r,4),minutes=round(M,1),per_game=round(a[:,1].mean(),3),fixed=round(f[:,1].mean(),3),gain=round(a[:,1].mean()/f[:,1].mean()-1,3),ci=ci.round(3).tolist(),skipped=round(float((a[:,0]<1).mean()),2));print(N,R[N])
tiers=np.quantile([g[2].sum() for g in old],[.5,.8])
A,B=leaks(old+past,tiers),leaks(now,tiers);S=lambda gs:np.c_[[g[7] for g in gs],[abs(g[7]) for g in gs]]
tr=old+past
for nm,ix,f in(('winner',6,int),('overtime',5,int),('final within 5',4,lambda x:int(x<=5))):
    y=np.array([f(g[ix]) for g in tr]);z=np.array([f(g[ix]) for g in now])
    base=LogisticRegression().fit(S(tr),y).predict_proba(S(now))[:,1]
    P=lambda a,s:np.c_[a,s]
    m=RandomForestClassifier(400,min_samples_leaf=15,random_state=0,n_jobs=-1).fit(P(A,S(tr)),y).predict_proba(P(B,S(now)))[:,1]
    m2=RandomForestClassifier(400,min_samples_leaf=15,random_state=0,n_jobs=-1).fit(P(A[:,1:],S(tr)),y).predict_proba(P(B[:,1:],S(now)))[:,1]
    m3=RandomForestClassifier(400,min_samples_leaf=15,random_state=0,n_jobs=-1).fit(P(A[:,3:4],S(tr)),y).predict_proba(P(B[:,3:4],S(now)))[:,1]
    R[nm]=dict(n=int(z.sum()),pregame=round(auc(z,base),3),tier_and_starts=round(auc(z,m),3),starts_only=round(auc(z,m2),3),one_start=round(auc(z,m3),3));print(nm,R[nm])
R['tiers']=tiers.tolist();json.dump(R,open('/tmp/night/gain_leak.json','w'),indent=1)
