// node --test tests/ : made-up plucks, so no audio files are needed.
const test = require('node:test'), assert = require('node:assert'), TT = require('../src/engine.js'), SR = TT.SR;
let seed = 1; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
const TUNE = Array.from({ length: 90 }, () => [48, 50, 52, 53, 55, 57, 59, 60, 62, 64, 65, 67, 69, 71, 72][Math.floor(rnd() * 15)]);
function play(list) {                                      // list of [time, pitch]
  const y = new Float32Array(Math.ceil((list[list.length - 1][0] + 2) * SR));
  for (const [t, p] of list) { const f = 440 * 2 ** ((p - 69) / 12), o = Math.round(t * SR); for (let i = 0; i < 1.4 * SR && o + i < y.length; i++) { const e = Math.exp(-i / SR * 3) * .3; y[o + i] += e * (Math.sin(2 * Math.PI * f * i / SR) + .5 * Math.sin(4 * Math.PI * f * i / SR) + .25 * Math.sin(6 * Math.PI * f * i / SR)); } }
  for (let i = 0; i < y.length; i++) y[i] += (rnd() - .5) * .004; return y;
}
const take = (ed = {}, step = .4) => { const L = []; let t = .5; TUNE.forEach((p, i) => { if (ed.hold === i) t += ed.len; L.push([t, p]); t += step * (ed.slow && Math.abs(i - ed.slow) < 4 ? 1.8 : 1); if (ed.back === i) { t += .4; for (let k = i - ed.n + 1; k <= i; k++) { L.push([t, TUNE[k]]); t += step; } } }); return L; };
const F = (...a) => TT.features(play(take(...a)));
test('lines up two takes at different speeds within 60 ms', () => {
  const A = take({}, .4), B = take({}, .46), al = TT.align(TT.features(play(A)), TT.features(play(B)));
  const e = B.map(([t], i) => Math.abs(al.map[Math.round(t / TT.dt)] * TT.dt - A[i][0])).sort((a, b) => a - b); assert.ok(e[80] < .06, String(e[80])); assert.strictEqual(al.jumps.filter(j => j.at < 40).length, 0);
});
test('a hold is found in the take that has it, and only there', () => {
  const c = TT.compare(F(), F({ hold: 40, len: 1.5 })).ev; assert.strictEqual(c.length, 1); assert.strictEqual(c[0].kind, 'longer'); assert.strictEqual(c[0].take, 1); assert.ok(Math.abs(c[0].len - 1.5) < .3);
});
test('going back is found, with how far', () => {
  const c = TT.compare(F({ back: 50, n: 9 }), F()).ev; assert.strictEqual(c.length, 1); assert.strictEqual(c[0].kind, 'restart'); assert.strictEqual(c[0].take, 0); assert.ok(Math.abs(c[0].back - 3.6) < .9, String(c[0].back));
});
test('a slow-down in both takes is left alone, a steady faster pace too', () => { assert.deepStrictEqual(TT.compare(F({ slow: 30 }), F({ slow: 30 }, .44)).ev, []); });
test('one take alone: a hold is a gap', () => { const g = TT.gaps(F({ hold: 40, len: 1.5 })); assert.strictEqual(g.length, 1); assert.ok(Math.abs(g[0].len - 1.5) < .3); });
test('summary: the place shared by two of three takes comes first', () => {
  const s = TT.summary([F({ hold: 40, len: 1.2 }), F({ hold: 40, len: 1.6, back: 70, n: 6 }), F({ hold: 20, len: 1 })]); assert.deepStrictEqual(s.spots[0].takes, [0, 1]); assert.deepStrictEqual(s.odd, []); assert.ok(s.spots.some(x => x.items[0].kind === 'restart'));
});
test('slower keeps pitch and lasts longer', () => {
  const x = Float32Array.from({ length: SR * 2 }, (_, i) => Math.sin(2 * Math.PI * 220 * i / SR)), y = TT.slower(x, SR, .7); assert.ok(Math.abs(y.length / x.length - 1 / .7) < .01);
  let c = 0; const a = SR >> 1, b = SR * 2; for (let i = a; i < b; i++) if (y[i - 1] < 0 && y[i] >= 0) c++; assert.ok(Math.abs(1200 * Math.log2(c / ((b - a) / SR) / 220)) < 10);
});
test('a take played two semitones higher still lines up, and its hold is found', () => {
  const up = L => L.map(([t, p]) => [t, p + 2]), s = TT.summary([F(), TT.features(play(up(take({ hold: 40, len: 1.5 }))))]); assert.ok(!s.different); assert.strictEqual(Math.abs(s.pitch[1 - s.ref]), 2); assert.strictEqual(s.spots.length, 1); assert.deepStrictEqual(s.spots[0].takes, [1]);
});
test('two songs in one pile come apart, and one pair of takes stays together', () => {
  const T2 = TUNE.slice().reverse().map(p => p + 1), other = s => TT.features(play(T2.map((p, i) => [.5 + i * s, p]))), g = TT.songs([F(), other(.4), F({ hold: 40, len: 1.5 }), other(.44)]); assert.deepStrictEqual(g.sort((a, b) => a[0] - b[0]), [[0, 2], [1, 3]]);
});
test('going back at the same bar in two of three takes is a sure mark in both', () => {
  const s = TT.summary([F({ back: 50, n: 9 }), F({ back: 51, n: 7 }), F()]), x = s.spots.find(s => s.takes.length === 2); assert.ok(x && !x.doubt && x.items.every(e => e.kind === 'restart'), JSON.stringify(s.spots));
});
test('a wait every take has is said apart, not hidden', () => {
  const s = TT.summary([F({ hold: 40, len: 1.5 }), F({ hold: 40, len: 1.5 }, .43)]); assert.strictEqual(s.spots.length, 1); assert.ok(s.spots[0].shared); assert.deepStrictEqual(s.spots[0].takes, [0, 1]);
});

test('slowed down, a pick is heard once and in its place', () => {
  const sr = 44100, at = [.5, .8, 1.1, 1.4, 1.7, 2, 2.3], x = new Float32Array(3 * sr); let s = 1; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647 - .5;
  at.forEach((t, k) => { const o = Math.round(t * sr), f = [110, 147, 196, 247][k % 4]; for (let i = 0; o + i < x.length; i++) { const u = i / sr; x[o + i] += .3 * Math.exp(-u * 4) * Math.sin(2 * Math.PI * f * u) + (u < .004 ? .5 * rnd() : 0); } });
  for (const rate of [.5, .75]) {
    const y = TT.slower(x, sr, rate), e = (a, b) => { let v = 0; for (let i = Math.round(a * sr); i < b * sr; i++) v += (y[i] - 2 * y[i - 1] + y[i - 2]) ** 2; return v; };
    for (const t of at.slice(0, -1)) { const all = e(t / rate - .1, t / rate + .1); let best = 0, w = 0; for (let d = -.03; d < .03; d += .0005) { const v = e(t / rate + d, t / rate + d + .006); if (v > best) { best = v; w = d; } } assert.ok(best / all > .95, `${rate} ${t}: ${best / all}`); assert.ok(Math.abs(w) < .016, `${rate} ${t}: ${w} s off`); }
  }
});
