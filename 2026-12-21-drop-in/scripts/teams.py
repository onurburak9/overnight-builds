"""Do some teams come back (or blow leads) more than the odds say? Leftover = what happened minus the odds from a model
that knows the lead, the time, and the pre-game spread, fitted on the OTHER seasons. One moment per
game and trailing team: the first whole minute from halftime to 6 minutes left when it is behind by 8 or more. Main question 'live'.
The first version averaged every such moment in a game. That favours short-lived leads and made every team look about 6 points better
than its odds, so it was dropped; picking the first moment doesn't look ahead."""
import os;os.environ["OMP_NUM_THREADS"]="1"
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from joblib import Parallel,delayed
from sklearn.ensemble import HistGradientBoostingClassifier as H
from dropin.teams import *
s=pd.read_parquet('/tmp/data/still.parquet')
d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','elapsed','margin','home_team_abbrev','away_team_abbrev','game_date'])
side={};info={}
for g,x in d.groupby('game_id',sort=False):
    e=x.elapsed.to_numpy();m=x.margin.to_numpy();info[g]=(x.home_team_abbrev.iloc[0],x.away_team_abbrev.iloc[0],str(x.game_date.iloc[0]))
    for k in range(1,48):
        i=np.searchsorted(e,2880-k*60,side='right')-1
        if i>=0: side[g,k]=np.sign(m[i])
s['side']=[side[a] for a in zip(s.g,s.left)];s=s[s.lead>0]
X=lambda a:np.c_[a.left,a.lead,a.lead/np.sqrt(a.left+.5),a.fav]
Z=s[(s.left<=24)&(s.left>=6)&(s.lead>=8)].copy();Z['home']=[info[g][0] for g in Z.g];Z['away']=[info[g][1] for g in Z.g];Z['date']=[info[g][2] for g in Z.g]
Z['behind']=np.where(Z.side>0,Z.away,Z.home);Z['ahead']=np.where(Z.side>0,Z.home,Z.away)
def one(y,t):
    a=s[s.season!=y];b=Z[Z.season==y]
    return y,t,H(max_iter=150,learning_rate=.06,max_leaf_nodes=10,min_samples_leaf=1500,random_state=0,monotonic_cst=[0,-1,-1,-1]).fit(X(a),a[t]).predict_proba(X(b))[:,1]
for y,t,p in Parallel(4)(delayed(one)(y,t) for y in range(2022,2028) for t in('live','flip')): Z.loc[Z.season==y,'q_'+t]=p
for t in('live','flip'): Z['r_'+t]=Z[t]-Z['q_'+t]
G=Z.sort_values('left',ascending=False,kind='stable').drop_duplicates(['g','behind'])[['season','date','g','behind','ahead','left','lead','r_live','r_flip','q_live','live','flip','fav']].sort_values('date',kind='stable').reset_index(drop=True)
G.to_parquet('/tmp/data/teamgames.parquet')
print(G.groupby('season')[['r_live','r_flip']].mean().round(3).T.to_string());R=dict(games=int(G.g.nunique()),rows=len(G))
def forecast(G,who,r,rng):
    """Nudge each game's odds by the team's average leftover in all its earlier games, pulled toward zero. Squared error saved, by game."""
    yr=G.season.to_numpy();tm=G[who].to_numpy();dt=G.date.to_numpy();off=np.zeros(len(r))
    for y in range(2023,2028):
        past=yr<y;v,w=true_spread(r[past],(G[who]+G.season.astype(str)).to_numpy()[past]);v=max(v,.02**2)      # at least 2 points, so the idea gets a fair chance
        for i in np.nonzero(yr==y)[0]:
            z=r[(tm==tm[i])&(yr>=y-1)&(dt<dt[i])];off[i]=shrink(z.mean(),len(z),v,w) if len(z) else 0
    k=yr>=2023;g=pd.factorize(G.g[k])[0];e=(r**2-(r-off)**2)[k];n=np.bincount(g);b=np.bincount(g,e);w=rng.integers(0,len(n),(2000,len(n)));bo=b[w].sum(1)/n[w].sum(1)
    return dict(saved=round(float(e.mean()),5),ci=np.percentile(bo,[2.5,97.5]).round(5).tolist(),of=round(float((r[k]**2).mean()),4))
def run(who,t):
    rng=np.random.default_rng(0);r=G['r_'+t].to_numpy()-G.groupby('season')['r_'+t].transform('mean').to_numpy();key=(G[who]+G.season.astype(str)).to_numpy();y=G.season.to_numpy()
    v,w=true_spread(r,key);p=shuffle_p(r,key,y,rng,1000)
    o=G.assign(r=r,k=key);o['half']=o.groupby('k').cumcount()%2      # odd against even games; then one season against the next
    h=o.pivot_table(index='k',columns='half',values='r',aggfunc=['mean','size']).dropna();h=h[(h['size']>=4).all(axis=1)]['mean']
    m=o.groupby([who,'season']).r.agg(['mean','size']);m=m[m['size']>=8]['mean'].unstack();pair=np.concatenate([m[[a,a+1]].dropna().to_numpy() for a in range(2022,2027)])
    ci=lambda a:np.percentile([np.corrcoef(a[i].T)[0,1] for i in rng.integers(0,len(a),(2000,len(a)))],[2.5,97.5]).round(2).tolist()
    gs=[np.nonzero(y==a)[0] for a in np.unique(y)]
    def deal():
        q=r.copy()
        for g in gs:q[g]=r[rng.permutation(g)]
        return q
    # how big a real difference would this have caught? add team effects of a known size to re-dealt games
    cut=np.quantile([true_spread(deal(),key)[0] for _ in range(400)],.95);u,c=np.unique(key,return_inverse=True)
    pw={sd:round(float(np.mean([true_spread(deal()+rng.normal(0,sd,len(u))[c],key)[0]>cut for _ in range(200)])),2) for sd in(.02,.03,.04,.06)}
    return f'{who}|{t}',dict(spread_points=round(100*float(np.sign(v)*abs(v)**.5),2),p=round(p,3),halves=round(float(np.corrcoef(h.to_numpy().T)[0,1]),2),halves_ci=ci(h.to_numpy()),n_halves=len(h),next_season=round(float(np.corrcoef(pair.T)[0,1]),2),next_ci=ci(pair),n_next=len(pair),power=pw,forecast=forecast(G,who,r,rng))
for k,v in Parallel(4)(delayed(run)(w,t) for w in('behind','ahead') for t in('live','flip')): R[k]=v;print(k,v)
# what the page shows: per season and trailing team, games, how many got close, how many the odds expected, one luck-only standard error
T={}
rng=np.random.default_rng(1)
for y in range(2022,2028):
    a=G[G.season==y];sd=float(a.r_live.std());b=a.groupby('behind').agg(n=('g','size'),real=('live','sum'),odds=('q_live','sum'));b=b[b.n>=5];z=(b.real-b.odds)/(sd*b.n**.5)
    r=a.r_live.to_numpy();c=pd.factorize(a.behind)[0];n=np.bincount(c);ok=n>=5
    top=[(abs(np.bincount(c,r[rng.permutation(len(r))])/(sd*n**.5))[ok]).max() for _ in range(4000)]
    T[y]=dict(sd=round(sd,3),outside=int((abs(z)>1.96).sum()),top=z.abs().idxmax(),top_p=round(float((np.array(top)>=z.abs().max()).mean()),2),teams=[[i,int(q.n),int(q.real),round(float(q.odds),1)] for i,q in b.iterrows()]);print(y,{k:v for k,v in T[y].items() if k!='teams'},len(b))
# the five best and worst comebackers of each season, and the same five a season later (points per 100 games)
F=dict(best=[[],[]],worst=[[],[]])
for y in range(2022,2027):
    a,b=({q[0]:100*(q[2]-q[3])/q[1] for q in T[z]['teams']} for z in(y,y+1));o=sorted(a,key=a.get)
    for k,l in(('worst',o[:5]),('best',o[-5:])): F[k][0]+=[a[x] for x in l];F[k][1]+=[b[x] for x in l if x in b]
R['five']={k:[round(float(np.mean(x)),1) for x in v] for k,v in F.items()};print(R['five'])
# all six seasons together, team by team; joint_p: how often luck alone spreads the 30 teams this far apart
P={}
for t in('live','flip'):
    r=G['r_'+t].to_numpy()-G.groupby('season')['r_'+t].transform('mean').to_numpy();v,w=true_spread(r,G.behind.to_numpy());i,n,m=team_table(r,G.behind.to_numpy())
    P[t]=dict(p=round(shuffle_p(r,G.behind.to_numpy(),G.season.to_numpy(),rng,1000),2),teams={a:[int(b),round(100*float(c),1),round(100*(w/b)**.5,1)] for a,b,c in zip(i,n,m)});print(t,P[t])
R['pooled']=P;R['by_quality']={k:[int(b.sum()),round(100*float(G.live[b].mean()))] for k,b in(('favorite behind by 7+ spread',G.fav<-7),('underdog behind by 7+ spread',G.fav>7))};print(R['by_quality'])
R['by_season']=T;R['through']=str(d.game_date.max())[:10]
json.dump(R,open('/tmp/night/teams.json','w'),separators=(',',':'))
