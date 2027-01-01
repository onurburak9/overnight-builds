"""Adds up the extra conversations of talk.py (talk_more.sh): callers who interrupt (cut=1), the TV at one level in every call (level=), a TV switched on after 15 s (since=15). usage: more.py OUT_DIR RESULT.json [index.html]"""
import glob, json, re, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.talk import judge
NAME = {'off': 'LiveKit as it comes', 'own': 'The best LiveKit settings tried', 'gate': 'With the add-on'}
def add(d):
    G = {}
    for f in sorted(glob.glob(f'{d}/U-*.json')):
        _, sp, kind, _, arm = f.rsplit('/', 1)[1][:-5].split('-', 4); a, *o = arm.split(','); o = [x for x in o if x not in ('own=1', 'agc=1')]; G.setdefault((o[0], kind, a), []).extend((r, judge(r)) for r in json.load(open(f)).values())
    O = {}
    for (o, k, a), J in G.items():
        s = lambda x: sum(j[x] for _, j in J); O[f'{o}|{k}|{a}'] = dict(calls=len(J), done=s('done'), turns=s('turns'), extra=s('extra'), over=s('over'), stopped=s('stop'), after=s('after'), finished=s('all'))
        if o.startswith('since'):       # things first said after the TV came on, and before
            t = float(o[6:]); L = [0, 0, 0, 0]
            for r, _ in J:
                first = {}; [first.setdefault(n, (p, q)) for (p, q), n in zip(r['spoke'], r['said'])]; K = sorted(first)
                for i, n in enumerate(K):
                    p = first[n][0]; end = first[K[i + 1]][0] if i + 1 < len(K) else 1e9; ok = any(p + .3 < x[0] < end and x[2] >= .8 * x[3] for x in r['on']); L[(p >= t) * 2] += ok; L[(p >= t) * 2 + 1] += 1
            O[f'{o}|{k}|{a}'].update(before=L[:2], since=L[2:])
    return O
if __name__ == '__main__':
    O = add(sys.argv[1]); json.dump(O, open(sys.argv[2], 'w'), indent=1); [print(k, v) for k, v in sorted(O.items())]
    if len(sys.argv) > 3:
        p = lambda a, b: [round(100 * a / max(1, b)), a, b]; bar = lambda key, f: [[NAME[a], *p(*f(O[f'{key}|{a}']))] for a in NAME if f'{key}|{a}' in O]
        M = dict(level=[[f'{l} dB quieter than the caller' if l else 'As loud as the caller', bar(f'level={l}|tv', lambda x: (x['done'], x['turns']))] for l in (24, 12, 6, 0)],
                 cut=[[n, bar(f'cut=1|{k}', lambda x: (x['after'], x['over']))] for k, n in (('tv', 'A TV on'), ('clean', 'A quiet room'))], since=[['After it came on', bar('since=15|tv', lambda x: x['since'])]])
        h = open(sys.argv[3]).read(); h = re.sub(r'/\*MORE\*/.*?/\*END\*/', lambda m: '/*MORE*/' + json.dumps(M) + '/*END*/', h, count=1, flags=re.S); open(sys.argv[3], 'w').write(h)
