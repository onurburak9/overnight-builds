// Can the line-up cost tell another song apart? node eval/other_song.js
const TT = require('../src/engine.js'), { read } = require('./wav.js'); const same = [], diff = [], S = [];
for (const d of (process.argv[2] || 'b1,b2,b3,b4,tk1,tk2').split(',')) for (let i = 0; i < 6; i++) S.push([0, 1].map(k => TT.features(read(`/tmp/t/${d}/0${i}${k}.wav`))));
const c = (a, b) => Math.max(TT.align(a, b).cost, TT.align(b, a).cost);
S.forEach((s, i) => { same.push(c(s[0], s[1])); for (const j of [1, 2, 5]) diff.push(c(s[0], S[(i + j) % S.length][1])); });
const f = v => v.sort((a, b) => a - b).map(x => x.toFixed(2)); console.log('same', f(same).slice(-8).join(' '), ' different', f(diff).slice(0, 12).join(' '));
for (const t of [.38, .4, .41, .42, .43, .44]) console.log(t, 'same kept', same.filter(x => x <= t).length + '/' + same.length, 'other caught', diff.filter(x => x > t).length + '/' + diff.length);
