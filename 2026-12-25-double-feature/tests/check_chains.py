"""AC3: rebuild every pair and triple from scratch, routing with the timetable itself (not the saved profiles),
and compare with what the page's engine lists. Usage: python tests/check_chains.py GTFS_FOLDER [dates]"""
import sys, json, os, datetime as dt, math, subprocess, unicodedata, re
from multiprocessing import Pool
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + '/../src')
from router import *
TR = {'bam': 12, 'quad': 10, 'filmforum': 5, 'moma': 2, 'momi': 5}
def key(t): return re.sub('[^a-z0-9]+', '', unicodedata.normalize('NFD', t.lower()))
def init(g):
    global F, L; F = Feed(g); L = F.links()
def day(d):
    J = json.load(open(H + '/../out/films.json')); C = F.day(dt.date.fromisoformat(d)); ix = [c[0] for c in C]
    S = []
    for i, s in enumerate(J['shows']):
        if s['d'] == d and not s['x']:
            f = J['films'][s['f']]; h, m = map(int, s['t'].split(':')); S.append((i, f['cinema'], h * 60 + m, f['runtime'] + (s.get('talk') or 0), key(f['title'])))
    acc = {c: F.access(*CINEMAS[c][1:]) for c in TR}; memo, ok = {}, set()
    for a in S:
        leave = a[2] + TR[a[1]] + a[3] + 3
        for b in S:
            if b[4] == a[4]: continue
            if a[1] == b[1]: arr = leave + 5
            else:
                if (a[1], leave) not in memo: memo[a[1], leave] = scan(C, L, acc[a[1]], leave * 60, leave * 60 + 5700, ix)
                A = memo[a[1], leave]
                arr = min((math.ceil((A[x][0] + w) / 60) for x, w in acc[b[1]].items() if x in A), default=10 ** 9)
                w = math.ceil(metres(*CINEMAS[a[1]][1:], *CINEMAS[b[1]][1:]) / WALK)
                if w <= 30: arr = min(arr, leave + w)
            if arr <= b[2]: ok.add((a[0], b[0]))
    K = {s[0]: s[4] for s in S}; nx = {}
    for a, b in ok: nx.setdefault(a, []).append(b)
    return d, ok, {(a, b, c) for a, b in ok for c in nx.get(b, []) if K[c] != K[a]}
if __name__ == '__main__':
    subprocess.run(['node', H + '/dump_chains.js'], check=True); E = json.load(open('/tmp/chains.json')); bad = n2 = n3 = 0
    ds = sys.argv[2:] or sorted(E)
    with Pool(4, init, (sys.argv[1],)) as p:
        for d, two, three in p.imap(day, ds):
            e2 = {tuple(map(int, x.split(','))) for x in E[d]['2']}; e3 = {tuple(map(int, x.split(','))) for x in E[d]['3']}
            bad += len(two ^ e2) + len(three ^ e3); n2 += len(two); n3 += len(three)
            print(d, len(two), 'pairs', len(three), 'triples; differences', len(two ^ e2), len(three ^ e3), sorted(two ^ e2)[:3])
    print(n2, n3, 'differences', bad); sys.exit(bool(bad))
