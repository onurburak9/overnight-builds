// Bills with fixed plans: the fast search against trying every pair and triple whole. Needs out/ built. node --test tests/plans.test.js
const test = require('node:test'), A = require('node:assert'), fs = require('fs'), { Engine: E } = require('../src/engine.js');
const root = __dirname + '/../out/', J = f => JSON.parse(fs.readFileSync(root + f)), F = J('films.json'), ST = J('stations.json');
let seed = 5; const rnd = n => (seed = (seed * 48271) % 2147483647) % n;
for (const [d, kind] of [['2026-12-26', 'sat'], ['2026-12-27', 'sun'], ['2026-12-30', 'wk'], ['2027-01-02', 'sat']]) test(d, () => {
  const day = { ...J(`day-${d}.json`), stations: ST, kind }, L = F.shows.filter(s => s.d === d).map((s, i) => ({ ...F.films[s.f], start: E.mins5(s.t), soldOut: s.x, i }));
  let found = 0;
  for (let k = 0; k < 12; k++) {
    const plans = Array.from({ length: 1 + k % 2 }, () => { const a = 660 + rnd(660); return { station: rnd(ST.stations.length), start: a, end: a + 30 + rnd(120) }; });
    const o = { ...E.DEF, allowTight: true, gapMax: 1e9, plans, extra: rnd(3) * 5 }, good = fs => ['ok', 'tight'].includes(E.evening(day, fs, plans, o).state);
    const U = L.filter(s => !s.soldOut), pairs = []; for (const a of U) for (const b of U) if ((a.start < b.start || (a.start === b.start && a.i < b.i)) && E.film(a) !== E.film(b) && good([a, b])) pairs.push(`${a.i},${b.i}`);
    A.deepEqual(E.chains(day, L, 2, o).map(c => c.films.map(f => f.i).join()).sort(), pairs.sort()); found += pairs.length;
    if (k < 2) { const S = U.filter(s => good([s])), three = []; for (const a of S) for (const b of S) if (b.start > a.start) for (const c of S) if (c.start > b.start && new Set([a, b, c].map(E.film)).size === 3 && good([a, b, c])) three.push([a.i, b.i, c.i].join());
      A.deepEqual(E.chains(day, L, 3, o).map(c => c.films.map(f => f.i).join()).sort(), three.sort()); }
  }
  A.ok(found > 100, String(found));
});
