// node tests/parity.js expected.json : page/core.js against lib/policy.py on every turn (tests/parity_expected.py writes the file)
const { play } = require('../page/core.js'), fs = require('fs'), T = JSON.parse(fs.readFileSync('page/turns.json')), E = JSON.parse(fs.readFileSync(process.argv[2]));
let bad = 0, n = 0;
for (const c of E) { const set = { ...c.set, slow: new Set(c.set.slow || []) };
  T.forEach((t, i) => { const r = play(t, set, c.L), e = c.r[i]; n++; if (r.cut !== e[0] || r.wasted !== e[1] || Math.abs(r.delay - e[2]) > 0.004) { bad++; if (bad < 6) console.log(i, set, r.cut, r.wasted, r.delay, e); } }); }
console.log(`${n} replays, ${bad} differ`); process.exit(bad > n * 0.0005 ? 1 : 0);
