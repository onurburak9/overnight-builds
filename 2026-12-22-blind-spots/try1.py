import sys,time
from blindspots.run import *
from blindspots.calls import CALLS
q=sys.argv[1]=='-q'
for n in sys.argv[2:] if q else sys.argv[1:] or CALLS:
    r=run_call(CALLS[n]); ok=r['records']==[CALLS[n]['want']]
    print('==',n,'OK' if ok else 'BAD', r['records'] if not ok else '',r['errors'],r['timed_out'])
    if q and ok: continue
    for l in timeline(r): print(f'{l[0]:7.2f} {l[1]:10} {l[2]}')
    if not q:
        for h in r['history']: print('   H',h)
