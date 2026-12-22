"""The spoiler-aware rule: start at a quarter and watch to the end, or skip the game."""
import numpy as np
from .windows import surprise
MENU=[0,720,1440,2160]
def options(t,v,elapsed):
    """[(minutes to the end, drama to the end)] for each quarter start."""
    c=np.r_[np.cumsum(v[::-1])[::-1],0.];i=np.searchsorted(elapsed,MENU,side='left')
    # a quarter starts on the first play after the previous one ended
    i=[0]+[int(np.searchsorted(elapsed,m,side='right')) for m in MENU[1:]]
    return [(float(t[-1]-t[k]),float(c[k])) for k in i]
def value(opts,price,first=1):
    """(net value, quarter) of the best start no earlier than quarter `first`."""
    return max((c-price*m,q) for q,(m,c) in enumerate(opts,1) if q>=first)
def pick(opts,price,first=1):
    """0 = skip, 1-4 = quarter to start from. Later start wins a tie. `first` caps the time needed."""
    z,q=value(opts,price,first)
    return q if z>0 else 0
def price_for(all_opts,minutes):
    """Price per minute at which the average game costs `minutes` of watching."""
    lo,hi=0.,.5
    for _ in range(40):
        r=(lo+hi)/2;m=np.mean([o[p-1][0] if (p:=pick(o,r)) else 0 for o in all_opts])
        lo,hi=(r,hi) if m>minutes else (lo,r)
    return hi
