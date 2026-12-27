// Prints every pair and triple the page's engine would allow, per date, for check_chains.py
const { Engine: E } = require('../src/engine.js'), fs = require('fs');
const root = __dirname + '/../out/', F = JSON.parse(fs.readFileSync(root + 'films.json'));
const o = { ...E.DEF, allowTight: true, gapMax: 1e9 }, out = {};
for (const d of [...new Set(F.shows.map(s => s.d))].sort()) {
  const day = JSON.parse(fs.readFileSync(root + `day-${d}.json`));
  const L = F.shows.map((s, i) => ({ ...F.films[s.f], start: E.mins(s.t), talk: s.talk, soldOut: s.x, format: s.fmt, d: s.d, i })).filter(s => s.d === d);
  out[d] = {}; for (const n of [2, 3]) out[d][n] = E.chains(day, L, n, o).map(c => c.films.map(f => f.i).join(','));
}
fs.writeFileSync('/tmp/chains.json', JSON.stringify(out));
