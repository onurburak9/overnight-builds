// Research only: does a tiny learned router beat the rules on unseen phrasing?
// Char 3-5-gram TF-IDF, cosine nearest neighbours (k=3) over labelled sets; intent and trait voted separately.
// node tools/ask_knn.mjs <train sets...> -- <test set>
import fs from 'node:fs'; import * as S from '../stats.js';
const a = process.argv.slice(2), cut = a.indexOf('--');
const load = fs2 => fs2.flatMap(f => JSON.parse(fs.readFileSync(f, 'utf8')));
const train = load(a.slice(0, cut)), test = load(a.slice(cut + 1));
const grams = s => { s = ` ${s.toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ')} `; const g = {}; for (let n = 3; n <= 5; n++) for (let i = 0; i + n <= s.length; i++) { const k = s.slice(i, i + n); g[k] = (g[k] || 0) + 1; } return g; };
const df = {}; train.forEach(([q]) => Object.keys(grams(q)).forEach(k => df[k] = (df[k] || 0) + 1));
const vec = q => { const g = grams(q), v = {}; let nn = 0; for (const k in g) { const w = (1 + Math.log(g[k])) * Math.log((1 + train.length) / (1 + (df[k] || 0))); v[k] = w; nn += w * w; } nn = Math.sqrt(nn) || 1; for (const k in v) v[k] /= nn; return v; };
const TV = train.map(([q, i, t]) => ({ v: vec(q), i, t }));
const cos = (x, y) => { let s = 0; for (const k in x) if (y[k]) s += x[k] * y[k]; return s; };
function knn(q, k = 3) {
  const v = vec(q), nb = TV.map(r => ({ r, s: cos(v, r.v) })).sort((x, y) => y.s - x.s).slice(0, k);
  const vote = f => { const c = {}; nb.forEach(n => c[n.r[f]] = (c[n.r[f]] || 0) + n.s); return Object.entries(c).sort((x, y) => y[1] - x[1])[0][0]; };
  const i = vote('i'); let t = ['week', 'nudge', 'unknown'].includes(i) ? null : vote('t'); if (t === 'null') t = null;
  return { intent: i, trait: t, sim: nb[0].s };
}
function score(name, f) {
  let ok = 0, safe = 0, wrong = 0;
  for (const [q, i, t] of test) { const p = f(q); if (p.intent === i && p.trait === t) ok++; else if (p.intent === 'unknown') safe++; else wrong++; }
  console.log(`${name.padEnd(28)} ${ok}/${test.length} right, ${safe} safe misses, ${wrong} wrong answers`);
}
score('rules (stats.parseAsk)', q => S.parseAsk(q));
score('kNN k=3', q => knn(q));
// hybrid: rules first; when rules say unknown, ask kNN, and take it only if it's close enough and not "unknown"
for (const th of [0.25, 0.35, 0.45]) score(`hybrid, kNN when rules unknown (sim>=${th})`, q => { const r = S.parseAsk(q); if (r.intent !== 'unknown') return r; const k = knn(q); return k.sim >= th ? k : r; });
// kNN trait for a rule intent: rules intent, kNN trait when rules found none
score('rules intent + kNN fill', q => { const r = S.parseAsk(q); if (r.intent !== 'unknown') return r; const k = knn(q); return k.intent === 'unknown' ? r : k; });
