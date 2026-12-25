// Join spoken references to touches. Sum over every order-preserving pairing of words and touches, and over how early
// or late this speaker touches, so each pairing gets a probability instead of a guess.
import { START, hits, dist } from './court.js';

export const DEFAULTS = {
  sigma: 0.45,          // spread of (touch - word start) around the speaker's own lag, seconds
  heavy: 0.06,          // share of touches that ignore the speaker's habit
  stray: 0.05,          // chance a touch belongs to no word
  tau: 0.6,             // below this probability: ask
  prior: [              // how early/late people touch, seconds (negative = touch first). See research.md
    { p: 0.45, m: -1.1, s: 0.8 }, { p: 0.4, m: -0.1, s: 0.25 }, { p: 0.15, m: 0.6, s: 0.5 },
  ],
  useTime: true, useType: true, useOrder: true,
  hitR: 3,
};
const gauss = (x, m, s) => Math.exp(-0.5 * ((x - m) / s) ** 2) / (s * 2.5066);
export const LAGS = Array.from({ length: 51 }, (_, i) => -3 + i * 0.1);

export function lagPrior(o = DEFAULTS) {
  const p = LAGS.map((l) => o.prior.reduce((a, c) => a + c.p * gauss(l, c.m, c.s), 0));
  const z = p.reduce((a, b) => a + b, 0); return p.map((x) => x / z);
}

/** A drag gives a start (who or where from) and an end (where to). */
export function points(touches, pos = START, r = 3) {
  const out = [];
  touches.forEach((e, i) => {
    if (e.type === 'drag') {
      out.push({ e: i, part: 'start', t: e.t, xy: e.from, hit: hits(e.from, pos, r) });
      out.push({ e: i, part: 'end', t: e.t2 ?? e.t + 0.4, xy: e.to, hit: hits(e.to, pos, r) });
    } else out.push({ e: i, part: 'tap', t: e.t, xy: e.xy, circle: e.type === 'circle', hit: hits(e.xy, pos, r) });
  });
  return out.sort((a, b) => a.t - b.t || (a.part === 'start' ? -1 : 1));
}

/** How well a touch fits what the word can mean, 0..1, and the value it would give. */
export function fit(slot, p) {
  const near = p.hit[0];
  const asPlayer = near ? Math.exp(-0.5 * (near.d / 1.4) ** 2) * 0.95 + 0.02 : 0.004;
  const asSpot = near && !p.circle ? 1 - 0.8 * Math.exp(-0.5 * (near.d / 1.4) ** 2) : 0.95;
  const val = { player: near?.id ?? null, spot: p.xy };
  if (slot.named?.player) return near?.id === slot.named.player ? { p: asPlayer, kind: 'player', value: near.id } : { p: 0.002, kind: 'player', value: slot.named.player };
  let best = null;
  for (const k of slot.kinds) {
    if (k === 'player' && !near) continue;
    let q = k === 'player' ? asPlayer : asSpot;
    if (slot.named?.any && k === 'spot') { const d = Math.min(...slot.named.any.map((a) => dist(a, p.xy))); q *= d < 7 ? 1 : 0.004; }
    if (!best || q > best.p) best = { p: q, kind: k, value: val[k] };
  }
  return best && best.value != null ? best : { p: 0.002, kind: slot.kinds[0], value: slot.kinds[0] === 'player' ? null : p.xy };
}

/** Chance that nobody touched anything for this word. */
export function untouched(slot, i, slots) {
  if (slot.p0 != null) return slot.p0;
  if (slot.named?.player) return 0.93;
  if (slot.named?.any) return 0.65;
  const before = slots.slice(0, i).some((s) => s.kinds.includes('player'));
  if (slot.form === 'pro') return before ? 0.5 : 0.08;
  if (slot.form === 'place') return slot.again ? 0.5 : 0.08;
  if (slot.weak) return before ? 0.6 : 0.2;
  return 0.12;
}

/**
 * fuse(slots, touches, opts) where slots have .t (word start, seconds) and touches have .t.
 * Returns {picks:[{slot, touch, part, p, kind, value, ask, alts}], stray:[touch index], lag, lagPost}
 */
export function fuse(slots, touches, opts = {}) {
  const o = { ...DEFAULTS, ...opts };
  const pts = points(touches, o.pos ?? START, o.hitR), n = slots.length, m = pts.length;
  const F = slots.map((s) => pts.map((p) => fit(s, p)));
  const none = slots.map((s, i) => untouched(s, i, slots));
  const drop = pts.map((p) => (p.part === 'end' ? 0.5 : p.part === 'start' ? 0.2 : o.stray));
  const prior = o.lagPost ?? lagPrior(o);
  const post = slots.map(() => new Float64Array(m + 1)), strayP = new Float64Array(m), lagP = new Float64Array(LAGS.length);
  let total = 0;
  const lags = o.useTime ? LAGS.map((l, i) => [l, prior[i], i]) : [[0, 1, 0]];
  for (const [lag, pl, li] of lags) {
    if (pl < 1e-6) continue;
    const W = slots.map((s, i) => pts.map((p, j) => {
      const ty = o.useType ? F[i][j].p : 0.5;
      const r = p.t - (p.part === 'end' ? 0.4 : 0) - s.t - lag;
      const ti = o.useTime ? (1 - o.heavy) * gauss(r, 0, o.sigma) + o.heavy * 0.2 : 0.6;
      return (1 - none[i]) * ty * ti;
    }));
    // forward / backward over order-preserving pairings
    const A = Array.from({ length: n + 1 }, () => new Float64Array(m + 1)), B = Array.from({ length: n + 1 }, () => new Float64Array(m + 1));
    const S = drop.map((d) => d * 0.25); // stray touches are spread over ~4 s
    A[0][0] = 1;
    // canonical order of moves (skip touches before skipping words) so no pairing is counted twice
    const A2 = Array.from({ length: n + 1 }, () => new Float64Array(m + 1));
    for (let i = 0; i <= n; i++) for (let j = 0; j <= m; j++) {
      // A = last move was a match or a skipped touch; A2 = last move was a skipped word
      let a = i === 0 && j === 0 ? 1 : 0, b = 0;
      if (j > 0) a += A[i][j - 1] * S[j - 1];
      if (i > 0 && j > 0) a += (A[i - 1][j - 1] + A2[i - 1][j - 1]) * W[i - 1][j - 1];
      if (i > 0) b += (A[i - 1][j] + A2[i - 1][j]) * none[i - 1];
      A[i][j] = a; A2[i][j] = b;
    }
    const B2 = Array.from({ length: n + 1 }, () => new Float64Array(m + 1));
    for (let i = n; i >= 0; i--) for (let j = m; j >= 0; j--) {
      const match = i < n && j < m ? W[i][j] * B[i + 1][j + 1] : 0;
      const skipW = i < n ? none[i] * B2[i + 1][j] : 0;
      const end = i === n && j === m ? 1 : 0;
      B[i][j] = end + match + skipW + (j < m ? S[j] * B[i][j + 1] : 0);
      B2[i][j] = end + match + skipW;
    }
    const Z = A[n][m] + A2[n][m]; total += pl * Z; lagP[li] += pl * Z;
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < m; j++) post[i][j] += pl * (A[i][j] + A2[i][j]) * W[i][j] * B[i + 1][j + 1];
      for (let j = 0; j <= m; j++) post[i][m] += pl * (A[i][j] + A2[i][j]) * none[i] * B2[i + 1][j];
    }
    for (let j = 0; j < m; j++) for (let i = 0; i <= n; i++) strayP[j] += pl * A[i][j] * S[j] * B[i][j + 1];
  }
  const picks = slots.map((s, i) => {
    const q = Array.from(post[i], (x) => x / (total || 1));
    let j = 0; for (let k = 1; k <= m; k++) if (q[k] > q[j]) j = k;
    const alts = q.map((p, k) => ({ p, touch: k < m ? pts[k].e : null, part: k < m ? pts[k].part : null, value: k < m ? F[i][k].value : null })).filter((x) => x.p > 0.05).sort((a, b) => b.p - a.p);
    return j === m ? { slot: i, touch: null, p: q[m], kind: s.kinds[0], value: null, ask: q[m] < o.tau, alts }
      : { slot: i, touch: pts[j].e, part: pts[j].part, p: q[j], kind: F[i][j].kind, value: F[i][j].value, ask: q[j] < o.tau, alts };
  });
  const lagPost = Array.from(lagP, (x) => x / (total || 1));
  return { picks, stray: pts.map((p, j) => ({ touch: p.e, part: p.part, p: strayP[j] / (total || 1) })), lag: LAGS.reduce((a, l, i) => a + l * lagPost[i], 0), lagPost };
}

/** Carry what we learned about a speaker's timing to the next sentence (mixed with the prior so it can't lock in). */
export function carry(lagPost, o = DEFAULTS, keep = 0.75) {
  const p = lagPrior(o), blur = lagPost.map((_, i) => { let a = 0, z = 0; for (let k = -2; k <= 2; k++) { const w = Math.exp(-0.5 * (k / 1.2) ** 2); if (lagPost[i + k] != null) { a += w * lagPost[i + k]; z += w; } } return a / z; });
  const q = blur.map((x, i) => keep * x + (1 - keep) * p[i]); const z = q.reduce((a, b) => a + b, 0); return q.map((x) => x / z);
}

// ---- simple rules people ship today, on the same words and touches ----
const wants = (s, i, all) => untouched(s, i, all) < 0.6; // pointing words only: named players and places keep their name
const val = (s, p) => { const f = fit(s, p); return { kind: f.kind, value: f.value }; };
const taps = (touches, pos, r) => points(touches, pos, r);
export const baselines = {
  last(slots, touches, pos) {
    const P = taps(touches, pos); return slots.map((s, i) => (wants(s, i, slots) && P.length ? { slot: i, touch: P.at(-1).e, p: 1, ...val(s, P.at(-1)) } : { slot: i, touch: null, p: 1, value: null }));
  },
  nearest(slots, touches, pos) {
    const P = taps(touches, pos); return slots.map((s, i) => { if (!wants(s, i, slots) || !P.length) return { slot: i, touch: null, p: 1, value: null }; const b = P.reduce((a, p) => (Math.abs(p.t - s.t) < Math.abs(a.t - s.t) ? p : a)); return { slot: i, touch: b.e, p: 1, ...val(s, b) }; });
  },
  order(slots, touches, pos) {
    const P = taps(touches, pos); let k = 0; return slots.map((s, i) => { if (!wants(s, i, slots) || k >= P.length) return { slot: i, touch: null, p: 1, value: null }; const b = P[k++]; return { slot: i, touch: b.e, p: 1, ...val(s, b) }; });
  },
};
