// Simulated speakers: when words start and when fingers land. Kept apart from lib/fuse.js and shaped differently on
// purpose (gamma lags, a habit per speaker, finger noise). Figures: research.md. All times in seconds.
import { START, dist } from '../lib/court.js';
export function rng(seed) { let a = seed >>> 0; return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const norm = (r) => Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(6.2832 * r());
function gamma(r, mean, sd) { const k = (mean / sd) ** 2, th = sd ** 2 / mean; let d = (k < 1 ? k + 1 : k) - 1 / 3, c = 1 / Math.sqrt(9 * d); for (;;) { const x = norm(r), v = (1 + c * x) ** 3; if (v > 0 && Math.log(1 - r()) < 0.5 * x * x + d - d * v + d * Math.log(v)) return d * v * th * (k < 1 ? Math.pow(1 - r(), 1 / k) : 1); } }
export const TYPES = {
  first: (r) => -Math.min(4, gamma(r, 1.1, 0.8)),   // touch, then say it (Oviatt 1997)
  together: (r) => -0.135 + 0.145 * norm(r),        // at once (derived from Oviatt 1997)
  after: (r) => gamma(r, 0.7, 0.5),                 // say it, then touch (no published lag: a guess)
};
export const MIX = { first: 0.55, together: 0.3, after: 0.15 };
export function wordTimes(words, r) {
  const rate = 0.8 + 0.5 * r(); let t = 0.4 + r(); return words.map((w, i) => { const s = t; t += (0.09 + 0.045 * w.length) * rate * (0.85 + 0.3 * r()); if (r() < 0.14) t += 0.2 + 0.5 * r(); return s; });
}
export function simulate(d, seed, c = {}) {
  const r = rng(seed), o = { sttSd: 0.1, sttBias: 0, finger: 0.7, extra: 0.05, miss: 0, offPattern: 0.07, habit: 0.5, shift: 0, ...c };
  const type = o.type ?? (() => { let u = r(); for (const [k, p] of Object.entries(o.mix ?? MIX)) { if ((u -= p) < 0) return k; } return 'first'; })();
  const T = wordTimes(d.words, r), bias = TYPES[type](r), touches = [];
  const jit = (p) => [p[0] + o.finger * norm(r), p[1] + o.finger * norm(r)], at = (x) => (typeof x === 'string' ? START[x] : x);
  let prev = -9;
  const sched = [];
  d.refs.forEach((f, i) => { if (!f.tap) return; if (o.miss && r() < o.miss) return; let ty = type; if (r() < o.offPattern) ty = ['first', 'together', 'after'][Math.floor(3 * r())];
    const own = TYPES[ty](r), lag = (ty === type ? o.habit * bias + (1 - o.habit) * own : own) + o.shift; sched.push({ t: T[f.w] + lag, f, i }); });
  for (const s of sched) { // one finger, touches in the order spoken, a fifth of a second apart at least
    const t = Math.max(s.t, prev + 0.2), g = s.f.tap; prev = t;
    if (g.type === 'drag') { const a = jit(at(g.from)), b = jit(at(g.to)), len = 0.3 + 0.02 * dist(a, b); touches.push({ type: 'drag', t, t2: t + len, from: a, to: b, ref: s.i }); prev = t + len; }
    else touches.push({ type: g.type, t, xy: jit(at(g.target ?? g.xy)), ref: s.i });
  }
  const end = T.at(-1) + 0.5;
  for (const x of d.extra_taps ?? []) touches.push({ type: 'tap', t: T[x.near_w] + 0.3 * norm(r), xy: jit(x.xy), ref: -1 });
  if (r() < o.extra) touches.push({ type: 'tap', t: T[0] + r() * (end - T[0]), xy: [50 * r(), 40 * r()], ref: -1 });
  touches.sort((a, b) => a.t - b.t);
  const heard = T.map((t) => t + o.sttBias + o.sttSd * norm(r));
  if (o.mono) for (let i = 1; i < heard.length; i++) heard[i] = Math.max(heard[i], heard[i - 1] + 0.04); // recognisers never go back in time
  return { type, times: T, heard, touches };
}
