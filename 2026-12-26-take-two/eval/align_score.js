// node eval/align_score.js DIR [json options]: error of B->A at every beat both takes hold.
const TT = require('../src/engine.js'), { read } = require('./wav.js'), fs = require('fs');
const dir = process.argv[2], opt = JSON.parse(process.argv[3] || '{}'), T = JSON.parse(fs.readFileSync(dir + '/truth.json'));
const q = (v, p) => { v = [...v].sort((a, b) => a - b); return v[Math.min(v.length - 1, Math.floor(p * v.length))]; };
let ok = 0, okL = 0; const t0 = Date.now();
for (const r of T) {
  const id = String(r.id).padStart(2, '0'), fa = TT.features(read(`${dir}/${id}a.wav`)), fb = TT.features(read(`${dir}/${id}b.wav`));
  const al = TT.align(fa, fb, opt), A = new Map(r.a), e = [], lin = [], near = [];
  const b0 = r.b[0][1], b1 = r.b[r.b.length - 1][1], a0 = A.get(r.b[0][0]), a1 = A.get(r.b[r.b.length - 1][0]);
  for (const [k, t] of r.b) { if (!A.has(k)) continue; const p = al.map[Math.min(fb.n - 1, Math.round(t / TT.dt))] * TT.dt, d = Math.abs(p - A.get(k));
    if (r.edits.some(([, x]) => Math.abs(x - t) < 5)) near.push(d); else { e.push(d); lin.push(Math.abs(a0 + (t - b0) / (b1 - b0) * (a1 - a0) - A.get(k))); } }
  const pass = q(e, .5) < .06 && q(e, .95) < .3; ok += pass; okL += q(lin, .5) < .06 && q(lin, .95) < .3;
  console.log(id, r.piece.padEnd(30), 'med', q(e, .5).toFixed(3), 'p95', q(e, .95).toFixed(3), near.length ? 'near-edit med ' + q(near, .5).toFixed(3) + ' p95 ' + q(near, .95).toFixed(3) : '', pass ? 'ok' : 'MISS', 'cost', al.cost.toFixed(2), 'jumps', al.jumps.map(j => `${j.at.toFixed(1)}:${j.from.toFixed(1)}>${j.to.toFixed(1)}`).join(' '), r.edits.map(x => x[0] + '@' + x[1].toFixed(1) + '/' + x[2].toFixed(1)).join(' '));
}
console.log(`pass ${ok}/${T.length}, linear stretch ${okL}/${T.length}, ${((Date.now() - t0) / 1000).toFixed(1)} s`);
