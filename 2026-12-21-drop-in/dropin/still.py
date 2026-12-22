"""What happened after a lead, k minutes from the end of regulation."""
import numpy as np
CLOSE=3;LATE=180
def label(elapsed,margin,k):
    """dict(lead, side, back, live, flip) or None if the game hasn't started.
    side: 1 home leads, -1 away, 0 tied. back: later tied or passed. live: within CLOSE points at some
    moment in the last LATE seconds of regulation or in overtime. flip: the trailing team won."""
    i=int(np.searchsorted(elapsed,2880-k*60,side='right'))-1
    if i<0: return None
    lead=int(margin[i]);side=int(np.sign(lead));rest=margin[i+1:]
    if len(rest)==0: return None
    late=elapsed[i+1:]>=2880-LATE
    # the score standing when the last three minutes begin counts too
    j=int(np.searchsorted(elapsed,2880-LATE,side='right'))-1
    standing=abs(margin[j])<=CLOSE if j>=i else abs(lead)<=CLOSE
    return dict(lead=abs(lead),side=side,back=int(side==0 or (np.sign(rest)!=side).any()),
        live=int((abs(rest[late])<=CLOSE).any() or standing),flip=int(side!=0 and np.sign(margin[-1])==-side))
