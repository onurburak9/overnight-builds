"""Clean every season, fit on 2022-25, write one table of plays with win probabilities."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from collections import Counter
from dropin.load import load
from dropin.clean import repair,no_breaks,verdict
from dropin import wp
out=[];rep={}
for y in range(2022,2028):
    d=load(f'/tmp/data/pbp_{y}.parquet')
    n=d.groupby('home_team_abbrev').game_id.nunique();real=set(n[n>=5].index)
    d=d[d.home_team_abbrev.isin(real)&d.away_team_abbrev.isin(real)]
    why=Counter();keep=[];nrep=[]
    for gid,g in d.groupby('game_id',sort=False):
        mn,s=repair(g.wall.astype('int64')/1e6 if g.wall.dtype.unit=='us' else g.wall.astype('int64')/1e9)
        v=verdict(mn,s,g.period_number.to_numpy(),g.elapsed.to_numpy())
        if not v and g.home_score.iloc[-1]==g.away_score.iloc[-1]: v='no final score'
        why[v or 'kept']+=1
        if v: continue
        nrep.append(s);keep.append(g.assign(min=mn,min_nb=no_breaks(mn)))
    rep[y]=dict(why,repaired_share=round(float(np.mean(nrep)),4));print(y,rep[y],flush=True)
    out.append(wp.states(pd.concat(keep)))
d=pd.concat(out,ignore_index=True)
d.to_parquet('/tmp/data/states.parquet');json.dump(rep,open('/tmp/night/clock_report.json','w'),indent=1)
