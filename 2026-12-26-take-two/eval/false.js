// node eval/false.js DIR... : every mark that no planted event explains, and every hold not found, per pair.
const TT = require('../src/engine.js'), { read } = require('./wav.js'), fs = require('fs');
for (const d of process.argv.slice(2)) for (const r of JSON.parse(fs.readFileSync(d + '/truth.json'))) { const F = r.takes.map((_, k) => TT.features(read(`${d}/${String(r.id).padStart(2, '0')}${k}.wav`)));
  for (const [a, b] of [[0, 1], [0, 2], [1, 2]]) if (F[b]) { const c = TT.compareAny(F[a], F[b]), o = []; for (const x of c.ev) { const E = r.takes[x.take ? b : a].events; if (!E.some(e => x.at > e.at - 1.5 && x.at < e.at + (e.len || e.back + e.pause) + 1.5)) o.push(`${x.kind[0]}${x.take ? b : a}@${x.at.toFixed(1)}/${(x.len || x.back).toFixed(1)}`); }
    for (const [k, me] of [[a, 0], [b, 1]]) for (const e of r.takes[k].events) if (e.kind === 'break' && !c.ev.some(x => x.take === me && x.kind === 'longer' && x.at - 1 < e.at && x.end + 1 > e.at)) o.push(`MISSED${k}@${e.at.toFixed(1)}/${e.len.toFixed(1)}${e.ringing ? 'r' : ''}`);
    console.log(d.slice(-2), r.piece.slice(0, 44).padEnd(44), `${a}-${b} fit ${c.fit.toFixed(3)}`, o.join(' ')); } }
