"""With a ring as a safety net, is it better to switch off earlier than 'minutes left plus 7'? For each plus-C and ring lead K (late scores, 4 offsets):
real minutes not watched per game over all games, and the share of all close finishes missed. Chosen on 2021-25, then scored since."""
import json,sys;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from joblib import Parallel,delayed
from scripts.watcher_replay import game,K
C=(0,1,2,3,4,5,6,7,8,9)
def run(G,allc,c,seeds=4):
    out={k:np.zeros(4) for k in [*K,'none']}
    for s in range(seeds):
        rng=np.random.default_rng(s)
        for e,m,t in G:
            x=game(e,m,t,1,1,rng.uniform(0,1),c)
            if x is None: continue
            for k in out:
                r=x[4].get(k);ok=r is not None and x[1] is not None and x[1]-r>=1
                out[k]+=((x[2] if r is None else r)-x[0],x[1] is not None and not ok,r is not None,x[3] and not ok)
    return {k:dict(minutes=round(v[0]/seeds/len(G),1),missed=round(100*v[1]/seeds/allc,2),rings=round(100*v[2]/seeds/len(G)),flips_missed=round(v[3]/seeds,1)) for k,v in out.items()}
if __name__=='__main__':
    d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','elapsed','margin','min']);W=json.load(open('/tmp/night/watcher.json'))['all_close']
    G={n:[(x.elapsed.to_numpy(float),x.margin.to_numpy(float),x['min'].to_numpy(float)) for _,x in d[b].groupby('game_id',sort=False)] for n,b in(('fit',d.season<=2025),('unseen',d.season>=2026))}
    R=dict(zip([f'{n}|{c}' for n in G for c in C],Parallel(4)(delayed(run)(G[n],W[n],c) for n in G for c in C)))
    base=R['fit|7'][8];ok=[(R[f'fit|{c}'][k]['minutes'],c,k) for c in C for k in K if R[f'fit|{c}'][k]['missed']<=base['missed']];best=max(ok)
    print('7 and 8:',base,R['unseen|7'][8]);print('best at the same misses on 2021-25:',best,R[f'fit|{best[1]}'][best[2]],'| since:',R[f'unseen|{best[1]}'][best[2]])
    for c in C: print(c,'none',R[f'unseen|{c}']['none'],'| 8',R[f'unseen|{c}'][8],'| 10',R[f'unseen|{c}'][10])
    json.dump(dict(best=best[1:],runs=R),open('/tmp/night/earlier.json','w'),separators=(',',':'))
