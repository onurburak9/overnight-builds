"""Is the rule of 7 steady? By season, by playoffs, by month of the season, by how the lead was built."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','season_type','game_date','elapsed','margin']);O=[]
for (y,g),x in d.groupby(['season','game_id'],sort=False):
    e=x.elapsed.to_numpy();s=x.margin.to_numpy();m=abs(s);J=np.searchsorted(e,2700,side='right')-1
    i=np.nonzero((e>=1440)&(e<2880)&(m>(2880-e)/60+7))[0]
    if len(i):
        i=i[0];b=max(0,np.searchsorted(e,e[i]-300,side='right')-1);run=np.sign(s[i])*(s[i]-s[b])
        O.append((y,x.season_type.iloc[0]==3,str(x.game_date.iloc[0])[5:7],e[i]//720+1,run,m[max(i,J):].min()<=3,np.sign(s[-1])==-np.sign(s[i])))
a=pd.DataFrame(O,columns=['season','playoffs','month','quarter','run','close','lost']);a['run5']=pd.cut(a.run,[-50,2,7,12,60],labels=['steady (2 or less)','3-7','8-12','sudden (13+)'])
R={k:a.groupby(k,observed=True).agg(n=('close','size'),close=('close','mean'),lost=('lost','sum')).round(3) for k in('season','playoffs','quarter','run5')}
for k,v in R.items(): print(v.to_string())
json.dump({k:{str(i):r for i,r in v.to_dict('index').items()} for k,v in R.items()},open('/tmp/night/rule_seasons.json','w'),indent=1,default=float)
