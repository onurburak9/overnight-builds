"""Checks on the rule the page really uses. Arg: season (2026 = tuning season, 2027 = this season)."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score as auc
from dropin.menu import options,pick,price_for
from dropin import windows as W
d=pd.read_parquet('/tmp/data/wp.parquet');d=d[d.season>=2023];FIRST=[4,3,1]
def games(meas,col):
    o={}
    for (y,g),x in d.groupby(['season','game_id'],sort=False):
        t=x['min'].to_numpy();v=meas(x[col].to_numpy());m=x.margin.to_numpy();e=x.elapsed.to_numpy();pr=np.r_[0,m[:-1]]
        lead=(np.sign(m)!=np.sign(pr))&(m!=0);o.setdefault(y,[]).append(dict(t=t,v=v,e=e,lead=lead,o=options(t,v,e),fin=abs(m[-1]),ot=int(x.period_number.max()>4),hw=x.home_win.iloc[0],sp=x.home_team_spread.iloc[0],clutch=(e>=2580)&(abs(m)<=5)))
    return o
def rule(gs,price,first): return np.array([pick(g['o'],price,first) for g in gs])
R={};rng=np.random.default_rng(1);KL=None
for name,(meas,col) in dict(surprise=(W.surprise,'wp'),movement=(W.moves,'wp'),surprise_tree_model=(W.surprise,'wp2')).items():
    O=games(meas,col);KL=KL or O;pr=[price_for([g['o'] for g in O[2026]],n) for n in(20,30,45)]
    for Y in(2026,2027):
        for lab,p,f in zip(('30min','hour','evening'),pr,FIRST):
            G=O[Y];k=rule(G,p,f);m=np.array([g['o'][q-1][0] if q else 0 for g,q in zip(G,k)]);c=np.array([g['o'][q-1][1] if q else 0 for g,q in zip(G,k)])
            M=m.mean();fx=np.array([g['v'][g['t']>=g['t'][-1]-M].sum() for g in G])
            # games chosen well, but one start for all of them: separates WHICH game from WHERE in it
            on=k>0;Mo=m[on].mean();gf=np.array([g['v'][g['t']>=g['t'][-1]-Mo].sum() if q else 0 for g,q in zip(G,k)])
            b=rng.integers(0,len(G),(2000,len(G)));ci=lambda a,z:np.percentile(a[b].mean(1)/z[b].mean(1)-1,[2.5,97.5]).round(3).tolist()
            lead=sum(g['lead'][g['t']>=g['t'][-1]-x-1e-9].sum() for g,x in zip(G,m))/sum(g['lead'][g['t']>=g['t'][-1]-M].sum() for g in G)-1
            cl=lambda xs:sum(g['clutch'][g['t']>=g['t'][-1]-x-1e-9].sum() for g,x in zip(G,xs))
            R[f'{name}|{Y}|{lab}']=dict(gain=round(c.mean()/fx.mean()-1,3),ci=ci(c,fx),where_only=round(c.mean()/gf.mean()-1,3),where_ci=ci(c,gf),leadchanges=round(float(lead),3),clutch=round(cl(m)/cl([M]*len(G))-1,3))
            print(f'{name}|{Y}|{lab}',R[f'{name}|{Y}|{lab}'])
    if name=='surprise': picks={Y:np.c_[[rule(O[Y],p,f) for p,f in zip(pr,FIRST)]].T for Y in O}
    elif name=='surprise_tree_model':
        for Y in(2026,2027):
            q=np.c_[[rule(O[Y],p,f) for p,f in zip(pr,FIRST)]].T;R[f'same_pick_other_model|{Y}']=(q==picks[Y]).mean(0).round(3).tolist();print(Y,'same pick under tree model',R[f'same_pick_other_model|{Y}'])
tr=[y for y in KL if y<=2025];cat=lambda f:np.concatenate([[f(g) for g in KL[y]] for y in tr])
P=np.concatenate([picks[y] for y in tr]);sp=cat(lambda g:g['sp'])
for Y in(2026,2027):
    s2=np.array([g['sp'] for g in KL[Y]])
    for n,f in dict(winner=lambda g:g['hw'],overtime=lambda g:g['ot'],within5=lambda g:int(g['fin']<=5)).items():
        y=cat(f);z=np.array([f(g) for g in KL[Y]]);X=lambda s,p=None:np.c_[s,abs(s)] if p is None else np.c_[s,abs(s),p]
        base=LogisticRegression().fit(X(sp),y).predict_proba(X(s2))[:,1];m=RandomForestClassifier(300,min_samples_leaf=20,random_state=0,n_jobs=-1).fit(X(sp,P),y).predict_proba(X(s2,picks[Y]))[:,1]
        R[f'leak|{Y}|{n}']=[round(auc(z,base),3),round(auc(z,m),3)];print('leak',Y,n,R[f'leak|{Y}|{n}'])
json.dump(R,open('/tmp/night/final_checks.json','w'),indent=1)
