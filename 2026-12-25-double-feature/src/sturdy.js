// How many bills survive a bad night? node src/sturdy.js
const { Engine: E } = require('./engine.js'), fs = require('fs'), J = f => JSON.parse(fs.readFileSync(__dirname + '/../out/' + f)), F = J('films.json');
const plus = (o, tr, ex) => ({ ...o, trailers: Object.fromEntries(Object.entries(o.trailers).map(([k, v]) => [k, v + tr])), extra: ex });
const rows = {};
for (const d of [...new Set(F.shows.map(s => s.d))].sort()) {
  const day = J(`day-${d}.json`), L = F.shows.filter(s => s.d === d).map(s => ({ ...F.films[s.f], start: E.mins5(s.t), soldOut: s.x }));
  const C = E.chains(day, L, 2, { ...E.DEF, tightMove: 10, gapMax: 1e9 }), move = C.filter(c => c.films[0].cinema !== c.films[1].cinema);
  for (const [k, list] of [['same', C.filter(c => !move.includes(c))], ['move', move]]) for (const band of [[10, 15], [15, 20], [20, 30], [30, 999]]) {
    const R = rows[k + ' ' + band.join('-')] ??= { n: 0, 'trailers+10': 0, 'train+10': 0, both: 0 };
    for (const c of list.filter(c => c.links[0].slack >= band[0] && c.links[0].slack < band[1])) { R.n++;
      for (const [w, o] of [['trailers+10', plus(E.DEF, 10, 0)], ['train+10', plus(E.DEF, 0, 10)], ['both', plus(E.DEF, 10, 10)]]) if (E.link(day, c.films[0], c.films[1], o).slack >= 0) R[w]++; }
  }
}
console.table(rows);
