"""Wall clock repair and game filtering.

A few plays carry a wrong wall clock (late corrections, copied stamps). We keep the longest
run of stamps that never goes backwards and interpolate the rest from their neighbours.
"""
from bisect import bisect_right
import numpy as np
def longest_nondecreasing(x):
    """Boolean mask of one longest non-decreasing subsequence of x."""
    tails=[];tail_i=[];prev=np.full(len(x),-1)
    for i,v in enumerate(x):
        k=bisect_right(tails,v)
        if k: prev[i]=tail_i[k-1]
        if k==len(tails): tails.append(v);tail_i.append(i)
        else: tails[k]=v;tail_i[k]=i
    keep=np.zeros(len(x),bool)
    i=tail_i[-1] if tail_i else -1
    while i>=0: keep[i]=True;i=prev[i]
    return keep
def repair(sec):
    """sec: seconds, any origin. Returns (minutes since first good stamp, share repaired by >30 s)."""
    sec=np.asarray(sec,float);k=longest_nondecreasing(sec);i=np.arange(len(sec))
    fixed=np.interp(i,i[k],sec[k])
    return (fixed-fixed[0])/60,float((np.abs(fixed-sec)>30).mean())
def no_breaks(minutes,cap=40/60):
    """Minutes with every wait between plays cut to `cap`: roughly a replay with breaks removed."""
    return np.concatenate([[0],np.cumsum(np.minimum(np.diff(minutes),cap))])
def verdict(minutes,share,period,elapsed):
    """Why a game's clock can't be trusted, or '' if it can."""
    if elapsed[-1]<2880 or np.diff(elapsed).max()>180: return 'plays missing'
    if share>.05: return 'over 5% of stamps repaired'
    reg=minutes[period<=4][-1]-minutes[0]
    if not 95<=reg<=200: return 'regulation length'
    ht=minutes[period==3][min(3,(period==3).sum()-1)]-minutes[period==2][-1]
    if not 10<=ht<=30: return 'halftime length'
    if np.diff(minutes).max()>30: return 'gap over 30 min'
    return ''
