"""Which delays suit YOUR callers? Reads your own two-channel recordings, on your machine, nothing is sent anywhere.

    python evals/own_calls.py recordings/ [--caller 0] [--sound 0.7] [--words 0.5] [--json out.json]

recordings/*.wav (or .flac .ogg .mp3): caller on one channel, whoever answers on the other. Best are calls answered by PEOPLE:
an agent that jumps in early hides the pauses it cut short.
Optional recordings/NAME.json: [{"a": 3.2, "b": 5.0, "text": "What is your address?"}, ...] what the answering side said and when
(seconds), to split the pauses by question. Add "who": "caller" lines, one per stretch of speech, and the longer wait ends when the number is whole,
as it does in waitfor/patience.py; without them its waits are shown at their longest. --sound: seconds from the decision to the first sound of a reply. --words: seconds until
speech-to-text has the last word; nothing is decided before that."""
import argparse, collections, glob, json, os, sys; from multiprocessing import get_context; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
from lib import turns as T, policy as Q
from waitfor import enough
from evals.vad_all import to16k
from evals.detect import lk as eot
THR = 0.249899

def voice(y):
    from livekit.local_inference import VAD
    v = VAD(); return [v.predict(y[i:i + 512]) for i in range(0, len(y) - 511, 512)]
def read(path, caller):
    x, sr = sf.read(path, dtype='int16', always_2d=True)
    if x.shape[1] != 2: raise ValueError(f'{path}: {x.shape[1]} channel(s), needs 2 (caller and agent apart)')
    return [to16k(x[:, c].copy(), sr) if sr != 16000 else x[:, c].copy() for c in (caller, 1 - caller)]
def turns_of(path, caller):
    c, a = read(path, caller); cs, ag = T.segments(voice(c)), T.segments(voice(a)); side = os.path.splitext(path)[0] + '.json'
    lines = json.load(open(side)) if os.path.exists(side) else []; theirs = [s for s in lines if s.get('who') == 'caller']
    said = [dict(a=s['a'], b=s['b'], w=T.words(s['text'].lower().replace('?', '').replace(',', '').replace('.', ''))) for s in lines if s.get('who') != 'caller'] or None
    agent = T.tag(ag, said, 0) if said else [dict(a=x, b=y, w=['okay'] if y - x < .6 else ['…']) for x, y in ag]      # without words: under 0.6 s counts as "mm-hm"
    out = T.build([dict(a=x, b=y, w=['…']) for x, y in cs], agent)
    for k, t in enumerate(out):
        t.update(id=f'{os.path.basename(path)}:{k}', kind=T.ask_type(t['ask']) if said else 'all questions')
        end = lambda i: t['segs'][i + 1]['a'] if i + 1 < len(t['segs']) else 1e9
        if theirs and t['kind'] in enough.DONE: t['state'] = [enough.state(t['kind'], ' '.join(s['text'] for s in theirs if s['a'] >= t['segs'][0]['a'] - .5 and s['b'] <= max(g['b'] + .3, min(end(i), g['b'] + 1)))) for i, g in enumerate(t['segs'])]
        t['p'] = {f'{i},{j}': eot(c, t['segs'][i]['a'], s['b']) for j, s in enumerate(t['segs']) for i in {0, max(0, j - 1), j}}
    return out
def _one(a):
    try: return turns_of(*a)
    except Exception as e: return str(e)
def report(ts, L, G=.5):
    p = lambda t, j, s, g: t['p'].get(f'{s},{j}', t['p'][f'0,{j}'])
    def go(pol): r = [Q.play(t, Q.after_words(pol, G), L) for t in ts]; return 100 * np.mean([x['cut'] is not None for x in r]), np.array([x['delay'] for x in r])
    rows = []
    for lo in (.3, .5, .7, 1.0, 1.4, 2.0, 2.5, 3.0):
        for hi in sorted({lo, 1.5, 2.5, 3.5}):
            if hi >= lo and (lo >= G or lo == .3): c, d = go(Q.detector(p, THR, lo, hi)); rows.append((lo, hi, c, d.mean(), np.percentile(d, 90)))
    return go(Q.detector(p, THR, .3, 2.5)), rows
def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('folder'); a.add_argument('--caller', type=int, default=0, choices=(0, 1)); a.add_argument('--sound', type=float, default=.7); a.add_argument('--words', type=float, default=.5); a.add_argument('--json')
    o = a.parse_args(argv); ts, bad = [], []
    files = sorted(x for e in ('wav', 'flac', 'ogg', 'mp3') for x in glob.glob(f'{o.folder}/*.{e}'))
    os.environ['OMP_NUM_THREADS'] = '1'      # one core each, all cores busy
    with get_context('spawn').Pool(min(len(files), os.cpu_count()) or 1) as pool:
        for r in pool.imap(_one, [(f, o.caller) for f in files]): bad.append(r) if isinstance(r, str) else ts.extend(r)
    for b in bad: print('skipped', b)
    if not ts: print('No caller turns found. Is the caller on the other channel? Try --caller 1.'); return None
    (c, d), rows = report(ts, o.sound, o.words); print(f'{len(ts)} caller turns.\nLiveKit defaults (0.3 / 2.5 s): jumped in before the caller had finished in {c:.1f} of 100 turns, decided after {d.mean():.2f} s on average.')
    best = [r for r in rows if not any(q[2] <= r[2] and q[3] < r[3] - 1e-9 or q[2] < r[2] and q[3] <= r[3] for q in rows)]
    print('\nSettings worth choosing between (min_delay, max_delay):')
    for r in sorted(best, key=lambda r: r[3]): print(f'  {r[0]:.1f} / {r[1]:.1f} s   jumped in {r[2]:5.1f} of 100   average wait {r[3]:.2f} s, slowest tenth over {r[4]:.1f} s')
    by = collections.defaultdict(list); [by[t['kind']].append(t) for t in ts]; long = {}
    print('\nPauses over a second in the middle of an answer, by question:')
    for k, v in sorted(by.items(), key=lambda x: -len(x[1])):
        g = [max([b['a'] - a['b'] for a, b in zip(t['segs'], t['segs'][1:])] or [0]) for t in v]; share = 100 * np.mean(np.array(g) > 1); long[k] = (len(v), share)
        print(f'  {k:16s} {len(v):4d} turns   {share:3.0f}%' + ('   too few to trust' if len(v) < 30 else '   nine in ten pauses end within %.1f s' % np.percentile(g, 90) if share > 20 else ''))
    p0 = lambda t, j, s, g: t['p'].get(f'{s},{j}', t['p'][f'0,{j}']); pd = Q.detector(p0, THR, .3, 2.5); waits = {}
    for k, (n, share) in long.items():
        if n < 30 or share < 20 or len(by) < 2: continue
        if not waits: print('\nA longer wait after these questions only (waitfor/patience.py), seconds when the detector is sure / when it is not:')
        m = by[k]; line = []
        for h in (0, (1.5, 3.0), (2.5, 4.0), (4.0, 4.0)):
            q = [Q.play(t, Q.hold(pd, {k: h}, (lambda t, j: t['state'][j]) if 'state' in t else None, o.words, Q.surely(p0, THR)), o.sound) for t in m]; line.append((h, 100 * np.mean([x['cut'] is not None for x in q]), float(np.mean([x['delay'] for x in q]))))
        waits[k] = line; print(f'  {k:16s} ' + '   '.join(f"{'as now' if not h else '%g / %g s' % h}: jumped in {c:.0f}%, wait {d:.1f} s" for h, c, d in line))
    if len(ts) < 200: print(f'\nOnly {len(ts)} turns: read this as a hint. A few hundred turns from several callers are needed before changing a setting.')
    out = dict(turns=len(ts), default=[c, float(d.mean())], rows=[[float(x) for x in r] for r in rows], by=long, waits=waits)
    if o.json: json.dump(out, open(o.json, 'w'))
    return out
if __name__ == '__main__': main()
