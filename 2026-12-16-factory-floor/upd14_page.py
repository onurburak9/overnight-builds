import json,re,subprocess,os,sys
sys.path.insert(0,'.')
from scatter_section import svg
s=open('index.html').read()
res={b['build']:b for b in json.load(open('results/results.json'))['builds'] if b['snapshot']=='final'}
m=re.search(r'const D=(\[.*?\]);\n',s); D=json.loads(m.group(1))
for b,p in [('turn_replay-C-14-v','C'),('turn_replay-D-14-v','D')]:
    r=res[b]; D.append({"b":b,"rung":"V","p":p,"pass":r['passed'],"tot":r['total'],"calls":r['calls'],"sec":r['agent_seconds'],"tok":r['tokens'],"fuzz":None,"fail":r['failed_clauses']})
s=s[:m.start(1)]+json.dumps(D)+s[m.end(1):]
def R(a,b,n=1):
    global s
    assert s.count(a)==n,(a,s.count(a)); s=s.replace(a,b)
R('["D-13 (Solo+grounded review)", 103, 105, 2, 0]','["D-13 (Solo+grounded review)", 103, 105, 2, 0], ["C-14 (Solo+review)", 110, 111, 5, 4], ["D-14 (Solo+grounded review)", 110, 110, 0, 0]')
h='<section><h2>From the brief: score against agent time</h2>'
i=s.find(h)+len(h); j=s.find('</svg>',i)+6; s=s[:i]+svg(D)+s[j:]
subprocess.run(['python3','heat_section.py','.'],check=True,stdout=subprocess.DEVNULL)
frag=open('heat_fragment.html').read(); os.remove('heat_fragment.html')
new=frag[frag.find('<div class="hm"'):frag.find('</table></div>')+len('</table></div>')]
nrows=new.count('<tr><th scope="row">'); print('rows',nrows)
new=new.replace('for each of 19 builds','for each of %d builds'%nrows)
new=re.sub(r'<tr><th scope="row">([A-D]-\d+) ',lambda m:f'<tr><th scope="row"><a href="builds_saved/turn_replay-{m.group(1)}-v/turn_replay.py" title="Open this build\'s code">{m.group(1)}</a> ',new)
i=s.find('<div class="hm"'); j=s.find('</table></div>',i)+len('</table></div>')
s=s[:i]+new+s[j:]
R('All 27 final builds from the 300-word brief','All 29 final builds from the 300-word brief')
R('failed by all 27 final brief builds and 81 were passed by all of them (rescored at 3:17; every score matched; the 2 builds added at 4:17 changed neither list)','failed by all 29 final brief builds and 81 were passed by all of them (rescored at 3:17; every score matched; the 4 builds added at 4:17 changed neither list)')
R('over 27 builds. Sixteen Solo first passes from 100 to 124 (mean 113, about 2 minutes each)','over 29 builds. Seventeen Solo first passes from 100 to 124 (mean 112.5, about 2 minutes each)')
R('116, 112, 115, 111, 101 (mean 113.5, about 6 to 7 minutes)','116, 112, 115, 111, 101, 111 (mean 113, about 6 to 7 minutes)')
R('Three to thirteen runs per cell','Three to fourteen runs per cell')
R('(1 to 16 runs per cell)','(1 to 17 runs per cell)')
R('changed 16 runs by +8, -1, -2, -4, -4, -1, +3, 0, 0, +1, -4, +1, -2 (Solo + review)','changed 17 runs by +8, -1, -2, -4, -4, -1, +3, 0, 0, +1, -4, +1, -2, +1 (Solo + review)')
R('43 tests gained and 51 lost in all. That is 9 down, 4 up and 3 level; a sign test gives p of about 0.27','48 tests gained and 55 lost in all. That is 9 down, 5 up and 3 level; a sign test gives p of about 0.42')
R('A grounded review changed little in all 8 runs','A grounded review changed little in all 9 runs')
R('103 to 101 (+1 -3; its fixer made bad settings fall back to defaults instead of rejecting the call);','103 to 101 (+1 -3; its fixer made bad settings fall back to defaults instead of rejecting the call) and 110 to 111 (+5 -4);')
R('110 to 112 (+3 -1) and 103 to 105 (+2 -0).','110 to 112 (+3 -1), 103 to 105 (+2 -0) and 110 to 110 (one finding, fixed, no test changed).')
R('but the 16 Solo first passes, counting the ones that the review pipelines started from, averaged 113','but the 17 Solo first passes, counting the ones that the review pipelines started from, averaged 112.5')
R('Leak audit, one fixed rule for all 42 builds (leak_audit.py)','Leak audit, one fixed rule for all 44 builds (leak_audit.py)')
open('index.html','w').write(s); print(len(D))
