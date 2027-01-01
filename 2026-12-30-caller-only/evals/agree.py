"""Every real session made so far against the replay: same outcome a sentence, and the two sets of numbers. Real sessions say each sentence outright, so the replay leaves out the 'thinking' moment here.
usage: agree.py MIX_DIR HEAR_DIR OUT.json WHOLE.json..."""
import collections, json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.sim import judge, load, sim, sums
if __name__ == '__main__':
    d, v, dest, *F_ = sys.argv[1:]; S = {s['id']: s for s in json.load(open(f'{d}/scenes.json'))}; G = collections.defaultdict(lambda: ([], [], set()))
    for f in F_:
        R = json.load(open(f)); on = R['on'] == 'on'
        for i, r in R['raw'].items():
            s = S[i]; q = sim(s, *load(s, d, v), {} if on else None, 3. if R['io'] == 'in' else 0., think=0., **(dict(greet=1, back=1.) if on else {})); a, b, c = G[R['io'], R['on']]; a += judge(s, r); b += judge(s, q); c.add(i)
    J = {}; same = n = 0
    for (io, on), (a, b, c) in sorted(G.items()):
        e = sum((x['stop'] == y['stop']) if x['free'] else (x['kept'] == y['kept']) for x, y in zip(a, b)); same += e; n += len(a); J[f'{io}|{on}'] = dict(calls=len(c), same=e, n=len(a), live=sums(a), replay=sums(b))
        for k, z in (('live', a), ('replay', b)): print(f'{io:3} gate {on:3} {k:6}', '{n} free: silent {silent:.0f}% late {late:.0f}% stopped {stop:.0f}% | {k} interruptions: kept {kept:.0f}%'.format(**sums(z)), f'| {len(c)} calls, same outcome {e} of {len(a)}')
    J['same'], J['n'] = same, n; print('same outcome in all', same, 'of', n, f'({100 * same / n:.0f}%)'); json.dump(J, open(dest, 'w'))
