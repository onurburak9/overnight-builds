"""Prices set on 2025-26, applied to this season. Writes list.json (safe before reveal) and
games.json (scores and curves, loaded only when someone asks to reveal)."""
import sys,json,os;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from dropin.menu import options,pick,price_for,value
from dropin.windows import surprise,best,worth_start,last,moves
d=pd.read_parquet('/tmp/data/wp.parquet')
if os.environ.get('THROUGH'): d=d[(d.season<2027)|(d.game_date.astype(str)<=os.environ['THROUGH'])] # to rehearse a refresh
OUT=os.environ.get('OUT','/tmp/night');raw=pd.read_parquet('/tmp/data/pbp_2027.parquet',columns=['game_id','order_index','text'])
O={y:{g:options(x['min'].to_numpy(),surprise(x.wp.to_numpy()),x.elapsed.to_numpy()) for g,x in d[d.season==y].groupby('game_id',sort=False)} for y in(2026,2027)}
rng=np.random.default_rng(0);past=list(O[2026].values());now=O[2027]
# time you have -> (earliest quarter allowed, picky level). More time, less picky.
N=[20,30,45];FIRST=[4,3,1];price=[price_for(past,n) for n in N]
C=d[d.season==2027].merge(raw,on=['game_id','order_index'],how='left')
clutch={};over={};close={}
box=pd.read_parquet('/tmp/data/team_box_2027.parquet',columns=['game_id','team_id','team_score','team_home_away']);box=box.pivot_table(index='game_id',columns='team_home_away',values='team_score',aggfunc='first')
allg=raw.game_id.nunique();dropped=int(allg-C.game_id.nunique()) if not os.environ.get('THROUGH') else 0;fixed=[]
lst=[];rev={}
for gid,g in C.groupby('game_id',sort=False):
    t=g['min'].to_numpy();q=g.wp.to_numpy();v=surprise(q);mg=g.margin.to_numpy(int);f=g.iloc[-1]
    e=g.elapsed.to_numpy();clutch[gid]=(e>=2580)&(abs(mg)<=5);over[gid]=int(g.period_number.max()>4);close[gid]=abs(mg[-1])<=5
    s=[int(f.away_score),int(f.home_score)]
    if gid in box.index:
        bx=[int(box.away[gid]),int(box.home[gid])]
        if bx!=s:
            assert (bx[1]>bx[0])==(s[1]>s[0]),f'play-by-play and box score disagree on who won {gid}'
            fixed.append((int(gid),s,bx));s=bx
    P=[pick(now[gid],r,f0) for r,f0 in zip(price,FIRST)]
    lst.append([int(gid),str(f.game_date),f.away_team_abbrev,f.home_team_abbrev,*P])
    k=np.unique(np.r_[0,np.searchsorted(t,np.arange(1,t[-1]),side='right')-1,len(t)-1])
    top=np.argsort(-v)[:4];top=sorted(int(i) for i in top)
    q0=[round(float(t[np.searchsorted(g.elapsed,m,side='right')]),1) for m in(720,1440,2160)]
    clk=lambda r:f"{'Q'+str(int(r.period_number)) if r.period_number<=4 else 'OT' if r.period_number==5 else str(int(r.period_number)-4)+'OT'} {int(r.clock_minutes)}:{int(r.clock_seconds):02d}"
    rev[int(gid)]=dict(s=s,t=t[k].round(1).tolist(),w=(q[k]*100).round(1).tolist(),m=mg[k].tolist(),q=q0,d=round(float(v.sum()),2),
        b={str(n):[round(x,1) for x in best(t,v,n)] for n in(10,20,30)},
        k=[[round(float(t[i]),1),clk(g.iloc[i]),str(g.text.iloc[i]).replace('\n',' ')[:110],round(float(q[i]*100-q[max(i-1,0)]*100),1),int(g.away_score.iloc[i]),int(g.home_score.iloc[i])] for i in top])
# "Pick one": only the single best game of the last 7 days ships, per time setting and team. Ranks would
# give away overtime (a reviewer measured 0.97 AUC from rank alone), so they stay out of the file.
thru=max(x[1] for x in lst);lo=str((pd.Timestamp(thru)-pd.Timedelta(days=6)).date());one=[]
for j,r in enumerate(price):
    o=sorted((x for x in lst if x[1]>=lo and x[4+j]),key=lambda x:-value(now[x[0]],r,FIRST[j])[0]);m={}
    for x in o:
        for k in('',x[2],x[3]): m.setdefault(k,x[0])
    one.append(m)
res={}
for j,n in enumerate(N):
    ids=list(now);p=np.array([pick(now[i],price[j],FIRST[j]) for i in ids]);m=np.array([now[i][k-1][0] if k else 0 for i,k in zip(ids,p)]);c=np.array([now[i][k-1][1] if k else 0 for i,k in zip(ids,p)])
    gs={i:(x['min'].to_numpy(),surprise(x.wp.to_numpy())) for i,x in C.groupby('game_id',sort=False)}
    fx=np.array([gs[i][1][gs[i][0]>=gs[i][0][-1]-m.mean()].sum() for i in ids]);b=rng.integers(0,len(ids),(4000,len(ids)));r=c[b].mean(1)/fx[b].mean(1)-1
    on=p>0;Mo=m[on].mean();gf=np.array([gs[i][1][gs[i][0]>=gs[i][0][-1]-Mo].sum() if k else 0 for i,k in zip(ids,p)]);rw=c[b].mean(1)/gf[b].mean(1)-1
    # same chosen games, same average minutes, but an exact start for each
    ch=[i for i,k in zip(ids,p) if k];a,z=0.,.5
    for _ in range(30):
        q=(a+z)/2;mm=np.mean([gs[i][0][-1]-worth_start(*gs[i],q) for i in ch]);a,z=(q,z) if mm>Mo else (a,q)
    ex=np.mean([gs[i][1][gs[i][0]>=worth_start(*gs[i],z)].sum() for i in ch])/np.mean([gs[i][1][gs[i][0]>=gs[i][0][-1]-Mo].sum() for i in ch])-1
    cl=lambda xs:sum(int(clutch[i][gs[i][0]>=gs[i][0][-1]-x-1e-9].sum()) for i,x in zip(ids,xs))
    ot=np.array([over[i] for i in ids]);cm=np.array([close[i] for i in ids])
    res[n]=dict(exact=round(float(ex),3),clutch=round(cl(m)/cl([m.mean()]*len(ids))-1,3),ot=round(float(ot[on].mean()),3),skip_apart=round(float((~cm[~on]).mean()),3),where=round(c.mean()/gf.mean()-1,3),where_ci=np.percentile(rw,[2.5,97.5]).round(3).tolist(),minutes=round(m.mean(),1),counts=np.bincount(p,minlength=5).tolist(),gain=round(c.mean()/fx.mean()-1,3),ci=np.percentile(r,[2.5,97.5]).round(3).tolist(),price=round(price[j],5))
drama={i:v.sum() for i,(t,v) in gs.items()};med=np.median(list(drama.values()));wrong=0;wm=0
mv={i:(x['min'].to_numpy(),moves(x.wp.to_numpy())) for i,x in C.groupby('game_id',sort=False)};mm=np.median([v.sum() for _,v in mv.values()])
for i in ids:
    for G_,M_,which in((gs,med,0),(mv,mm,1)):
        t,v=G_[i]
        if v.sum()>M_ and (best(t,v,60)[1]-last(t,v,60))/v.sum()>=.1:
            if which: wm+=1
            else: wrong+=1
facts=dict(dramatic=int(sum(v>med for v in drama.values())),wrong=wrong,wrong_moves=wm,ot=round(float(np.mean(list(over.values()))),3),dropped=dropped)
typ=[float(np.median([o[k][0] for o in past])) for k in range(4)]
nb=[[] for _ in range(4)]
for _,x in d[d.season==2026].groupby('game_id',sort=False):
    for k,o in enumerate(options(x.min_nb.to_numpy(),np.zeros(len(x)),x.elapsed.to_numpy())): nb[k].append(o[0])
json.dump(dict(cut=[round(float(np.median(a))) for a in nb],season='2026-27',through=thru,typical=[round(x) for x in typ],levels=res,one=one,facts=facts,games=lst),open(OUT+'/list.json','w'),separators=(',',':'))
json.dump(rev,open(OUT+'/games.json','w'),separators=(',',':'));print(res,typ,len(lst))
print('final scores corrected from the box score:',fixed);print(facts,{n:{k:r[k] for k in('exact','clutch','ot','skip_apart')} for n,r in res.items()})
