import json,sys,statistics as st,collections
R=[json.loads(l) for l in open(sys.argv[1])]; al=collections.defaultdict(list)
for r in R:
    for k,v in r['by'].items(): al[k]+=v
N=sum(r['n'] for r in R); out={'places':N,'broken':sum(len(r['bad']) for r in R),'clues':{k:{'seen':round(len(v)/N,3),'leaves':round(st.median(v),4)} for k,v in al.items()},'areas':{r['id']:{'left_km2':round(st.median(r['end'])*26.0,3),'left':round(st.median(r['end']),4)} for r in R}}
print(json.dumps(out,indent=1))
