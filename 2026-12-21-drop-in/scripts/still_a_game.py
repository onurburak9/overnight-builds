"""Given the lead and the time left, how often did it become a game again?
Fit on 2021-22 to 2025-26, checked on this season. One state per game minute, so no game dominates."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier as H
from dropin.still import label
from sklearn.metrics import brier_score_loss as bs,roc_auc_score as auc
d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','period_number','elapsed','left','margin','home_team_spread'])
rows=[]
for (y,g),x in d.groupby(['season','game_id'],sort=False):
    e=x.elapsed.to_numpy();m=x.margin.to_numpy()
    sp=x.home_team_spread.iloc[0]
    for k in range(1,48):                      # k = minutes left in regulation
        r=label(e,m,k)
        if r: rows.append((y,g,k,r['lead'],r['back'],r['live'],r['flip'],r['side']*sp))
s=pd.DataFrame(rows,columns=['season','g','left','lead','back','live','flip','fav'])
s.to_parquet('/tmp/data/still.parquet')
X=lambda a:np.c_[a.left,a.lead,a.lead/np.sqrt(a.left+.5)]
tr=s[s.season<=2026];te=s[s.season==2027];gl,gm=np.meshgrid(np.arange(1,48),np.arange(0,36));grid=pd.DataFrame(dict(left=gl.ravel(),lead=gm.ravel()))
R={}
# fav: points the team in front was favoured by before the game (negative = the underdog leads)
XF=lambda a:np.c_[X(a),a.fav]
for t in('live','back','flip'):
    a=tr if t=='live' else tr[tr.lead>0]
    kw=dict(max_iter=150,learning_rate=.06,max_leaf_nodes=10,min_samples_leaf=1500,random_state=0,monotonic_cst=[0,-1,-1])
    m=H(**kw).fit(X(a),a[t]);b=te if t=='live' else te[te.lead>0];q=m.predict_proba(X(b))[:,1]
    cal=b.assign(q=q,b=(q*5).astype(int).clip(0,4)).groupby('b').agg(q=('q','mean'),y=(t,'mean'),n=('g','nunique')).round(3)
    R['cal_'+t]=[[round(float(r.q)*100),round(float(r.y)*100),int(r.n)] for r in cal.itertuples()]
    G=m.predict_proba(X(grid))[:,1].reshape(36,47)
    if t!='live': G[0]=1 if t=='back' else .5
    a=a[a.lead>0];mf=H(**{**kw,'monotonic_cst':[0,-1,-1,-1]}).fit(XF(a),a[t])
    z=b[b.lead>0];qf=mf.predict_proba(XF(z))[:,1];grp=pd.cut(z.fav,[-40,-5,0,5,40],labels=['dog by 5+','dog','fav','fav by 5+'])
    print('with spread, by who leads (all / lead 1-5):');rng=np.random.default_rng(0)
    for who in grp.cat.categories:
        for nmz,msk in(('all',grp==who),('1-5',(grp==who)&(z.lead<=5))):
            c=pd.factorize(z.g[msk])[0];nn=np.bincount(c);dd=np.bincount(c,z[t][msk]-qf[msk]);w=rng.integers(0,len(nn),(1000,len(nn)));print('  ',who,nmz,'pred %.3f real %.3f'%(qf[msk].mean(),z[t][msk].mean()),np.percentile(dd[w].sum(1)/nn[w].sum(1),[2.5,97.5]).round(3))
    for nm,f in(('u',-7),('f',7)):
        F=mf.predict_proba(XF(grid.assign(fav=f)))[:,1].reshape(36,47);F[0]=G[0];R[t+'_'+nm]=(F*100).round().astype(int).tolist()
    R[t]=(G*100).round().astype(int).tolist();print(t,'brier %.4f base %.4f auc %.3f'%(bs(b[t],q),bs(b[t],np.full(len(b),a[t].mean())),auc(b[t],q)));print(cal.T.to_string())
n=tr.groupby(['lead','left']).size().unstack(fill_value=0).reindex(index=range(36),columns=range(1,48),fill_value=0);R['n']=n.to_numpy().tolist()
for nm,z in(('u',tr[tr.fav<0]),('f',tr[tr.fav>0])): R['n_'+nm]=z.groupby(['lead','left']).size().unstack(fill_value=0).reindex(index=range(36),columns=range(1,48),fill_value=0).to_numpy().tolist()
raw=tr.groupby(['lead','left']).live.mean().unstack()
for l,k in((10,12),(15,12),(20,24),(14,10),(5,5),(10,24),(20,12)): print(f'{l} up, {k} left: live {R["live"][l][k-1]}% (underdog leads {R["live_u"][l][k-1]}, favourite leads {R["live_f"][l][k-1]}) raw {raw.loc[l,k]*100:.0f}% (n {n.loc[l,k]}) tied-or-passed {R["back"][l][k-1]}% flips {R["flip"][l][k-1]}%')
R['seasons']='2021-22 to 2025-26';R['games']=int(tr.g.nunique());json.dump(R,open('/tmp/night/still.json','w'),separators=(',',':'))
