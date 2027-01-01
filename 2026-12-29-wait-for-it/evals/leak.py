"""Does one side leak into the other side's recording? Envelope correlation while only the agent talks, against a shifted control."""
import sys, glob, os, random; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
from evals.make_turns import call
w = sys.argv[1]; random.seed(5)
sids = sorted(os.path.basename(f)[:-5] for f in glob.glob(f'{w}/data/transcript/*.json')); C = []; Z = []; ghost = n = 0
def env(r, sid, sh):
    x, _ = sf.read(f'{w}/audio/{r}/{sid}.wav'); k = int(sh * 8000); x = np.concatenate([np.zeros(k), x]); m = len(x) // 160
    return np.log(np.sqrt((x[:m*160].reshape(m, 160) ** 2).mean(1)) + 1e-4)
for sid in random.sample(sids, 200):
    s, sh, _ = call(w, sid); a, c = env('agent', sid, sh['agent']), env('caller', sid, sh['caller']); best = []; ctl = []
    for u in s['agent']:
        if not u['w'] or u['b'] - u['a'] < 2 or any(x['w'] and x['a'] < u['b'] + .5 and x['b'] > u['a'] - .5 for x in s['caller']): continue
        n += 1; ghost += any(x['a'] < u['b'] and x['b'] > u['a'] for x in s['caller'])
        i, j = int(u['a'] * 50), int(u['b'] * 50)
        def cc(l):
            q, r = a[i:j], c[i + l:j + l]
            return np.corrcoef(q, r)[0, 1] if len(q) == len(r) and q.std() > 0 and r.std() > 0 else np.nan
        best.append(np.nanmax([cc(l) for l in range(0, 30)] or [0])); ctl.append(np.nanmax([cc(l) for l in range(60, 90)] or [0]))
    if best: C.append(np.nanmean(best)); Z.append(np.nanmean(ctl))
C, Z = np.array(C), np.array(Z)
print(f'{len(C)} calls; envelope correlation within 0.6 s: median {np.nanmedian(C):.2f}, control (1.2 to 1.8 s later) {np.nanmedian(Z):.2f}; calls where it beats the control by 0.3: {np.mean(C-Z>.3)*100:.0f}%')
print(f'agent-only utterances of 2 s or more: {n}; caller channel read as speech in {100*ghost/n:.1f}%')
