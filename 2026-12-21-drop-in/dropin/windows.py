"""Drama per play and the windows that catch it. Times are minutes since tip."""
import numpy as np
def moves(wp): 
    """How far the win probability moved on each play (first play moves from its own state: 0)."""
    return np.abs(np.diff(wp,prepend=wp[:1]))
def surprise(wp,e=1e-4):
    """KL divergence per play in bits: big late swings count far more than early drift."""
    p=np.clip(wp,e,1-e);q=np.concatenate([p[:1],p[:-1]])
    return p*np.log2(p/q)+(1-p)*np.log2((1-p)/(1-q))
def last(t,v,n):
    """Total of v in the final n minutes."""
    return float(v[t>=t[-1]-n].sum())
def best(t,v,n):
    """(start, total) of the n-minute stretch holding most of v. Latest such stretch on a tie."""
    c=np.concatenate([[0],np.cumsum(v)]);j=np.searchsorted(t,t+n,side='right')
    s=c[j]-c[:-1][np.arange(len(t))]
    k=len(s)-1-int(np.argmax(s[::-1]));return float(t[k]),float(s[k])
def catch_start(t,v,share):
    """Latest start from which watching to the end catches `share` of v."""
    c=np.cumsum(v[::-1])[::-1];ok=np.nonzero(c>=share*c[0]-1e-12)[0]
    return float(t[ok[-1]])
def worth_start(t,v,rate):
    """Start that maximises (drama to the end) - rate*(minutes to the end)."""
    c=np.cumsum(v[::-1])[::-1];z=c-rate*(t[-1]-t)
    return float(t[len(z)-1-int(np.argmax(z[::-1]))])
