#!/bin/sh
# sum the event scores over folders, 4 at a time: eval/all.sh DIR...
o=$(mktemp -d); i=0
for d in "$@"; do echo $d; done | xargs -P 4 -I{} sh -c 'node eval/event_score.js {} -v > '$o'/$(basename {})'
python3 -c "
import re,sys,glob
S={};f={};M=0
for p in sorted(glob.glob('$o/*')):
  for l in open(p):
    m=re.match(r'(\D.*?)\s+(\d+)/(\d+) ',l)
    if m and l[0] in 'brs': a=S.setdefault(m[1],[0,0]);a[0]+=int(m[2]);a[1]+=int(m[3])
    if l.startswith('false'):
      n=int(re.search(r'minutes (\d+)',l)[1]);M+=n
      for k,v in re.findall(r'(gap|replay|longer|restart|skip) ([\d.]+)',l): f[k]=f.get(k,0)+float(v)*n
print('; '.join(f'{k} {v[0]}/{v[1]}={100*v[0]//v[1]}%' for k,v in S.items()))
print('false/3min', {k:round(v/M,2) for k,v in f.items()}, M,'min')"
cat $o/* > /tmp/t/last.txt
