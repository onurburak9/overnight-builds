// node eval/again.js SET... : at each "goes back" mark, is what is played again more like the same take's own first go than like the other take? One JSON line per mark.
const TT = require('../src/engine.js'), { read } = require('./wav.js'), fs = require('fs'), DT = TT.DT;
// best likeness of two stretches, letting them drift by up to 0.4 s; k 0 to 12 what rings, 12 to 24 what is struck
const like = (P, i, Q, j, L) => { let D = new Float32Array(9), n = 0; for (let t = 0; t < L; t++) { const E = new Float32Array(9), w = P.act[Math.min(P.m - 1, i + t)] || 0; n += w; for (let b = 0; b < 9; b++) { const m = Math.max(D[b], (D[b - 1] ?? -9) - .1, (D[b + 1] ?? -9) - .1), u = j + t + b - 4; let s = 0; if (u >= 0 && u < Q.m && i + t < P.m) for (let k = 0; k < 24; k++) s += P.V[(i + t) * 24 + k] * Q.V[u * 24 + k]; E[b] = m + w * s / 2; } D = E; } return n > 3 ? Math.max(...D) / n : 0; };
for (const d of process.argv.slice(2)) { const truth = JSON.parse(fs.readFileSync(d + '/truth.json')); for (const r of truth) { const K = r.takes.length, F = r.takes.map((_, k) => TT.features(read(`${d}/${String(r.id).padStart(2, '0')}${k}.wav`)));
  for (let a = 0; a < K; a++) for (let b = a + 1; b < K; b++) { const c = TT.compare(F[a], F[b]); for (const e of c.ev.filter(e => e.kind === 'restart')) {
    const k = e.take ? b : a, o = e.take ? a : b, me = F[k].co, ot = F[o].co, n = t => Math.round(t / DT), L = Math.max(10, Math.min(30, n(e.back))), A = n(e.at);
    const near = x => e.at > x.at - 2.5 && e.at < (x.resume || x.at + (x.len || 0)) + 2.5, right = r.takes[k].events.some(near);
    console.log(JSON.stringify({ d: d.split('/').pop(), id: r.id, k, at: +e.at.toFixed(1), back: +e.back.toFixed(1), ok: +right, maybe: +!!e.maybe,
      self: like(me, A, me, n(e.at - e.back), L), oth: like(me, A, ot, n(e.other), L), on: like(me, A, ot, n(e.reached), L), first: like(me, n(e.at - e.back), ot, n(e.other), L), typ: 1 - (e.take ? c.ab.cost : c.ba.cost) })); } } } }
