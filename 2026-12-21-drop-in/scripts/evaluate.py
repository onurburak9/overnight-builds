"""Model scores on this season, once, then the window numbers for past and present seasons."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.metrics import log_loss,brier_score_loss as bs
from sklearn.linear_model import LogisticRegression
from dropin import wp,windows as W
d=pd.read_parquet('/tmp/data/states.parquet');tr=d[d.season<=2025]
S=wp.fit_simple(tr);T=wp.fit_tree(tr,max_iter=120,max_leaf_nodes=12)
d['wp']=wp.predict(S,d,True);d['wp2']=wp.predict(T,d)
sx=lambda x:np.c_[x.home_team_spread];mt=lambda x:np.c_[x.margin/np.sqrt(x.left+15)]
B1=LogisticRegression().fit(sx(tr),tr.home_win);B2=LogisticRegression().fit(mt(tr),tr.home_win)
R={'model':{}}
for y in (2026,2027):
    v=d[d.season==y];h=v.home_win.to_numpy();r={};c=lambda q:np.clip(q,1e-4,1-1e-4);l=(v.left<=120).to_numpy()
    for n,q in dict(simple=v.wp.to_numpy(),tree=v.wp2.to_numpy(),spread_only=B1.predict_proba(sx(v))[:,1],margin_time=B2.predict_proba(mt(v))[:,1]).items():
        r[n]=dict(brier=round(bs(h,q),4),logloss=round(log_loss(h,c(q)),4),brier_last2=round(bs(h[l],q[l]),4))
    # calibration, game-clustered
    g=pd.factorize(v.game_id)[0];q=v.wp.to_numpy();rng=np.random.default_rng(0);G=g.max()+1
    for nm,mask in (('all',np.ones(len(v),bool)),('last2',l)):
        b=np.minimum((q*10).astype(int),9);cal=[]
        for k in range(10):
            m=mask&(b==k);n=np.bincount(g[m],minlength=G);e=np.bincount(g[m],h[m]-q[m],minlength=G)
            w=rng.multinomial(G,np.ones(G)/G,1000);bo=(w@e)/np.maximum(w@n,1)
            cal.append([k,int(m.sum()),round(float(q[m].mean()),3),round(float(h[m].mean()),3),*np.round(np.percentile(bo,[2.5,97.5]),3).tolist()])
        r['cal_'+nm]=cal
    R['model'][y]=r
rows=[]
for gid,g in d.groupby('game_id',sort=False):
    a={k:g[k].to_numpy() for k in('min','min_nb','wp','wp2','margin','left','period_number')}
    m=W.moves(a['wp']);m2=W.moves(a['wp2']);kl=W.surprise(a['wp'])
    mg=a['margin'];sg=np.sign(mg);ld=np.concatenate([[0],((sg[1:]!=sg[:-1])&(sg[1:]!=0)).astype(float)])
    r=dict(gid=gid,season=int(g.season.iloc[0]),final=abs(mg[-1]),ot=int(a['period_number'].max()>4),drama=m.sum(),kl=kl.sum(),len=a['min'][-1],len_nb=a['min_nb'][-1],lead=ld.sum())
    clutch=((a['left']<=300)&(a['period_number']>=4)&(np.abs(mg)<=5));r['clutch']=int(clutch.any())
    for c,t in(('',a['min']),('nb_',a['min_nb'])):
        for n in(10,20,30,45,60):
            s,b=W.best(t,m,n);r[f'{c}last{n}']=W.last(t,m,n);r[f'{c}best{n}']=b;r[f'{c}bs{n}']=s
            if not c:
                r[f'end{n}']=int(s+n>=t[-1]-1e-6);inw=(t>=s)&(t<=s+n);la=t>=t[-1]-n
                r[f'leadb{n}']=ld[inw].sum();r[f'leadl{n}']=ld[la].sum()
                r[f'bs2{n}']=W.best(t,m2,n)[0];r[f'klb{n}']=W.best(t,kl,n)[1];r[f'kll{n}']=W.last(t,kl,n)
        for q in(50,70,80):r[f'{c}need{q}']=t[-1]-W.catch_start(t,m,q/100)
    rows.append(r)
G=pd.DataFrame(rows);G.to_parquet('/tmp/data/games.parquet');d.to_parquet('/tmp/data/wp.parquet')
json.dump(R,open('/tmp/night/model.json','w'),indent=1);print(json.dumps({y:{k:v for k,v in r.items() if 'cal' not in k} for y,r in R['model'].items()},indent=0))
print('cal 2027',R['model'][2027]['cal_all'],'\nlast2',R['model'][2027]['cal_last2'])
for y in(2026,2027):
    v=G[G.season==y];med=v.drama.median();print(y,len(v),'drama median',round(med,2),'len',v.len.median(),v.len_nb.median(),'need',v[[f'need{q}' for q in(50,70,80)]].quantile([.1,.5,.9]).round(0).to_dict('list'))
    for c in('','nb_'):
        for n in(10,20,30,45,60):
            L=v[f'{c}last{n}']/v.drama;Bb=v[f'{c}best{n}']/v.drama;w=((Bb-L>=.1)&(v.drama>med))
            x='' if c else f" ends-at-finish {v[f'end{n}'].mean():.2f} leads best/last {v[f'leadb{n}'].sum()/v.lead.sum():.2f}/{v[f'leadl{n}'].sum()/v.lead.sum():.2f} startgap2 {np.median(abs(v[f'bs{n}']-v[f'bs2{n}'])):.1f}"
            print(c,n,f"last {L.mean():.2f} best {Bb.mean():.2f} worth {w.mean():.2f} (of dramatic {w.sum()/(v.drama>med).sum():.2f}) abs {v[f'{c}last{n}'].mean():.2f}/{v[f'{c}best{n}'].mean():.2f}"+x)
