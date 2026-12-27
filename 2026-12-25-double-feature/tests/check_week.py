"""The week planner against the timetable itself: plans random wish lists with src/week.js, then re-times every change
with router.py (not the saved day files). Usage: python3 tests/check_week.py GTFS_FOLDER"""
import sys, json, os, math, subprocess, datetime as dt
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + '/../src')
from router import *
JS = r"""
const { Engine: E } = require('%s/../src/engine.js'), { Week: W } = require('%s/../src/week.js'), fs = require('fs'), J = f => JSON.parse(fs.readFileSync('%s/../out/' + f)), F = J('films.json'), ds = [...new Set(F.shows.map(s => s.d))].sort();
const days = ds.map(d => ({ d, day: J(`day-${d}.json`), plans: [], list: F.shows.filter(s => s.d === d).map(s => ({ ...F.films[s.f], start: E.mins5(s.t), soldOut: s.x })) })), keys = [...new Set(F.films.map(E.film))]; let s = 3; const r = n => (s = s * 48271 %% 2147483647) %% n;
const out = []; for (let k = 0; k < 40; k++) { const want = [...new Set(Array.from({ length: 10 }, () => keys[r(keys.length)]))]; for (const x of W.week(days, want, { ...E.DEF, per: 3, from: 600, to: 1560 }).days) for (let i = 1; i < x.films.length; i++) { const [a, b] = [x.films[i - 1], x.films[i]]; out.push([x.d, a.cinema, b.cinema, E.out(a, E.DEF), b.start, x.links[i - 1].slack]); } } console.log(JSON.stringify(out));
""" % (H, H, H)
rows_ = json.loads(subprocess.run(['node', '-e', JS], capture_output=True, text=True, check=True).stdout)
F = Feed(sys.argv[1]); L = F.links(); memo = {}; acc = {c: F.access(*CINEMAS[c][1:]) for c in CINEMAS}; bad = moved = 0
for d, a, b, leave, start, slack in rows_:
    if a == b: arr = leave + 5
    else:
        moved += 1
        if d not in memo: C = F.day(dt.date.fromisoformat(d)); memo[d] = (C, [c[0] for c in C])
        A = scan(memo[d][0], L, acc[a], leave * 60, leave * 60 + 5700, memo[d][1])
        arr = min((math.ceil((A[x][0] + w) / 60) for x, w in acc[b].items() if x in A), default=10 ** 9)
        w = math.ceil(metres(*CINEMAS[a][1:], *CINEMAS[b][1:]) / WALK / 60)
        if w <= 30: arr = min(arr, leave + w)
    if start - arr != slack or slack < (10 if a == b else 20): bad += 1; print('DIFF', d, a, b, leave, start, slack, start - arr)
print(len(rows_), 'changes in 40 planned weeks,', moved, 'between cinemas,', bad, 'differ'); sys.exit(bool(bad or not moved))
