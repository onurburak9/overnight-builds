"""Real moments for 'Would you have turned it off?': a lead with time left, and what happened next."""
import numpy as np
STEP=30                                   # seconds of game clock between points on the lead line
def lead_line(elapsed,margin):
    """Home lead every STEP seconds of game clock from tip to the end (the last point is the final margin)."""
    e=np.asarray(elapsed);m=np.asarray(margin);x=np.arange(0,e[-1],STEP);i=np.searchsorted(e,x,side='right')-1
    return [int(m[k]) if k>=0 else 0 for k in i]+[int(m[-1])]
def choose(p,game,edges,per_bin,rng):
    """Row numbers: `per_bin` from each band of chance, at most one per game, chosen without looking at the outcome."""
    p=np.asarray(p);game=np.asarray(game);out=[];used=set()
    for a,b in zip(edges,edges[1:]):
        n=0
        for i in rng.permutation(np.nonzero((p>=a)&(p<b))[0]):
            if game[i] in used: continue
            used.add(game[i]);out.append(int(i));n+=1
            if n==per_bin: break
    return out
