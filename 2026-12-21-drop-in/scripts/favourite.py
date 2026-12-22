"""Does knowing the pre-game favourite sharpen "is it still a game"? Tuned on 2025-26, then this season."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier as H
from sklearn.metrics import brier_score_loss as bs
s=pd.read_parquet('/tmp/data/still.parquet')
d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','elapsed','margin','home_team_spread'])
sp=d.groupby('game_id').home_team_spread.first()
# spread seen from the leader's side: positive = the favourite leads
sign={}
for g,x in d.groupby('game_id',sort=False):
    e=x.elapsed.to_numpy();m=np.sign(x.margin.to_numpy())
    for k in range(1,48):
        i=np.searchsorted(e,2880-k*60,side='right')-1
        if i>=0: sign[g,k]=m[i]
s['fav']=[sign[g,k]*sp[g] for g,k in zip(s.g,s.left)];s['flat']=0.
rng=np.random.default_rng(0);R={}
def fit(a,t,cols,mono):
    return H(max_iter=150,learning_rate=.06,max_leaf_nodes=10,min_samples_leaf=1500,random_state=0,monotonic_cst=mono).fit(X(a,cols),a[t])
X=lambda a,c:np.c_[a.left,a.lead,a.lead/np.sqrt(a.left+.5),*[a[x] for x in c]]
for t in('live','back','flip'):
    for Y,train in((2026,s[s.season<=2025]),(2027,s[s.season<=2026])):
        a=train[train.lead>0];b=s[(s.season==Y)&(s.lead>0)]
        q0=fit(a,t,[],[0,-1,-1]).predict_proba(X(b,[]))[:,1];q1=fit(a,t,['fav'],[0,-1,-1,-1]).predict_proba(X(b,['fav']))[:,1]
        y=b[t].to_numpy();e=(q0-y)**2-(q1-y)**2;g=pd.factorize(b.g)[0];n=np.bincount(g);v=np.bincount(g,e);w=rng.integers(0,len(n),(2000,len(n)));bo=v[w].sum(1)/n[w].sum(1)
        cal=[]
        for k in range(5):
            m=(q0*5).astype(int).clip(0,4)==k
            if m.sum()<50: continue
            nn=np.bincount(g[m],minlength=len(n));dd=np.bincount(g[m],y[m]-q0[m],minlength=len(n));z=dd[w].sum(1)/nn[w].sum(1).clip(1);cal.append([k,round(float(q0[m].mean()),3),round(float(y[m].mean()),3),*np.percentile(z,[2.5,97.5]).round(3).tolist()])
        R[f'{t}|{Y}']=dict(brier=round(bs(y,q0),4),with_fav=round(bs(y,q1),4),gain_ci=np.percentile(bo,[2.5,97.5]).round(5).tolist(),cal=cal);print(t,Y,R[f'{t}|{Y}'])
raw=s[(s.season<=2026)&(s.lead.between(12,16))&(s.left==10)];raw=raw.assign(who=pd.cut(raw.fav,[-30,-5,0,5,30],labels=['big underdog leads','underdog leads','favourite leads','big favourite leads']));print(raw.groupby('who',observed=True)[['live','back','flip']].agg(['mean']).round(3).to_string(),raw.who.value_counts().to_dict())
json.dump(R,open('/tmp/night/favourite.json','w'),indent=1)
# by season, and the biggest leads lost
z=s[(s.lead>=15)&(s.left==24)].groupby('season').agg(n=('live','size'),live=('live','mean'),flip=('flip','mean')).round(3);print(z.T.to_string())
f=s[s.flip==1].sort_values('lead');print(f.groupby(pd.cut(f.left,[0,12,24,36,47])).lead.max())
