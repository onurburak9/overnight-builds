// node eval/event_score.js DIR...: planted breaks and restarts, one take alone and against the other takes.
const TT = require('../src/engine.js'), { read } = require('./wav.js'), fs = require('fs');
const OPTS = JSON.parse(process.env.TTO || '{}');
Object.assign(TT.OPT, OPTS);
const S = {}, add = (k, ok, tot = 1) => { const s = S[k] ||= [0, 0]; s[0] += ok; s[1] += tot; }, V = process.argv.includes('-v'); let same = 0, mins = 0, fp = { gap: 0, replay: 0, longer: 0, restart: 0, skip: 0 };
for (const dir of process.argv.slice(2).filter(x => x !== '-v')) for (const r of JSON.parse(fs.readFileSync(dir + '/truth.json'))) {
  const id = String(r.id).padStart(2, '0'), F = [0, 1, 2].map(k => TT.features(read(`${dir}/${id}${k}.wav`)));
  const P = {}; for (const [a, b] of [[0, 1], [0, 2], [1, 2]]) P[a + '' + b] = TT.compare(F[a], F[b], OPTS).ev;
  r.takes.forEach((t, k) => {
    mins += F[k].dur / 60; const g = TT.odd1(F[k]), rp = TT.replays(F[k]), hit = (l, e) => l.some(x => Math.abs((x.at) - e.at) < 1 || (x.kind === 'longer' && x.end - x.at < 8 && x.at - 1 < e.at && x.end + 1 > e.at) || Math.abs(x.at - (e.resume || 1e9)) < 1 || (x.resume && Math.abs(x.resume - (e.resume || e.at + (e.len || 0))) < 1));
    // where both takes have an event at the same beat, comparing them can't show it: left out, and counted
    const names = Object.keys(P).filter(n => n.includes(k)), clash = (e, i) => { const o = r.takes[+names[i].replace(String(k), '')], c = e.beat !== undefined && o.events.some(z => Math.abs(z.beat - e.beat) < 4); if (c) same++; return c; };
    const pair = Object.entries(P).filter(([n]) => n.includes(k)).map(([n, l]) => l.filter(e => e.take === +(n[1] == k)));
    const lab = [];
    for (const e of t.events) {
      if (e.kind === 'break') { add(e.ringing ? 'break ringing, alone' : 'break damped, alone', hit(g, e)); for (const [i, l] of pair.entries()) if (!clash(e, i)) add('break, against another take', hit(l.filter(x => x.kind === 'longer'), e)); lab.push('B' + e.at.toFixed(1) + '/' + e.len.toFixed(1)); }
      else { const z = e.back < 1.5 ? ' <1.5 s' : ''; add('restart, alone' + z, hit(rp, e)); for (const [i, l] of pair.entries()) if (!clash(e, i)) add('restart, against another take' + z, hit(l.filter(x => x.kind === 'restart'), e)); for (const [i, l] of pair.entries()) if (!clash(e, i)) add('restart, marked in some way' + z, hit(l, e)); lab.push('R' + e.at.toFixed(1) + '/' + e.back.toFixed(1)); }
    }
    const no = x => !t.events.some(e => x.at > e.at - 1.5 && x.at < e.at + (e.len || e.back + e.pause) + 1.5);
    const f1 = g.filter(no), f2 = rp.filter(no); fp.gap += f1.length; fp.replay += f2.length; for (const l of pair) for (const x of l.filter(no)) fp[x.kind] += .5;
    if (V) console.log(id + k, lab.join(' '), '| gaps', g.map(x => x.at.toFixed(1) + '/' + x.len.toFixed(1)).join(' '), '| rep', rp.map(x => x.at.toFixed(1) + '/' + x.back.toFixed(1) + '/' + x.score.toFixed(2)).join(' '), '| pair', pair.map(l => l.map(x => x.kind[0] + x.at.toFixed(1) + '/' + (x.back || x.len).toFixed(1)).join(' ')).join(' ; '));
  });
  if (r.common) add('shared slow-down left alone', !Object.entries(P).some(([n, l]) => l.some(e => { const m = r.takes[+n[e.take]].marks.find(x => x[0] === r.common[0]); return m && Math.abs(e.at - m[1]) < 1.5 && e.kind === 'longer' && !r.takes[+n[e.take]].events.some(z => Math.abs(z.at - e.at) < 3); })));
}
for (const k of Object.keys(S).sort()) console.log(k.padEnd(44), S[k].join('/'), (100 * S[k][0] / S[k][1]).toFixed(0) + '%');
console.log('false per 3 min:', Object.entries(fp).map(([k, v]) => `${k} ${(v / mins * 3).toFixed(2)}`).join(', '), ` minutes ${mins.toFixed(0)}, same place in both takes, left out ${same}`);
