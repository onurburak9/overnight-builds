"""What still stops or silences the agent in a real session with a recogniser? One line a sentence the caller left alone. usage: why.py MIX_DIR OUT.json"""
import json, sys
S = {s['id']: s for s in json.load(open(sys.argv[1] + '/scenes.json'))}; R = json.load(open(sys.argv[2]))
for i, r in R['raw'].items():
    for (a, b), o in zip(S[i]['talk'], r):
        if any(a <= u['a'] < b for u in S[i]['put']): continue
        if o['silent'] < 1: continue
        w = [x for x in R['said'][i] if a - 1 <= x[0] <= b]; print(f"{i[:14]} {a:5.1f}-{b:5.1f} silent {o['silent']:4.1f} late {o['late'] if o['late'] is None else round(o['late'], 1)} stops", [round(t, 1) for t in o['stops']][:4], '|', '; '.join(f'{t:.1f} {s} "{x}"' for t, s, x in w))
