"""Does 'or once the lead passes K' improve the rule of 7? K judged on 2021-25; unseen games only scored."""
import sys;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','elapsed','margin','min']);O=[]
for (y,g),x in d.groupby(['season','game_id'],sort=False):
    e=x.elapsed.to_numpy();m=abs(x.margin.to_numpy());s=x.margin.to_numpy();t=x['min'].to_numpy();J=np.searchsorted(e,2700,side='right')-1;h=(e>=1440)&(e<2880);T=(2880-e)/60
    for k in(18,20,22,24,99):
        i=np.nonzero(h&(m>np.minimum(T+7,k)))[0]
        if len(i): i=i[0];O.append((y>=2026,k,m[max(i,J):].min()<=3,np.sign(s[-1])==-np.sign(s[i]),t[-1]-t[i]))
a=pd.DataFrame(O,columns=['unseen','cap','close','flip','saved']);print(a.groupby(['unseen','cap']).agg(n=('close','size'),close=('close','mean'),flips=('flip','sum'),saved=('saved','mean')).round(3).to_string())
