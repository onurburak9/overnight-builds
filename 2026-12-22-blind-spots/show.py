import sys
from blindspots.run import *; from blindspots.calls import CALLS; from blindspots.checks import run_all
n,seed,lo,hi=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),float(sys.argv[4])
r=run_call(CALLS[n],seed=seed); print(run_all(r,CALLS[n]))
for e in r['events']:
    if lo<e['t']<hi and e['kind']!='x': print(e)
