import fs from 'node:fs'; import { dist } from '../lib/court.js'; import { tag } from '../lib/tag.js'; import { fuse, baselines, carry } from '../lib/fuse.js'; import { resolve } from '../lib/resolve.js'; import { simulate } from './gen.js';
export const load = (f) => fs.readFileSync(new URL(f, import.meta.url), 'utf8').trim().split('\n').map(JSON.parse);
export const same = (k, a, b, tol = 3.5) => a != null && b != null && (typeof a === 'string' ? a === b : typeof b !== 'string' && dist(a, b) <= tol);
/** Gold slots: the right words and kinds, everything else from the tagger, so only the joining is tested. */
export function goldSlots(d) { const T = tag(d.words), by = new Map(T.map((s) => [s.w, s])); return d.refs.map((r) => { const s = by.get(r.w); return s ? { ...s, kinds: [r.kind] } : { w: r.w, word: d.words[r.w], kinds: [r.kind], form: 'dem' }; }); }
export const METHODS = {
  'last touch': (s, t) => baselines.last(s, t), 'nearest in time': (s, t) => baselines.nearest(s, t), 'k-th word, k-th touch': (s, t) => baselines.order(s, t),
  'order + type, no time': (s, t) => fuse(s, t, { useTime: false }).picks, 'order + time, no type': (s, t) => fuse(s, t, { useType: false }).picks, 'fusion': (s, t) => fuse(s, t).picks,
};
export function run(data, cond = {}, seeds = 20, methods = METHODS) {
  const res = {}; for (const m in methods) res[m] = { rows: [] };
  data.forEach((d, di) => { const base = goldSlots(d); for (let k = 0; k < seeds; k++) { const sim = simulate(d, 1000 * di + k + (cond.seed0 ?? 7), cond); const slots = base.map((s) => ({ ...s, t: sim.heard[s.w] }));
    const gone = new Set(d.refs.map((r, i) => i).filter((i) => d.refs[i].tap && !sim.touches.some((t) => t.ref === i)));
    for (const m in methods) { const pk = methods[m](slots, sim.touches), rs = resolve(slots, pk, d.ball, d.words); const per = d.refs.map((r, i) => ({ ok: same(r.kind, rs[i].value, r.means), touched: !!r.tap, dropped: !!r.dropped, gone: gone.has(i), p: pk[i].p, ask: pk[i].ask })); res[m].rows.push({ di, k, type: sim.type, per }); } } });
  return res;
}
export function summary(rows) { const all = rows.flatMap((r) => r.per.filter((p) => !p.dropped && !p.gone)), t = all.filter((p) => p.touched), u = all.filter((p) => !p.touched); const pc = (a) => a.length ? +(100 * a.filter((p) => p.ok).length / a.length).toFixed(1) : null;
  return { touched: pc(t), untouched: pc(u), all: pc(all), sentence: +(100 * rows.filter((r) => r.per.every((p) => p.ok || p.dropped)).length / rows.length).toFixed(1) }; }
if (process.argv[1]?.endsWith('/score.js')) { const f = process.argv[2] ?? 'dev'; const data = load(`./${f}.jsonl`); const show = (n, c) => { console.log('\n' + n); const r = run(data, c, +(process.argv[3] ?? 20)); for (const m in r) console.log(m.padEnd(26), JSON.stringify(summary(r[m].rows))); }; show('mix', {}); for (const type of ['first', 'together', 'after']) show(type, { type }); }
