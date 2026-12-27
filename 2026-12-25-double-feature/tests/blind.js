// Scores paste.js on listings written by someone who hadn't seen it. node tests/blind.js [-v] [answers.json: a model's answers, run through the page's checks instead]
const HALF = process.argv.includes('-tune') ? 0 : process.argv.includes('-held') ? 1 : null; const { Paste: P } = require('../src/paste.js'), { Engine: E } = require('../src/engine.js'), B = JSON.parse(require('fs').readFileSync(__dirname + '/' + (process.argv.includes('-2') ? 'blind2' : 'blind') + '.json')), v = process.argv.includes('-v'), A = process.argv.slice(2).find(x => x.endsWith('.json')), ANS = A && JSON.parse(require('fs').readFileSync(A));
let N = 0, hit = 0, extra = 0, tm = 0, run = 0, sold = 0;
for (const [i, b] of B.entries()) { if (HALF !== null && i % 2 !== HALF) continue;
  const got = (ANS ? P.checked(ANS[i], b.text, { cinema: 'metrograph' }) : P.parse(b.text, { date: b.date, cinema: 'metrograph' })).shows, k = s => [E.film(s), s.d, s.t].join('|'), G = new Map(got.map(s => [k(s), s])), T = new Set(got.map(s => s.d + s.t));
  let h = 0; for (const e of b.expect) { const g = G.get(k(e)); if (T.has(e.d + e.t)) tm++; if (g) { h++; if ((g.runtime ?? null) === e.runtime) run++; if (g.soldOut === e.soldOut) sold++; } }
  const X = new Set(b.expect.map(k)), x = got.filter(s => !X.has(k(s))); N += b.expect.length; hit += h; extra += x.length;
  if (v) { console.log(`${h}/${b.expect.length} +${x.length} ${b.name}`); if (h < b.expect.length || x.length) console.log('   want', b.expect.filter(e => !G.has(k(e))).slice(0, 2).map(k), '\n   got ', x.slice(0, 2).map(k)); }
}
console.log(`${hit}/${N} screenings right (${Math.round(hit / N * 100)}%), ${tm} with the right day and time, ${extra} wrong extras; of the right ones ${run} running times and ${sold} sold-out marks right`);
