import json,sys
# usage: cutdepth.py RESULTS.json TRUTHDIR   (TRUTHDIR/X/truth.json)
r=json.load(open(sys.argv[1])); out={}
for sid,ps in r['per_stream'].items():
  S=json.load(open(f"{sys.argv[2]}/{sid}/truth.json"))['sentences']
  for c in ps['factory_text']['clips']:
    for x in (c['start'],c['end']):
      for s in S:
        if s['start']+0.05<x<s['end']-0.05:
          d=min(x-s['start'],s['end']-x); out.setdefault(sid,[]).append(round(d,2))
allv=[d for v in out.values() for d in v]
print(sys.argv[1].split('v7_noise/')[-1], 'cuts',len(allv),'within .25 s',sum(d<=.25 for d in allv),'deeper',sum(d>.25 for d in allv), out)
