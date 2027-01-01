"""Which digits do real recognisers lose? The number a person typed against the number each recogniser wrote, digit by digit, split by whether two
neighbouring digits are the same ("four four"); and how often two recognisers that agree are right. usage: digits.py WORK_DIR STT_DIR"""
import sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.real_words import *
def digits(x): return ''.join(d.replace('+', '') for d, _ in E.runs(x))
def lost(h, x):
    """'same', 'one of a pair' (put one repeated digit back and it is right), 'short', 'long' or 'wrong digit'."""
    if h == x: return 'same'
    if len(x) < len(h):
        y = h
        while len(y) > len(x):
            c = [y[:i] + y[i + 1:] for i in range(1, len(y)) if y[i] == y[i - 1]]
            if x in c: return 'one of a pair'
            if not c: break
            y = c[0]
        return 'short'
    return 'long' if len(x) > len(h) else 'wrong digit'
if __name__ == '__main__':
    T, _ = load(sys.argv[1]); T = [t for t in T if t['kind'] in KINDS]; S = {"the dataset's recogniser": machine}
    for f in sorted(glob.glob(sys.argv[2] + '/*.json')): n = os.path.basename(f)[:-5]; S[n] = stt(n, json.load(open(f)))
    H = [(t, digits(typed(t)[-1][1])) for t in T if E.state(which(t), typed(t)[-1][1]) == 'complete']; pair = np.array([any(a == b for d, _ in E.runs(typed(t)[-1][1]) for a, b in zip(d, d[1:])) for t, _ in H]); who = np.array([t['who'] for t, _ in H])
    print(f'{len(H)} whole numbers; {pair.sum()} have the same digit twice in a row somewhere')
    G = {}
    for n, f in S.items():
        G[n] = [digits((f(t) or [(0, '')])[-1][1]) for t, _ in H]
        k = np.array([lost(h, digits((f(t) or [(0, '')])[-1][1])) for t, h in H]); ok = k == 'same'; c = lambda m: ', '.join(f'{x} {100*np.mean(k[m] == x):.0f}%' for x in ('one of a pair', 'short', 'long', 'wrong digit'))
        diff = lambda i: 100 * (ok[i][~pair[i]].mean() - ok[i][pair[i]].mean()); lo, hi = boot(who, diff, 400)
        print(f'{n:26s} every digit right: {100*ok[pair].mean():.0f}% with a pair, {100*ok[~pair].mean():.0f}% without (difference {diff(np.arange(len(ok))):.0f} [{lo:.0f}, {hi:.0f}])\n   with a pair: {c(pair)}\n   without:     {c(~pair)}')
    for n in G:
        one = [lost(h, x) for x, (_, h) in zip(G[n], H) if len(x) == len(h) - 1]; print(f'{n:26s} exactly one digit short: {len(one)} answers, {sum(o == "one of a pair" for o in one)} of them lost one of a pair')
    print('two recognisers on the same answer:'); N = [n for n in G if n != "the dataset's recogniser"]
    for a, b in [(a, b) for i, a in enumerate(N) for b in N[i + 1:] if a.split('-')[0] != b.split('-')[0]]:
        same = np.array([x == y and x != '' for x, y in zip(G[a], G[b])]); good = np.array([x == h for x, (_, h) in zip(G[a], H)]); seen = np.array([E.state(which(t), (S[a](t) or [(0, '')])[-1][1]) == 'complete' for t, _ in H]); m = same & seen
        print(f'   {a} + {b}: write the same digits {100*same.mean():.0f}% of the time, then right {100*good[same].mean():.1f}%; the same and a whole number {100*m.mean():.0f}%, then right {100*good[m].mean():.1f}% ({(m & ~good).sum()} wrong)')
