"""Three checks on finished pieces. (1) Does 'finished within 9' give away less overtime than the page's
quarter labels? (2) Do the 'still a game' answers move under a stricter or looser yardstick?
(3) Do they hold in the playoffs? Seasons 2021-22 to 2025-26 unless said."""
import sys,json;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from sklearn.metrics import roc_auc_score as auc
from dropin.menu import options,pick,price_for
from dropin.windows import surprise
rng=np.random.default_rng(0);R={}
d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','period_number','elapsed','margin','wp','min'])
def leak(watch,ot):
    """share of overtime among watched games, and how well watched/not separates overtime"""
    w=np.asarray(watch,bool);o=np.asarray(ot,bool)
    return dict(ot_if_watch=round(float(o[w].mean()),3),ot_if_skip=round(float(o[~w].mean()),4),auc=round(float(auc(o,w)),3))
if __name__=='__main__':
    G={}
    for (y,g),x in d[d.season>=2026].groupby(['season','game_id'],sort=False):
        m=x.margin.to_numpy();G.setdefault(y,[]).append((options(x['min'].to_numpy(),surprise(x.wp.to_numpy()),x.elapsed.to_numpy()),abs(int(m[-1])),int(x.period_number.max()>4)))
    for n,f,lab in((20,4,'30min'),(30,3,'hour')):
        r=price_for([g[0] for g in G[2026]],n)
        for y in G:
            ot=[g[2] for g in G[y]];p=np.array([pick(g[0],r,f) for g in G[y]])
            R[f'leak|{lab}|{y}']=dict(page=leak(p>0,ot),page_quarter_auc=round(float(auc(ot,p)),3),within9=leak([g[1]<=9 for g in G[y]],ot),base=round(float(np.mean(ot)),3))
    raw=pd.concat([pd.read_parquet(f'/tmp/data/pbp_{y}.parquet',columns=['game_id','season_type']).drop_duplicates('game_id') for y in range(2022,2027)]);typ=raw.set_index('game_id').season_type
    s=pd.read_parquet('/tmp/data/still.parquet');s=s[s.season<=2026];s['po']=s.g.map(typ)==3
    # alternative yardsticks, straight from the score path
    D={g:(x.elapsed.to_numpy(),x.margin.to_numpy()) for g,x in d[d.season<=2026].groupby('game_id',sort=False)}
    Y={(c,l):{} for c in(3,5,6) for l in(180,120)}
    for g,(e,m) in D.items():
        for (c,l),o in Y.items():
            j=np.searchsorted(e,2880-l,side='right')-1;o[g]=int((abs(m[j:])<=c).any())
    # same label, but only from states before the late window, so every yardstick sees the same rows
    CELLS=((10,12),(14,10),(20,24),(8,6),(15,24),(12,12),(5,5))
    for l,k in CELLS:
        z=s[s.lead.between(l-1,l+1)&(s.left==k)];row=dict(n=len(z))
        for (c,q),o in Y.items(): row[f'within{c}_last{q//60}']=round(float(z.g.map(o).mean()),3)
        R[f'yard|{l} up, {k} left']=row
    J=json.load(open('/tmp/night/still.json'))
    P=np.array(J['live'])/100
    for lab,z in(('playoffs',s[s.po]),('regular',s[~s.po])):
        for t in('live','back','flip'):
            a=z if t=='live' else z[z.lead>0];a=a[a.lead<=30];q=(np.array(J[t])/100)[a.lead,a.left-1];g=pd.factorize(a.g)[0];n=np.bincount(g);v=np.bincount(g,a[t]-q);w=rng.integers(0,len(n),(2000,len(n)))
            R[f'type|{lab}|{t}']=dict(games=len(n),real=round(float(a[t].mean()),3),chart=round(float(q.mean()),3),diff_ci=np.percentile(v[w].sum(1)/n[w].sum(1),[2.5,97.5]).round(3).tolist())
        for l,k in((14,10),(20,24)):
            a=z[z.lead.between(l-2,l+2)&(z.left==k)];R[f'type|{lab}|{l} up {k} left']=dict(n=len(a),live=round(float(a.live.mean()),3),flip=round(float(a.flip.mean()),3))
    json.dump(R,open('/tmp/night/robust.json','w'),indent=1)
    for k,v in R.items(): print(k,v)
