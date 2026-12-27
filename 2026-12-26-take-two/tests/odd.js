// node tests/odd.js : takes that are strange but possible. Nothing may throw, no number may be NaN, nothing may point outside a take.
const TT = require('../src/engine.js'), { read } = require('../eval/wav.js'), SR = TT.SR;
const x = read('/tmp/t/r1/000.wav'), y = read('/tmp/t/r1/001.wav'), z = read('/tmp/t/r1/010.wav'), N = n => new Float32Array(n), noise = n => N(n).map(() => (Math.random() - .5) * .01);
const cat = (...a) => { const o = N(a.reduce((s, v) => s + v.length, 0)); let p = 0; for (const v of a) { o.set(v, p); p += v.length; } return o; }, s = (v, a, b) => v.slice(a * SR, b * SR), scale = (v, g) => v.map(k => k * g);
const cases = {
  'empty': [N(0), x], 'one sample': [N(1), x], '0.3 s': [s(x, 5, 5.3), x], '2 s': [s(x, 5, 7), x], '8 s of the middle': [s(x, 20, 28), y], 'two short ones': [s(x, 0, 4), s(y, 0, 4)],
  'the same file twice': [x, x], 'the same file three times': [x, x, x], 'silence': [N(20 * SR), x], 'all silence': [N(9 * SR), N(9 * SR)], 'hiss': [noise(30 * SR), x], 'all hiss': [noise(20 * SR), noise(20 * SR)],
  'one constant tone': [N(20 * SR).map((_, i) => .3 * Math.sin(i * .25)), x], 'clicks only': [N(20 * SR).map((_, i) => i % 5000 ? 0 : .9), x], 'very quiet': [scale(x, .0005), y], 'clipped': [scale(x, 40).map(v => Math.max(-1, Math.min(1, v))), y],
  '40 s of nothing first': [cat(noise(40 * SR), x), y], '40 s of nothing after': [cat(x, noise(40 * SR)), y], 'the song twice in one take': [cat(x, x), y], 'another song after it': [cat(x, z), y], 'DC': [x.map(v => v + .4), y], 'one take': [x], 'none': [], 'ten takes': [x, y, x, y, s(x, 0, 30), y, x, y, x, y], 'NaN in it': [(() => { const v = x.slice(); v[1000] = NaN; return v; })(), y], 'half speed': [N(2 * x.length).map((_, i) => x[i >> 1]), y],
};
let bad = 0; const walk = (v, p, out) => { if (typeof v === 'number') { if (!isFinite(v)) out.push(p); } else if (v && typeof v === 'object') for (const k of Object.keys(v)) { if (out.length < 5) walk(v[k], p + '.' + k, out); } return out; };
for (const [n, T] of Object.entries(cases)) { const t0 = Date.now(); let why = '', got = ''; try { const F = T.map(v => TT.features(v)), G = F.length ? TT.songs(F) : [], S = F.length ? TT.summary(F) : { spots: [] }, w = walk({ spots: S.spots, span: S.span, maps: S.maps }, '', []);
    if (w.length) why = 'not a number at ' + w.join(); for (const p of S.spots) for (const e of p.items) if (e.at < -.1 || (e.end ?? e.at) > F[e.take].dur + .5) why ||= `outside the take: ${e.kind} ${e.at} to ${e.end} of ${F[e.take].dur}`; for (const v of T) if (v.length > 2000) { const o = TT.slower(v.subarray(0, 60000), SR, .6); if (o.some(q => !isFinite(q)) && n !== 'NaN in it') why ||= 'slower gives NaN'; }
    got = `groups ${JSON.stringify(G)} ${S.different ? 'different' : ''} spots ${S.spots.filter(p => !p.doubt && !p.shared).length}+${S.spots.filter(p => p.doubt || p.shared).length} ${S.spots.slice(0, 6).map(p => p.items.map(e => e.kind[0] + e.at.toFixed(0)).join('/')).join(' ')}`; } catch (e) { why = e.stack.split('\n').slice(0, 3).join(' '); }
  if (why) bad++; console.log(why ? 'BAD ' : 'ok  ', n.padEnd(28), got, why, Date.now() - t0 + ' ms'); }
process.exit(bad ? 1 : 0);
