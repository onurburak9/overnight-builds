"""All calls to turns.json. usage: make_turns.py WORK_DIR OUT.json"""
import collections, glob, json, os, sys
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import turns as T
def call(w, sid, vad='vad', **kw):
    dur = {r: sf.info(f'{w}/audio/{r}/{sid}.wav').duration for r in ('agent', 'caller')}
    sh = {'agent': T.shift(dur['agent'], dur['caller']), 'caller': T.shift(dur['caller'], dur['agent'])}
    tx = T.load_words(f'{w}/data/transcript/{sid}.json')
    return {r: T.tag(T.segments(np.load(f'{w}/{vad}/{r}/{sid}.npy'), **kw), tx[r], sh[r]) for r in dur}, sh, T.spoken(tx['caller'], sh['caller']), T.machine(f'{w}/data/transcript/{sid}.json', sh['caller'])
if __name__ == '__main__':
    w, out = sys.argv[1:3]; drops, res = {}, []
    for f in sorted(glob.glob(f'{w}/data/transcript/*.json')):
        sid = os.path.basename(f)[:-5]; m = json.load(open(f'{w}/data/metadata/{sid}.json'))
        s, sh, sp, mw = call(w, sid)
        for k, t in enumerate(T.build(s['caller'], s['agent'], drops)):
            t.update(sid=sid, k=k, who=m['caller']['speaker_id'], agent_who=m['agent']['speaker_id'], shift=sh['caller'], kind=T.ask_type(t['ask']),
                     heard=[x for x in mw if t['segs'][0]['a'] - .3 <= x[1] < t['agent_next']],
                     spoken=[x for x in sp if t['segs'][0]['a'] - .3 <= x[0] < t['agent_next']])
            res.append(t)
    json.dump(res, open(out, 'w'))
    print(len(res), 'turns', len({t['sid'] for t in res}), 'calls', len({t['who'] for t in res}), 'callers'); print(drops)
    print(collections.Counter(t['kind'] for t in res).most_common())
