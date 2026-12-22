"""Plays a file made with  ring.py TEAM --save FILE  back through ring.py's own loop, with the settings it ran with, and shows what
the games then did. It shows scores.   python3 scripts/replay_saved.py FILE"""
import collections,json,pathlib,sys,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]));import ring
class End(Exception): pass
def load(lines):
    """The runs in a file: [(header, looks)], and how many lines were cut off or not ours."""
    runs=[];bad=0
    for l in lines:
        if not l.strip(): continue
        try: d=json.loads(l);assert isinstance(d,dict) and ('start' in d or (runs and 't' in d))
        except (ValueError,AssertionError): bad+=1;continue
        if 'start' in d: runs.append((d,[]))
        else: runs[-1][1].append(d)
    return runs,bad
def replay(head,looks):
    rings=[ring.Ring(g,head['watch'],head['at']) for g in head['games']];said=[];n=[-1]
    out={g['id']:dict(name=r.name,looks=0,unread=0,close=None,last=None,status=collections.Counter()) for g,r in zip(head['games'],rings)};lost=0
    def get(day):
        if day is None: n[0]+=1
        if n[0]>=len(looks): raise End
        p=looks[n[0]]['pages'].get(day or '')
        if not p or 'raw' in p: raise ring.FeedError('failed that time')
        return ring.parse(dict(events=p['events']))
    clock=lambda:head['start'] if n[0]<0 else looks[n[0]]['t']
    try: ring.follow(rings,get,lambda s:None,lambda m:said.append((clock(),m)),head['every'],clock)
    except End: pass
    for L in looks:
        lost+=not L['pages'].get('') or 'raw' in L['pages']['']
        G={}
        for p in L['pages'].values():
            if p and 'raw' not in p: G.update(ring.parse(dict(events=p['events'])))
        for i,g in G.items():
            o=out[i];o['looks']+=1;o['status'][f"{g['state']} {g['status']}"]+=1;o['unread']+=g['state']=='in' and g['played'] is None
            if g['played'] is not None:
                o['last']=(ring.when(g),abs(g['lead']))
                if g['played']>=45 and abs(g['lead'])<=3 and o['close'] is None: o['close']=L['t']
    return said,out,lost
def main(path):
    clock=lambda t:time.strftime('%a %H:%M',time.localtime(t));runs,bad=load(open(path))
    if bad: print(f'{bad} lines were cut off and left out.')
    for head,looks in runs:
        said,out,lost=replay(head,looks);print(f"\nStarted {clock(head['start'])}, ringing at {head['at']}{', watching' if head['watch'] else ''}: {len(looks)} looks, {lost} failed.")
        for o in out.values():
            print(f"{o['name']}: seen {o['looks']} times, {o['unread']} unreadable. ESPN called it: {', '.join(f'{k} x{v}' for k,v in o['status'].items()) or 'nothing'}")
            print('  first within 3 late: '+(clock(o['close']) if o['close'] else 'never')+(f". Last seen: {o['last'][0]}, {o['last'][1]} apart" if o['last'] else ''))
        for t,m in said or [(None,'It said nothing.')]: print(f"  {clock(t)+'  ' if t else ''}{m}")
if __name__=='__main__': main(sys.argv[1])
