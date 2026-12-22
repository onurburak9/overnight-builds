"""How often call.py understands phrases written by someone who hadn't seen its code: python3 scripts/call_phrases.py FILE"""
import json,pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import call
RING="LAL at GS is worth turning on: 5:20 left in the 4th quarter."
def told():
    t=call.Talk(RING);t.hear('Hello?');return t
def did(t,say,do): return {'mute':'stop','later':'later','end':'ok','redial':'machine'}.get(do) or ('score' if say and 'know the score' in say else 'again' if say and 'worth turning' in say else 'none')
def score(p):
    r={k:[(x,g) for x in v for g in [did(None,*told().hear(x))] if g!=k] for k,v in p['intents'].items()}
    r['voicemail']=[(x,g) for x in p['voicemail'] for g in [call.Talk(RING).hear(x)[1]] if g!='redial']
    r['person']=[(x,g) for x in p['person'] for g in [call.Talk(RING).hear(x)[1]] if g=='redial']
    r['screen']=[(x,g) for x in p['screen'] for g in [call.Talk(RING).hear(x)[0]] if not g or 'asked for' not in g]
    return r
if __name__=='__main__':
    p=json.load(open(sys.argv[1]));r=score(p);n={**{k:len(v) for k,v in p['intents'].items()},**{k:len(p[k]) for k in('voicemail','person','screen')}}
    for k,v in r.items(): print(f'{k:10}{n[k]-len(v)}/{n[k]}',*[f'\n     {x!r} -> {g}' for x,g in v])
