import json,re,sys
f=sys.argv[1]
B=[r for r in json.load(open(f+'/results/results.json'))['builds'] if r['rung']=='V' and r['snapshot']=='final']
order={'A':0,'B':1,'C':2,'D':3}
B.sort(key=lambda r:(order[r['pipeline']],int(re.search(r'-(\d+)-v',r['build']).group(1))))
tot={}
for r in B:
    for c,v in r['failed_clauses'].items(): tot[c]=int(v.split('/')[1])
cl=sorted(tot,key=lambda c:("PCTWURGBEO".index(c[0]),int(c[1:])))
pn={'A':'Solo','B':'Factory','C':'Solo+review','D':'Solo+grounded'}
h=['<section><h2>Which spec rules each brief build got</h2>',
'<p class="note" style="margin-top:0">Final builds from the 300-word brief (rows) against the 31 spec rules where at least one build failed a hidden test (columns; 9 other rules were passed by every build). Darker = more of that rule\'s tests passed; a red dot = none passed. Hover or tap a cell for the count. Letters: P parsing, C config, T timers, W words, U/R user turns and replies, G turn fields and tools, B barge-in, E end of log, O report text.</p>',
'<div class="hm" role="img" aria-label="Heatmap of hidden-test pass fraction per spec rule for each of 19 builds from the brief"><table><thead><tr><th></th>']
h+=['<th scope="col">%s</th>'%c for c in cl]+['</tr></thead><tbody>']
for r in B:
    nm=re.sub(r'^turn_replay-','',r['build']).replace('-v','')
    h.append('<tr><th scope="row">%s <span>%s</span></th>'%(nm,pn[r['pipeline']]))
    for c in cl:
        v=r['failed_clauses'].get(c); t=tot[c]; p=t if v is None else int(v.split('/')[0])
        pct=round(100*p/t)
        cls=' class="z"' if p==0 else ''
        h.append('<td%s style="--p:%d%%" title="%s %s: %d of %d"></td>'%(cls,pct,nm,c,p,t))
    h.append('</tr>')
h.append('</tbody></table></div></section>')
open(f+'/heat_fragment.html','w').write('\n'.join(h))
print(len(B),len(cl))
