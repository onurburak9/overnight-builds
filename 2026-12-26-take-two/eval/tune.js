// node eval/tune.js 'JSON list' DIR... : comparison scores for many option sets, features made once. One child process per DIR.
const TT = require('../src/engine.js'), { read } = require('./wav.js'), fs = require('fs'), { spawn } = require('child_process'), L = JSON.parse(process.argv[2]), dirs = process.argv.slice(3);
if (!process.env.ONE) {
  const T = L.map(() => ({})), q = [...dirs]; let live = 0; const add = (a, b) => { for (const k in b) a[k] = (a[k] || 0) + b[k]; };
  const next = () => { if (!q.length) { if (!live) L.forEach((o, i) => { const t = T[i], m = t.mins / 3; console.log(JSON.stringify(o).padEnd(34), `holds ${t.h}/${t.H} restarts ${t.r}/${t.R} marked ${t.m}/${t.R}, short ${t.s}/${t.S}, slow-down ok ${t.c}/${t.C}, false per 3 min: longer ${(t.fl / m).toFixed(2)} restart ${(t.fr / m).toFixed(2)} skip ${(t.fs / m).toFixed(2)}`); }); return; }
    live++; const c = spawn('node', [__filename, process.argv[2], q.shift()], { env: { ...process.env, ONE: 1 } }); let s = ''; c.stdout.on('data', d => s += d); c.stderr.pipe(process.stderr); c.on('close', () => { JSON.parse(s).forEach((t, i) => add(T[i], t)); live--; next(); }); };
  for (let i = 0; i < 4; i++) next();
} else {
  Object.assign(TT.OPT, L.length < 2 && L[0]); const base = { ...TT.OPT }, dir = dirs[0], R = JSON.parse(fs.readFileSync(dir + '/truth.json')).map(r => ({ r, F: r.takes.map((_, k) => TT.features(read(`${dir}/${String(r.id).padStart(2, '0')}${k}.wav`))) }));
  console.log(JSON.stringify(L.map(o => { Object.assign(TT.OPT, base, o); const t = { h: 0, H: 0, r: 0, R: 0, m: 0, s: 0, S: 0, c: 0, C: 0, fl: 0, fr: 0, fs: 0, mins: 0 };
    for (const { r, F } of R) { F.forEach(f => t.mins += f.dur / 60); let com = true;
      for (const [a, b] of [[0, 1], [0, 2], [1, 2]].filter(p => p[1] < F.length)) { const ev = TT.compare(F[a], F[b], o).ev; for (const [k, z, me] of [[a, b, 0], [b, a, 1]]) { const l = ev.filter(e => e.take === me), E = r.takes[k].events;
        const near = (x, e) => Math.abs(x.at - e.at) < 1 || (x.kind === 'longer' && x.end - x.at < 8 && x.at - 1 < e.at && x.end + 1 > e.at) || Math.abs(x.at - (e.resume || 1e9)) < 1;
        for (const e of E) { if (r.takes[z].events.some(y => Math.abs(y.beat - e.beat) < 4)) continue; const n = l.filter(x => near(x, e)); if (e.kind === 'break') { t.H++; t.h += n.some(x => x.kind === 'longer'); } else if (e.back < 1.5) { t.S++; t.s += !!n.length; } else { t.R++; t.r += n.some(x => x.kind === 'restart'); t.m += !!n.length; } }
        for (const x of l) if (!E.some(e => x.at > e.at - 1.5 && x.at < e.at + (e.len || e.back + e.pause) + 1.5)) t['f' + { longer: 'l', restart: 'r', skip: 's' }[x.kind]] += .5;
        if (r.common) { const m = r.takes[k].marks.find(x => x[0] === r.common[0]); if (m && l.some(e => e.kind === 'longer' && Math.abs(e.at - m[1]) < 1.5 && !E.some(q => Math.abs(q.at - e.at) < 3))) com = false; } } }
      if (r.common) { t.C++; t.c += com; } } return t; })));
}
