"""Which drama measure picks windows with more of what fans remember? Chosen on 2025-26 only."""
import sys;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from dropin import windows as W
Y=int(sys.argv[1]) if len(sys.argv)>1 else 2026
d=pd.read_parquet('/tmp/data/wp.parquet');d=d[d.season==Y]
def net(t,wp,h=1.):
    """Moves of the win probability sampled once per real minute: basket trading cancels out."""
    b=np.floor(t/h);e=np.r_[b[1:]!=b[:-1],True];v=np.zeros(len(t));v[e]=np.abs(np.diff(np.r_[wp[0],wp[e]]));return v
rows=[]
for gid,g in d.groupby('game_id',sort=False):
    t=g['min'].to_numpy();q=g.wp.to_numpy();mg=g.margin.to_numpy();left=g.left.to_numpy();p=g.period_number.to_numpy()
    prev=np.r_[0,mg[:-1]];late=(p>=4)&(left<=120)
    ev=dict(lead=((np.sign(mg)!=np.sign(prev))&(mg!=0)),lategoahead=((np.sign(mg)!=np.sign(prev))&(mg!=prev)&late),clutch=(p>=4)&(left<=300)&(abs(mg)<=5))
    for nm,v in dict(moves=W.moves(q),net=net(t,q),kl=W.surprise(q)).items():
        tot=v.sum()
        for n in(10,20,30,45):
            s,b=W.best(t,v,n);inw=(t>=s)&(t<=s+n);r=dict(gid=gid,m=nm,n=n,share=b/tot,last=W.last(t,v,n)/tot,tot=tot,finish=s+n>=t[-1]-1,start_left=(t[-1]-s))
            for k,e in ev.items():r[k]=e[inw].sum();r[k+'_all']=e.sum()
            rows.append(r)
r=pd.DataFrame(rows)
for n in(10,20,30,45):
    for m in('moves','net','kl'):
        x=r[(r.n==n)&(r.m==m)];med=x.tot.median();w=(x.share-x['last']>=.1)&(x.tot>med)
        print(n,m,f"best {x.share.mean():.2f} last {x['last'].mean():.2f} finish {x.finish.mean():.2f} worth of dramatic {w.sum()/(x.tot>med).sum():.2f} | caught: lead {x.lead.sum()/x.lead_all.sum():.2f} late go-ahead {x.lategoahead.sum()/x.lategoahead_all.sum():.2f} clutch {x.clutch.sum()/x.clutch_all.sum():.2f} | dramatic finish {x[x.tot>med].finish.mean():.2f}")
c=r[r.n==10].pivot(index='gid',columns='m',values='tot');print(c.corr('spearman').round(2))
