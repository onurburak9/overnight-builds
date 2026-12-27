"""timetable/stations.json: minutes between every station and cinema by hour, weekday / Saturday / Sunday.
The slowest of six departures in the hour, so a plan built on it is on the safe side."""
import sys, json, datetime as dt
from multiprocessing import Pool
from router import *
DAYS = {'wk': dt.date(2026, 12, 29), 'sat': dt.date(2026, 12, 26), 'sun': dt.date(2026, 12, 27)}
HOURS = range(9, 26)
def init(g):
    global F, L, D; F = Feed(g); L = F.links(); D = {}
def get(k):
    if k not in D: c = F.day(DAYS[k]); D[k] = (c, [x[0] for x in c])
    return D[k]
def job(a):
    k, h = a; C, ix = get(k); st = sorted(F.pos); acc = {c: F.access(*CINEMAS[c][1:]) for c in CINEMAS}
    to = [[0] * len(CINEMAS) for _ in st]; fr = [[0] * len(CINEMAS) for _ in st]
    for q in range(6):
        t0 = (h * 60 + q * 10) * 60
        for j, c in enumerate(CINEMAS):
            A = scan(C, L, acc[c], t0, t0 + 7200, ix)
            for i, s in enumerate(st):
                v = min(A.get(s, (10 ** 9,))[0] + STATION - t0, acc[c].get(s, 10 ** 9)); fr[i][j] = max(fr[i][j], min(255, up(v)))
        for i, s in enumerate(st):
            A = scan(C, L, {s: STATION}, t0, t0 + 7200, ix)
            for j, c in enumerate(CINEMAS):
                v = min([A[x][0] + w - t0 for x, w in acc[c].items() if x in A] + [acc[c].get(s, 10 ** 9)]); to[i][j] = max(to[i][j], min(255, up(v)))
    return k, h, to, fr
def up(s): return -(-s // 60)
if __name__ == '__main__':
    g = sys.argv[1]; out = {'cinemas': list(CINEMAS), 'hours': [9, 25], 'to': {}, 'from': {}}
    f = Feed(g); out['stations'] = [[f.name[s], *f.pos[s]] for s in sorted(f.pos)]
    out['lines'] = [''] * len(out['stations']); by = {}
    for t, v in f.service.items():
        for tr, stops in v:
            for x in stops: by.setdefault(x[1], set()).add(f.trips[tr][1])
    out['lines'] = [' '.join(sorted(by.get(s, []))) for s in sorted(f.pos)]
    with Pool(4, init, (g,)) as p:
        for k, h, to, fr in p.imap_unordered(job, [(k, h) for k in DAYS for h in HOURS], chunksize=1):
            out['to'].setdefault(k, {})[h] = to; out['from'].setdefault(k, {})[h] = fr; print(k, h, flush=True)
    json.dump(out, open('timetable/stations.json', 'w'), separators=(',', ':'))
