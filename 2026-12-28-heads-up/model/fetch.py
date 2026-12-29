"""Fetch StatsBomb open data for matches with 360 freeze frames. Read their user agreement first."""
import json,os,urllib.request,concurrent.futures as cf
B='https://raw.githubusercontent.com/statsbomb/open-data/master/data/'
D='/tmp/data/'
def get(p):
    f=D+p
    if os.path.exists(f): return
    os.makedirs(os.path.dirname(f),exist_ok=True)
    for i in range(3):
        try:
            b=urllib.request.urlopen(B+p,timeout=60).read(); open(f+'.t','wb').write(b); os.rename(f+'.t',f); return
        except Exception as e: err=e
    print('fail',p,err)
comps=[(43,106),(55,282),(55,43),(9,281),(53,315),(53,106),(72,107),(1267,107),(11,90),(7,235),(7,108),(44,107)]
ids=[]
for c,s in comps:
    get(f'matches/{c}/{s}.json')
    m=json.load(open(D+f'matches/{c}/{s}.json')); a=[x['match_id'] for x in m if x.get('match_status_360')=='available']; print(c,s,len(m),len(a),flush=True); ids+=a
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(get,[f'{k}/{i}.json' for i in ids for k in('events','three-sixty','lineups')]))
print('done',len(ids))
