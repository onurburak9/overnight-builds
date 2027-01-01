"""Adds up the conversations of talk.py: usage: talks.py OUT_DIR SPLIT RESULT.json [index.html]   (files named U-SPLIT-KIND-FROM-ARM.json; `agc=1`, LiveKit's automatic gain, is left out of the name, so keep runs with and without it in folders of their own). Intervals: callers drawn again 2,000 times."""
import glob, json, re, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np
from evals.talk import judge
NAME = {'off': 'LiveKit as it comes', 'own': "The best LiveKit settings tried", 'gate': 'With the add-on', 'gate,turn=1': 'With the add-on, turn=True'}; ROOM = {'tv': 'A TV on', 'person': 'Someone else on the phone nearby', 'noise': 'Noise: street, crowd, machines', 'clean': 'A quiet room'}
def fill(O, page):
    """Put these numbers into the page. O: a RESULT.json, or several put together."""
    rows = [[ROOM[k], [[NAME[a], round(O[f'{k}|{a}']['answered'][0]), O[f'{k}|{a}']['done'], O[f'{k}|{a}']['turns']] for a in ('off', 'own', 'gate') if f'{k}|{a}' in O]] for k in ROOM]; g = O['tv|gate']; o = O['tv|off']; b = O['tv|own']
    note = f"{sum(x['calls'] for q, x in O.items() if 'turn=' not in q)} real sessions of up to 50 seconds: {g['calls']} TV calls from {g['callers']} callers for each setup, 12 calls for each other room, and the add-on's settings were chosen on other callers, except one rule (a line said twice is the caller's), added after a fault seen in these calls. Set up as a self-hosted agent that makes the call, with LiveKit's automatic gain on, as it is by default. A caller who hears no reply repeats themselves, so gets to say fewer things. The reply is 3 seconds long and always the same: this shows whether a reply gets through, not whether it is right. It counts when at least 80% of it was heard. Differences in the last three rooms are within chance. The TV is one voice reading almost without a break, up to 24 dB quieter than the caller; the settings are voice threshold 0.95, resuming after 0.5 seconds and a greeting that can't be interrupted, the best few tried. LiveKit Cloud's own interruption detector and paid voice isolation were not tested."
    h = open(page).read(); h = re.sub(r'/\*TALK\*/.*?/\*END\*/', lambda m: '/*TALK*/' + json.dumps(dict(rows=rows, note=note)) + '/*END*/', h, count=1, flags=re.S); open(page, 'w').write(h)
if __name__ == '__main__':
    d, sp, dest = sys.argv[1:4]; G = {}
    for f in sorted(glob.glob(f'{d}/U-{sp}-*.json')):
        k, a = re.match(rf'U-{sp}-(\w+)-\d+-(.*)\.json', f.rsplit('/', 1)[1]).groups(); a = a.replace(',agc=1', ''); G.setdefault((k, a), []).extend((r['who'], judge(r)) for r in json.load(open(f)).values())
    r = np.random.default_rng(0); O = {}
    for k in ROOM:
        for a in NAME:
            if (k, a) not in G: continue
            J = G[k, a]; W = sorted({w for w, _ in J}); s = lambda x, js: sum(j[x] for j in js); by = {w: [j for q, j in J if q == w] for w in W}; js = [j for _, j in J]
            f = {'answered': ('done', 'turns'), 'room': ('room', 'words'), 'lost': ('lost', 'words')}; o = dict(calls=len(J), callers=len(W), turns=s('turns', js), done=s('done', js), per_call=round(s('done', js) / len(J), 2), finished=s('all', js), extra=s('extra', js), early=s('early', js), first=round(float(np.median([x for j in js for x in j['first']] or [0])), 2), took=round(float(np.median([x for j in js for x in j['took']] or [0])), 1))
            T = [[[s(x, by[w]) for w in W] for x in q] for q in f.values()]; I = r.integers(0, len(W), (2000, len(W)))
            for n, (u, v) in zip(f, T): u, v = np.array(u), np.array(v); o[n] = [round(100 * float(z), 1) for z in (u.sum() / max(1, v.sum()), *np.percentile(u[I].sum(1) / np.maximum(1, v[I].sum(1)), (2.5, 97.5)))]
            O[f'{k}|{a}'] = o; print(f"{k:7}{NAME[a]:27}", f"{o['calls']} calls, {o['done']} of {o['turns']} answered = {o['answered'][0]:.0f}% ({o['answered'][1]:.0f} to {o['answered'][2]:.0f}), {o['per_call']} a call, {o['finished']} calls finished | first sound after {o['first']} s, answer over after {o['took']} s | begun too early {o['early']}, nobody asked {o['extra']} | words: room +{o['room'][0]:.0f}%, lost {o['lost'][0]:.0f}%")
    json.dump(O, open(dest, 'w'), indent=1)
    if len(sys.argv) > 4: fill(O, sys.argv[4])
