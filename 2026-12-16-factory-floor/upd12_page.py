import json,re,subprocess,os,sys
sys.path.insert(0,'.')
from scatter_section import svg
s=open('index.html').read()
res={b['build']:b for b in json.load(open('results/results.json'))['builds'] if b['snapshot']=='final'}
m=re.search(r'const D=(\[.*?\]);\n',s); D=json.loads(m.group(1))
for b,p in [('turn_replay-C-12-v','C'),('turn_replay-D-12-v','D')]:
    r=res[b]; D.append({"b":b,"rung":"V","p":p,"pass":r['passed'],"tot":r['total'],"calls":r['calls'],"sec":r['agent_seconds'],"tok":r['tokens'],"fuzz":None,"fail":r['failed_clauses']})
s=s[:m.start(1)]+json.dumps(D)+s[m.end(1):]
def R(a,b,n=1):
    global s
    assert s.count(a)==n,(a,s.count(a)); s=s.replace(a,b)
R('["D-11 (Solo+grounded review)", 119, 118, 0, 1]','["D-11 (Solo+grounded review)", 119, 118, 0, 1], ["C-12 (Solo+review)", 110, 111, 3, 2], ["D-12 (Solo+grounded review)", 110, 112, 3, 1]')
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
R('All 23 final builds from the 300-word brief','All 25 final builds from the 300-word brief')
R('over 23 builds. Fourteen Solo first passes from 100 to 124 (mean 114, about 2 minutes each)','over 25 builds. Fifteen Solo first passes from 100 to 124 (mean 113, about 2 minutes each)')
R('116, 112, 115 (mean 115, about 6 to 7 minutes)','116, 112, 115, 111 (mean 114.5, about 6 to 7 minutes)')
R('(1 to 14 runs per cell)','(1 to 15 runs per cell)')
R('From the brief, the usual review steps changed 14 runs by +8, -1, -2, -4, -4, -1, +3, 0, 0, +1, -4 (Solo + review)','From the brief, the usual review steps changed 15 runs by +8, -1, -2, -4, -4, -1, +3, 0, 0, +1, -4, +1 (Solo + review)')
R('39 tests gained and 46 lost in all. That is 8 down, 3 up and 3 level; a sign test gives p of about 0.23','42 tests gained and 48 lost in all. That is 8 down, 4 up and 3 level; a sign test gives p of about 0.39')
R('six fixers started counting agent audio','seven fixers (one of them grounded) started counting agent audio')
R('A grounded review changed little in 6 of 6 runs','A grounded review changed little in all 7 runs')
R('It lost 1 test in all (D-11) and gained 1.','It lost 2 tests in all (D-11, D-12) and gained 4.')
R('111 to 112 (+6 -5) and 119 to 115;','111 to 112 (+6 -5), 119 to 115 and 110 to 111 (+3 -2);')
R('111 to 111 and 119 to 118.','111 to 111, 119 to 118 and 110 to 112 (+3 -1).')
R('but the 14 Solo first passes, counting the ones that the review pipelines started from, averaged 114','but the 15 Solo first passes, counting the ones that the review pipelines started from, averaged 113')
open('index.html','w').write(s); print(len(D))
