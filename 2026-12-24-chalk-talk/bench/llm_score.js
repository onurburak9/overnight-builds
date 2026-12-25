// Compare a model's answers with the fusion on the very same simulated speaker per sentence, resampled by sentence.
import fs from 'node:fs'; import { load, goldSlots, same, METHODS, summary } from './score.js'; import { resolve } from '../lib/resolve.js'; import { fuse } from '../lib/fuse.js'; import { simulate, rng } from './gen.js';
const [f = 'heldout', seed0 = '7', ...outs] = process.argv.slice(2); const cond = JSON.parse(process.env.COND ?? '{}'); const data = load(`./${f}.jsonl`); const rows = {};
const put = (m, r) => (rows[m] ??= []).push(r);
const files = Object.fromEntries((outs.length ? outs : ['timed', 'order']).map((o) => [o, new Map(fs.readFileSync(new URL(`./llm/out_${o}.jsonl`, import.meta.url), 'utf8').trim().split('\n').map(JSON.parse).map((x) => [x.id, x.r]))]));
data.forEach((d, di) => { const sim = simulate(d, 1000 * di + +seed0, cond), sl = goldSlots(d).map((s) => ({ ...s, t: sim.heard[s.w] }));
  const gone = (i) => d.refs[i].tap && !sim.touches.some((t) => t.ref === i);
  const mk = (val) => ({ di, per: d.refs.map((r, i) => { const [v, p] = val(r, i); return { ok: same(r.kind, v, r.means), touched: !!r.tap, dropped: !!r.dropped || gone(i), gone: gone(i), p }; }) });
  for (const m in METHODS) { const pk = METHODS[m](sl, sim.touches), rs = resolve(sl, pk, d.ball, d.words); put(m, mk((r, i) => [rs[i].value, pk[i].p])); }
  const llm = {}; for (const o in files) { const a = files[o].get(d.id) ?? {}; llm[o] = a; put('model: ' + o, mk((r) => a[r.w] ?? [null, 0])); }
  const L = llm.timed ?? llm.hard_timed; if (L) { const pk = fuse(sl, sim.touches).picks; // hybrid: fusion decides what was touched, the model what a touchless word refers back to
    put('fusion joins, model reads', mk((r, i) => (pk[i].touch != null ? [pk[i].value, pk[i].p] : L[r.w] ?? [null, 0]))); } });
const score = (rs) => rs.every((r) => r.ok || r.dropped);
for (const m in rows) { const s = summary(rows[m]), all = rows[m].flatMap((r) => r.per.filter((p) => !p.dropped)), wrong = all.filter((p) => !p.ok); const lo = all.filter((p) => p.p < 0.6); const g = rows[m].flatMap((r) => r.per.filter((p) => p.gone));
  console.log(m.padEnd(26), JSON.stringify(s), 'asked<.6:', lo.length, 'of', all.length, 'wrong unasked', wrong.filter((p) => p.p >= 0.6).length, 'lost touch, asked:', g.filter((p) => p.p < 0.6).length, 'of', g.length); }
const R = rng(1), N = data.length; for (const m in rows) { if (m === 'fusion') continue; const a = rows.fusion.map((r) => +score(r.per)), b = rows[m].map((r) => +score(r.per)); const ds = []; for (let k = 0; k < 4000; k++) { let x = 0; for (let i = 0; i < N; i++) { const j = Math.floor(R() * N); x += a[j] - b[j]; } ds.push(100 * x / N); } ds.sort((p, q) => p - q); console.log('fusion minus', m.padEnd(26), (100 * (a.reduce((p, q) => p + q, 0) - b.reduce((p, q) => p + q, 0)) / N).toFixed(1), 'pts, 95%', ds[100].toFixed(1), 'to', ds[3900].toFixed(1)); }
if (process.env.SHOW) data.forEach((d, di) => { for (const m of ['fusion', 'model: timed', 'model: hard_timed', 'model: hard_order'].filter((m) => rows[m])) rows[m][di].per.forEach((p, i) => { if (!p.ok && !p.dropped) console.log(m, d.id, d.words.join(' '), '|', d.words[d.refs[i].w] + '@' + d.refs[i].w, 'want', d.refs[i].means, p.touched ? 'T' : '-'); }); });
