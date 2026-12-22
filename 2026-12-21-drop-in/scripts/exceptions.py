"""When is the last hour the wrong hour? Dramatic games whose best hour ended well before the finish."""
import sys;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from dropin import windows as W
d=pd.read_parquet('/tmp/data/wp.parquet');r=[]
for (y,g),x in d[d.season>=2026].groupby(['season','game_id'],sort=False):
    t=x['min'].to_numpy();v=W.surprise(x.wp.to_numpy());s,b=W.best(t,v,60);f=x.iloc[-1]
    r.append((y,g,str(f.game_date),f.away_team_abbrev,f.home_team_abbrev,int(f.away_score),int(f.home_score),v.sum(),b,W.last(t,v,60),t[-1]-s-60))
r=pd.DataFrame(r,columns=['y','g','date','a','h','as_','hs','tot','best','last','early']);
for y,z in r.groupby('y'):
    med=z.tot.median();q=z[(z.tot>med)&((z.best-z['last'])/z.tot>=.1)&(z.early>5)];print(y,len(z),'above median',(z.tot>med).sum(),'wrong hour',len(q));print(q.sort_values('best',ascending=False).head(8).round(2).to_string())
