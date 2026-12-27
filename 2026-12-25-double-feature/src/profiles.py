"""Write timetable/day-YYYY-MM-DD.json: for every ordered pair of cinemas, every departure worth making that day.
Usage: python src/profiles.py GTFS_FOLDER"""
import sys, json, math, datetime as dt, os
from multiprocessing import Pool
from router import *
FIRST, LAST = 10 * 60, 25 * 60 + 45        # minutes; leaving a film
F = None
def init(folder):
    global F, L; F = Feed(folder); L = F.links()
def up(s): return -(-s // 60)
def one(k):
    day = dt.date(2026, 12, 26) + dt.timedelta(k)
    C = F.day(day); ix = [c[0] for c in C]
    acc = {c: F.access(*CINEMAS[c][1:]) for c in CINEMAS}
    pats, pid, pairs = [], {}, {f'{a}|{b}': [] for a in CINEMAS for b in CINEMAS if a != b}
    for a in CINEMAS:
        for m in range(FIRST, LAST + 1):
            A = scan(C, L, acc[a], m * 60, m * 60 + 5700, ix)
            for b in CINEMAS:
                if a == b: continue
                best = min(((A[x][0] + w, x) for x, w in acc[b].items() if x in A), default=None)
                if not best: continue
                P = pairs[f'{a}|{b}']; arr = up(best[0])
                ls = legs(A[best[1]][1])
                key = tuple((F.trips[t[0]][1], F.name[p], F.name[q], F.trips[t[0]][2]) for p, _, q, _, t in ls)
                if key not in pid: pid[key] = len(pats); pats.append(key)
                row = [m, arr, pid[key], ls[0][1] // 60]
                if P and P[-1][1] >= arr: P[-1] = row      # leaving later gets there no later
                else: P.append(row)
    walk = {f'{a}|{b}': up(metres(*CINEMAS[a][1:], *CINEMAS[b][1:]) / WALK) for a in CINEMAS for b in CINEMAS if a != b}
    json.dump({'date': str(day), 'pats': pats, 'walk': walk, 'pairs': pairs}, open(f'timetable/day-{day}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    return str(day), sum(map(len, pairs.values())), len(pats)
if __name__ == '__main__':
    with Pool(4, init, (sys.argv[1],)) as p:
        for r in p.imap_unordered(one, range(9)): print(r, flush=True)
