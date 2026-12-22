"""Writes moments.json from 2025-26. The odds come from a model fitted on the four seasons before it,
so neither the player nor the chart has seen these games."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier as H
from sklearn.metrics import roc_auc_score as auc
from dropin.moments import lead_line,choose
s=pd.read_parquet('/tmp/data/still.parquet');s=s[s.lead>0]
X=lambda a:np.c_[a.left,a.lead,a.lead/np.sqrt(a.left+.5),a.fav]
m=H(max_iter=150,learning_rate=.06,max_leaf_nodes=10,min_samples_leaf=1500,random_state=0,monotonic_cst=[0,-1,-1,-1]).fit(X(s[s.season<=2025]),s[s.season<=2025].live)
a=s[(s.season==2026)&s.left.between(6,24)&s.lead.between(6,24)].reset_index(drop=True);a['p']=m.predict_proba(X(a))[:,1]
pick=a.iloc[choose(a.p,a.g,[.03,.12,.22,.35,.6],60,np.random.default_rng(7))]
d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','season_type','game_date','period_number','elapsed','margin','home_score','away_score','home_team_abbrev','away_team_abbrev','home_team_spread'])
D={g:x for g,x in d[d.season==2026].groupby('game_id',sort=False)};O=[]
for r in pick.itertuples():
    x=D[r.g];f=x.iloc[-1];e=x.elapsed.to_numpy();i=np.searchsorted(e,2880-r.left*60,side='right')-1;c=x.iloc[i]
    O.append(dict(d=str(f.game_date)[:10],a=f.away_team_abbrev,h=f.home_team_abbrev,left=int(r.left),now=[int(c.away_score),int(c.home_score)],end=[int(f.away_score),int(f.home_score)],
        sp=float(f.home_team_spread),p=round(float(r.p),3),live=int(r.live),ot=int(f.period_number>4),line=lead_line(e,x.margin.to_numpy()),po=int(f.season_type==3)))
json.dump(dict(season='2025-26',rate=round(float(pick.live.mean()),3),moments=O),open('/tmp/night/moments.json','w'),separators=(',',':'))
print(len(O),'moments, got close',pick.live.mean().round(3),'odds said',pick.p.mean().round(3),'AUC here %.3f'%auc(pick.live,pick.p),'all such moments %.3f'%auc(a.live,a.p))
# What does following the odds buy in a round of 8, keeping 3? Against keeping 3 at random.
rng=np.random.default_rng(0);p=pick.p.to_numpy();y=pick.live.to_numpy();W=np.array([rng.choice(len(p),8,replace=False) for _ in range(20000)])
t=np.take_along_axis(y[W],np.argsort(-p[W],1)[:,:3],1).sum(1);print('close games per round %.2f, odds keep %.2f, coin flips keep %.2f'%(y[W].sum(1).mean(),t.mean(),y[W].sum(1).mean()*3/8))
