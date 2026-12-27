// node eval/part.js SET... : the second take is only a part of the song (25 to 60% of it, from anywhere). Is it still known as the same song, put at the right
// place, and are its marks and the other take's right? Then the same part against another song: is it kept apart? ENGINE= another engine.js.
const TT = require(process.env.ENGINE || '../src/engine.js'), { read } = require('./wav.js'), fs = require('fs'), SR = TT.SR; let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
const N = { pairs: 0, same: 0, placed: 0, planted: 0, found: 0, right: 0, wrong: 0, out: 0, min: 0, others: 0, let: 0 }, near = (e, x) => e.at > x.at - 2.5 && e.at < (x.resume || x.at + (x.len || 0)) + 2.5;
for (const d of process.argv.slice(2)) { const R = JSON.parse(fs.readFileSync(d + '/truth.json')), X = R.map(r => [0, 1].map(k => read(`${d}/${String(r.id).padStart(2, '0')}${k}.wav`))), F = X.map(v => v.map(x => TT.features(x)));
  R.forEach((r, i) => { for (const share of [.25, .4, .6]) { const D = F[i][1].dur, L = share * D, t0 = rnd() * (D - L), P = TT.features(X[i][1].slice(t0 * SR, (t0 + L) * SR)), S = TT.summary([F[i][0], P]); N.pairs++; N.min += 2 * L / 60;
    const o = R.findIndex((_, j) => j !== i && j > i) < 0 ? 0 : i + 1; if (o !== i) { N.others++; if (!TT.summary([F[o][0], P]).different) N.let++; }
    if (S.different) continue; N.same++;
    const M = (t, m) => { let b = 0; for (const [s, u] of m) if (u <= t) b = s; return b; }, at = (s, m) => (m.find(x => x[0] >= s) || m[m.length - 1])[1], m0 = r.takes[0].marks, m1 = r.takes[1].marks, mid = t0 + L / 2;
    if (m1[0].length) { const u = at(M(mid, m1), m0), c = TT.compareAny(F[i][0], P).ab.map[Math.round(L / 2 / TT.dt)] * TT.dt; if (Math.abs(u - c) < 3) N.placed++; }
    const from = at(M(t0, m1), m0), to = at(M(t0 + L, m1), m0), E = S.spots.filter(s => !s.shared && !s.doubt).flatMap(s => s.items);
    for (const e of E) { const ok = e.take ? r.takes[1].events.some(x => near({ at: e.at + t0 }, x)) : r.takes[0].events.some(x => near(e, x)); ok ? N.right++ : N.wrong++; if (!e.take && (e.at < from - 4 || e.at > to + 4)) N.out++; }
    for (const [k, t] of r.takes.entries()) if (k < 2) for (const x of t.events) { const y = k ? x.at - t0 : x.at, a = k ? 3 : from + 3, b = k ? L - 3 : to - 3; if (y < a || y > b || x.back < 1.5) continue; N.planted++; if (E.some(e => e.take === k && near({ at: k ? e.at + t0 : e.at }, x))) N.found++; } } }); }
N.min = +N.min.toFixed(0); console.log(JSON.stringify(N));
