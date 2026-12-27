// The week planner against a plain search over every way to hand out the films. Needs out/ built. node --test tests/week.test.js
const test = require('node:test'), A = require('node:assert'), fs = require('fs'), { Engine: E } = require('../src/engine.js'), { Week: W } = require('../src/week.js');
const root = __dirname + '/../out/', J = f => JSON.parse(fs.readFileSync(root + f)), F = J('films.json'), ST = J('stations.json');
const ds = [...new Set(F.shows.map(s => s.d))].sort(), days = ds.map(d => { const w = new Date(d + 'T12:00').getDay(); return { d, day: { ...J(`day-${d}.json`), stations: ST, kind: w === 6 ? 'sat' : w === 0 || d === '2027-01-01' ? 'sun' : 'wk' }, plans: [], list: F.shows.filter(s => s.d === d).map(s => ({ ...F.films[s.f], start: E.mins5(s.t), soldOut: s.x })) }; });
let seed = 11; const rnd = n => (seed = (seed * 48271) % 2147483647) % n;
const count = {}; for (const s of F.shows) { const k = E.film(F.films[s.f]); count[k] = (count[k] || 0) + 1; } const keys = Object.keys(count), rare = keys.filter(k => count[k] < 3);
const good = (D, fs, o, fx = []) => fs.every(f => !f.soldOut && f.start >= o.from && E.out(f, o) <= o.to) && (o.allowTight ? ['ok', 'tight'] : ['ok']).includes(E.evening(D.day, [...fs, ...fx], D.plans, o).state);
// every film: left out, or any one of its showings; keeps the most films, then the fewest days (or the thinnest)
function plain(D, want, o) {
  let top = [-1]; const got = D.map(() => []);
  const go = i => {
    if (i === want.length) { let n = 0, pen = 0; for (let k = 0; k < D.length; k++) if (got[k].length) { const s = [...got[k]].sort((a, b) => a.start - b.start); const fx = D[k].fixed || [], all = [...s, ...fx].sort((a, b) => a.start - b.start); if (all.length > o.per || new Set(all.map(E.film)).size < all.length || !good(D[k], s, o, fx)) return; n += s.length; pen += o.spread ? all.length ** 2 - fx.length ** 2 : fx.length ? 0 : 1; } if (n > top[0] || (n === top[0] && pen < top[1])) top = [n, pen]; return; }
    go(i + 1); for (let k = 0; k < D.length; k++) if (got[k].length < o.per) for (const s of D[k].list) if (E.film(s) === want[i]) { got[k].push(s); go(i + 1); got[k].pop(); }
  };
  go(0); return top;
}
test('matches a plain search', () => {
  let clash = 0;
  for (let k = 0; k < 120; k++) {
    const want = [...new Set(Array.from({ length: 5 }, () => rare[rnd(rare.length)]))]; if (k % 3 === 0) want[0] = keys.filter(x => count[x] < 14)[rnd(keys.filter(x => count[x] < 14).length)];
    const D = days.map(x => ({ ...x, fixed: k % 4 === 1 && rnd(2) ? [x.list[rnd(x.list.length)]] : [], plans: rnd(3) ? [] : [{ station: rnd(ST.stations.length), start: 1080 + rnd(120), end: 1200 + rnd(90) }] })), o = { ...E.DEF, per: 1 + k % 3, spread: k % 2 === 1, allowTight: k % 5 === 0, from: k % 4 ? 600 : 900, to: 1560 };
    const u = [...new Set(want)], g = W.week(D, u, o), p = plain(D, u, o), fx = x => D.find(y => y.d === x.d).fixed, n = g.days.reduce((s, x) => s + x.films.length - fx(x).length, 0), pen = g.days.reduce((s, x) => s + (o.spread ? x.films.length ** 2 - fx(x).length ** 2 : fx(x).length ? 0 : 1), 0);
    A.deepEqual([n, pen], p, u.join()); A.equal(n + g.left.length, u.length); if (g.left.length) clash++;
    for (const x of g.days) A.ok(good(D.find(y => y.d === x.d), x.films.filter(f => !f.fixed), o, fx(x)) && x.films.length <= o.per && x.films.filter(f => f.fixed).length === fx(x).length); A.equal(new Set(g.days.flatMap(x => x.films.filter(f => !f.fixed).map(E.film))).size, n);
  }
  A.ok(clash > 5 && clash < 115, `lists that don't all fit: ${clash}`);
});
test('fourteen films stay quick', () => { const o = { ...E.DEF, per: 3, spread: false, from: 600, to: 1560 }, common = [...keys].sort((a, b) => count[b] - count[a]).slice(0, 14), t = Date.now(), g = W.week(days, common, o); console.log('14 most shown films:', Date.now() - t, 'ms, left', g.left.length, g.days.map(x => x.films.length).join()); A.ok(Date.now() - t < 15000); A.throws(() => W.week(days, keys.slice(0, 15), o)); });
