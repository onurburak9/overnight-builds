// Take Two engine: features, alignment that can jump back and skip, breaks, restarts, spots.
// Plain script: runs in a Web Worker, in the page and in Node. No audio leaves it.
(function (root) {
'use strict';
const SR = 11025, HOP = 220, WIN = 2048, C = 5;          // C fine hops make one coarse frame
const dt = HOP / SR, DT = dt * C;
const LO = 40, NP = 49;                                   // semitones E2..E6

function fftReal(win) {                                    // power-of-two FFT, re/im in place
  const n = win, rev = new Uint32Array(n), cos = new Float64Array(n / 2), sin = new Float64Array(n / 2);
  let bits = Math.log2(n);
  for (let i = 0; i < n; i++) { let r = 0; for (let b = 0; b < bits; b++) if (i >> b & 1) r |= 1 << (bits - 1 - b); rev[i] = r; }
  for (let i = 0; i < n / 2; i++) { cos[i] = Math.cos(2 * Math.PI * i / n); sin[i] = -Math.sin(2 * Math.PI * i / n); }
  return (re, im) => {
    for (let i = 0; i < n; i++) { const j = rev[i]; if (j > i) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
    for (let s = 2; s <= n; s <<= 1) {
      const h = s >> 1, k = n / s;
      for (let i = 0; i < n; i += s) for (let j = 0; j < h; j++) {
        const c = cos[j * k], d = sin[j * k], a = i + j, b = a + h;
        const x = re[b] * c - im[b] * d, y = re[b] * d + im[b] * c;
        re[b] = re[a] - x; im[b] = im[a] - y; re[a] += x; im[a] += y;
      }
    }
  };
}

const bandMap = (() => {                                   // FFT bin -> semitone weights
  const m = [];
  for (let k = 1; k < WIN / 2; k++) {
    const p = 69 + 12 * Math.log2(k * SR / WIN / 440), q = Math.round(p) - LO;
    if (q >= 0 && q < NP) m.push([k, q, 1 - Math.abs(p - Math.round(p))]);
  }
  return m;
})();

// Features of one take: pitch energy and pitch onsets every 20 ms.
function features(x, progress) {
  const n = Math.max(1, Math.floor(x.length / HOP)), P = new Float32Array(n * NP), rms = new Float32Array(n);
  const fft = fftReal(WIN), hann = new Float64Array(WIN), re = new Float64Array(WIN), im = new Float64Array(WIN);
  for (let i = 0; i < WIN; i++) hann[i] = .5 - .5 * Math.cos(2 * Math.PI * i / WIN);
  for (let t = 0; t < n; t += 2) {                         // two real frames per FFT
    const o1 = t * HOP - WIN / 2, o2 = o1 + HOP;
    for (let i = 0; i < WIN; i++) { re[i] = (x[o1 + i] || 0) * hann[i]; im[i] = (x[o2 + i] || 0) * hann[i]; }
    fft(re, im);
    for (const [k, q, w] of bandMap) {
      const l = WIN - k, ar = (re[k] + re[l]) / 2, ai = (im[k] - im[l]) / 2, br = (im[k] + im[l]) / 2, bi = (re[l] - re[k]) / 2;
      P[t * NP + q] += w * (ar * ar + ai * ai);
      if (t + 1 < n) P[(t + 1) * NP + q] += w * (br * br + bi * bi);
    }
    if (progress && t % 1000 === 0) progress(t / n);
  }
  for (let t = 0; t < n; t++) { let s = 0; const o = t * HOP; for (let i = 0; i < HOP; i++) s += x[o + i] ** 2; rms[t] = Math.sqrt(s / HOP); }
  // level relative to the take's own noise floor and loud parts
  const all = Float32Array.from(P).sort(), ref = all[Math.floor(all.length * .95)] || 1e-12;
  const L = new Float32Array(n * NP);
  for (let i = 0; i < L.length; i++) L[i] = Math.log1p(100 * Math.sqrt(P[i] / ref));
  const O = new Float32Array(n * NP), flux = new Float32Array(n);
  for (let t = 2; t < n; t++) { let s = 0; for (let q = 0; q < NP; q++) { const d = L[t * NP + q] - L[(t - 2) * NP + q]; if (d > 0) { O[t * NP + q] = d; s += d; } } flux[t] = s; }
  return { n, L, O, flux, rms, dur: x.length / SR };
}

function norm(v, o, k, eps) { let s = 0; for (let i = 0; i < k; i++) s += v[o + i] ** 2; s = Math.sqrt(s) + eps; for (let i = 0; i < k; i++) v[o + i] /= s; }

// Coarse vectors, 24 numbers each 100 ms: what rings, and what was just struck.
function coarse(f) {
  const m = Math.ceil(f.n / C), V = new Float32Array(m * 24);
  const mean = new Float32Array(NP); for (let i = 0; i < f.L.length; i++) mean[i % NP] += f.L[i] / f.n;
  for (let t = 0; t < f.n; t++) { const o = Math.floor(t / C) * 24; for (let q = 0; q < NP; q++) { const c = (q + LO) % 12; V[o + c] += Math.max(0, f.L[t * NP + q] - .5 * mean[q]); V[o + 12 + c] += f.O[t * NP + q]; } }
  let mo = 0; for (let i = 0; i < m; i++) { let s = 0; for (let c = 12; c < 24; c++) s += V[i * 24 + c] ** 2; mo += Math.sqrt(s) / m; }
  const act = new Float32Array(m), lev = Float32Array.from(f.rms).sort(), hi = lev[Math.floor(f.n * .8)], fl = Math.max(lev[Math.floor(f.n * .02)], hi * .003);
  for (let i = 0; i < m; i++) { let r = 0; for (let t = i * C; t < Math.min(f.n, i * C + C); t++) r = Math.max(r, f.rms[t]); act[i] = Math.max(0, Math.min(1, Math.log(r / fl) / Math.log(hi / fl) * 1.6 - .2)); }
  for (let i = 0; i < m; i++) { norm(V, i * 24, 12, .5); norm(V, i * 24 + 12, 12, .5 * mo); }
  return { m, V, act };
}

// Cheapest place to come from when a move costs `per` for every frame of distance: two sweeps.
function nearest(v, per, out) {
  const n = v.length, d = nearest.d && nearest.d.length === n ? nearest.d : (nearest.d = new Float32Array(n));
  for (let j = 0; j < n; j++) { d[j] = v[j]; out[j] = j; if (j && d[j - 1] + per < d[j]) { d[j] = d[j - 1] + per; out[j] = out[j - 1]; } }
  for (let j = n - 2; j >= 0; j--) if (d[j + 1] + per < d[j]) { d[j] = d[j + 1] + per; out[j] = out[j + 1]; }
  return d;
}

const OPT = { stay: .15, skip: .15, jump: 7, near: .7, per: .012, wo: .5, on: .3, gap: 2, pull: 1, still: .8, lo: .39, hi: .42, near2: 1, per2: .02, min: .6, slow: .7, q: .7, other: .42, sure: .39, loose: .39, again: .885, over: 1.5, out: .87, unsure: .955, slide: 2, habit: 1, ctx: 10, warm: 6, tol: .2, twin: .6, lead: 4, leadTol: .9, brief: .9, part: .75 };
// How alike every moment of A and B is, 0 to 250, one row per moment of B. Used for both directions.
function alike(A, B, wo) {
  const n = A.m, m = B.m, M = new Uint8Array(n * m), a = A.V, b = B.V, u = new Float32Array(24);
  for (let i = 0; i < m; i++) {
    for (let c = 0; c < 24; c++) u[c] = b[i * 24 + c] * (c < 12 ? 1 - wo : wo) * 250;
    for (let j = 0, k = 0, o = i * n; j < n; j++, k += 24)
      M[o + j] = a[k] * u[0] + a[k + 1] * u[1] + a[k + 2] * u[2] + a[k + 3] * u[3] + a[k + 4] * u[4] + a[k + 5] * u[5] + a[k + 6] * u[6] + a[k + 7] * u[7] + a[k + 8] * u[8] + a[k + 9] * u[9] + a[k + 10] * u[10] + a[k + 11] * u[11]
        + a[k + 12] * u[12] + a[k + 13] * u[13] + a[k + 14] * u[14] + a[k + 15] * u[15] + a[k + 16] * u[16] + a[k + 17] * u[17] + a[k + 18] * u[18] + a[k + 19] * u[19] + a[k + 20] * u[20] + a[k + 21] * u[21] + a[k + 22] * u[22] + a[k + 23] * u[23] + .5;
  }
  return M;
}
// Where in A is each moment of B? Viterbi over positions in A; a jump may go anywhere, at a price.
function jumpAlign(A, B, opt, M, flip) {                    // flip: M was made with A and B the other way round
  const { stay, skip, jump, near, per, wo } = { ...OPT, ...opt }, n = A.m, m = B.m; M = M || alike(A, B, wo);
  const back = new Int16Array(n * m)                          // 0 to 4: a step; beyond 9: a hop of that much less 10
   , from = new Int32Array(m), nearJ = new Int32Array(n * 1), D = new Float32Array(n), E = new Float32Array(n);
  let prev = D, cur = E;
  for (let i = 0; i < m; i++) {
    let best = Infinity, bj = 0;
    if (i) for (let j = 0; j < n; j++) if (prev[j] < best) { best = prev[j]; bj = j; }
    from[i] = bj;
    const jb = best + jump;
    const loc = i ? nearest(prev, per, nearJ) : null;
    const quiet = B.act[i];                                  // little sound: what it matches says little
    for (let j = 0; j < n; j++) {
      const cost = quiet * (1 - M[flip ? j * m + i : i * n + j] / 250) + (1 - quiet) * .4;
      let v, w;
      if (!i) { v = Math.min(jump, j * .01); w = 0; }
      else {
        v = prev[j] + stay; w = 1;
        if (j && prev[j - 1] <= v) { v = prev[j - 1]; w = 2; }
        if (j > 1 && prev[j - 2] + skip < v) { v = prev[j - 2] + skip; w = 3; }
        if (jb < v) { v = jb; w = 4; }
        if (loc[j] + near < v) { v = loc[j] + near; w = 5; }
      }
      cur[j] = v + cost; back[i * n + j] = w === 5 ? nearJ[j] - j + (nearJ[j] > j ? 10 : -10) : w;
    }
    const t = prev; prev = cur; cur = t;
  }
  let j = 0; for (let k = 1; k < n; k++) if (prev[k] < prev[j]) j = k;
  const total = prev[j], path = new Int32Array(m), jumps = [];
  for (let i = m - 1; i >= 0; i--) {
    path[i] = j; const w = back[i * n + j];
    if (w === 2) j--; else if (w === 3) j -= 2; else if (w === 4 || w > 9 || w < -9) { const u = w === 4 ? from[i] : j + w - Math.sign(w) * 10; jumps.push([i, u, j]); j = u; }
  }
  jumps.reverse();
  return { path, jumps, cost: total / m };
}

// Fine vectors per 20 ms from onsets by pitch class, spread a little so near misses still match.
function fineVec(f) {
  const V = new Float32Array(f.n * 12), W = new Float32Array(f.n * 12);
  for (let t = 0; t < f.n; t++) for (let q = 0; q < NP; q++) W[t * 12 + (q + LO) % 12] += f.O[t * NP + q];
  const K = [1, .7, .4]; let mean = 0;
  for (let t = 0; t < f.n; t++) for (let c = 0; c < 12; c++) { let s = 0; for (let d = -2; d <= 2; d++) { const u = t + d; if (u >= 0 && u < f.n) s = Math.max(s, W[u * 12 + c] * K[Math.abs(d)]); } V[t * 12 + c] = s; }
  for (let i = 0; i < V.length; i++) mean += V[i] / V.length;
  for (let i = 0; i < V.length; i++) V[i] /= mean * 4 + 1e-9;
  return V;
}

// Refine each run between jumps with a banded DTW at 20 ms. Returns map: fine B frame -> fine A frame.
function refine(fa, fb, co, band = 25) {
  const Va = fa.fine || (fa.fine = fineVec(fa)), Vb = fb.fine || (fb.fine = fineVec(fb));
  const map = new Float32Array(fb.n).fill(-1), cuts = [0, ...co.jumps.map(j => j[0]), co.path.length], W = 2 * band + 1;
  for (let s = 0; s + 1 < cuts.length; s++) {
    const i0 = cuts[s] * C, i1 = Math.min(cuts[s + 1] * C, fb.n), N = i1 - i0; if (N < 1) continue;
    const mid = i => { const u = i / C - .5, k = Math.max(cuts[s], Math.min(cuts[s + 1] - 1, Math.floor(u))), k2 = Math.min(k + 1, cuts[s + 1] - 1); const fr = Math.max(0, Math.min(1, u - k)); return Math.round((co.path[k] * (1 - fr) + co.path[k2] * fr) * C + C / 2); };
    const D = new Float32Array(N * W).fill(Infinity), B = new Int8Array(N * W); let pm = 0;
    for (let i = 0; i < N; i++) {
      const m = mid(i + i0), sh = m - pm;
      for (let b = 0; b < W; b++) {
        const j = m - band + b; if (j < 0 || j >= fa.n) continue;
        let c = 0; const a = j * 12, o = (i + i0) * 12; for (let k = 0; k < 12; k++) c += Math.abs(Va[a + k] - Vb[o + k]);
        c = Math.min(c, 6);
        let v = Infinity, w = 0;
        if (!i) v = 0;
        else for (let d = 0; d <= 3; d++) { const pb = b + sh - d; if (pb < 0 || pb >= W) continue; const u = D[(i - 1) * W + pb] + (d === 1 ? 0 : d === 0 ? .05 : .05 * d); if (u < v) { v = u; w = d; } }
        D[i * W + b] = v + c + .01; B[i * W + b] = w;
      }
      pm = m;
    }
    let b = 0; for (let k = 0; k < W; k++) if (D[(N - 1) * W + k] < D[(N - 1) * W + b]) b = k;
    for (let i = N - 1; i >= 0; i--) {
      const m = mid(i + i0); map[i + i0] = m - band + b;
      if (i) b = b + m - mid(i - 1 + i0) - B[i * W + b];
      b = Math.max(0, Math.min(W - 1, b));
    }
  }
  return map;
}

function align(fa, fb, opt, M, flip) {
  fa.co = fa.co || coarse(fa); fb.co = fb.co || coarse(fb);
  const co = jumpAlign(fa.co, fb.co, opt, M, flip), map = refine(fa, fb, co);
  return { map, jumps: co.jumps.map(([i, a, b]) => ({ at: i * DT, from: (a + 1) * DT, to: b * DT })), cost: co.cost, dt };
}

// When something is struck: peaks of the onset curve. Returns times in seconds.
function onsets(f) {
  if (f.ons) return f.ons;
  const s = Float32Array.from(f.flux).sort(), hi = s[Math.floor(f.n * .97)], R = Math.round(.12 / dt), out = [];
  for (let t = 1; t < f.n - 1; t++) {
    const v = f.flux[t]; if (v < f.flux[t - 1] || v < f.flux[t + 1]) continue;
    let m = 0, k = 0, top = true;
    for (let u = Math.max(0, t - R * 2); u <= Math.min(f.n - 1, t + R * 2); u++) { m += f.flux[u]; k++; if (Math.abs(u - t) <= 3 && f.flux[u] > v) top = false; }
    if (top && v > (OPT.on) * hi && v > 1.25 * m / k) out.push(t * dt);
  }
  return (f.ons = out);
}
const pct = (v, p) => { if (!v.length) return 0; v = [...v].sort((a, b) => a - b); return v[Math.min(v.length - 1, Math.floor(p * v.length))]; };

// One take on its own: places where nothing new is played for much longer than usual nearby.
function gaps(f, { min = .6, k = 2, add = .35 } = {}) {
  const o = onsets(f), g = []; 
  for (let i = 1; i < o.length; i++) {
    const d = o[i] - o[i - 1]; if (d < min) continue;
    const near = []; for (let j = Math.max(1, i - 25); j < Math.min(o.length, i + 26); j++) if (j !== i) near.push(o[j] - o[j - 1]);
    const usual = pct(near, .9); if (d > usual * k && d > usual + add) g.push({ kind: 'break', at: o[i - 1] + usual, resume: o[i], len: d - pct(near, .5), usual });
  }
  return g;
}

// A long note that is written comes back with the same length after the same music: leave those out. Also what
// comes before the song gets going (tuning, a strum or two).
function odd1(f, g = gaps(f)) {
  const c = f.co = f.co || coarse(f), o = onsets(f);
  const like = (x, y) => { let best = 0; for (let d = -4; d <= 4; d++) { let s = 0, n = 0; for (let t = -OPT.ctx; t < 0; t++) { const a = x + t, b = y + t + d; if (a < 0 || b < 0 || b >= c.m || a >= c.m) continue; for (let k = 0; k < 24; k++) s += c.V[a * 24 + k] * c.V[b * 24 + k]; n++; } if (n) best = Math.max(best, s / n / 2 ); } return best; };
  const all = o.slice(1).map((t, i) => ({ s: o[i], r: t, d: t - o[i] })).filter(x => x.d > .5);
  return g.filter(e => {
    const i = o.indexOf(e.resume), s = o[i - 1], d = e.resume - s; if (i < OPT.warm) return false;
    return !all.some(x => Math.abs(x.r - e.resume) > 3 && Math.abs(x.d - d) < Math.max(.25, OPT.tol * d) && like(Math.round(s / DT) + 3, Math.round(x.s / DT) + 3) > OPT.twin);
  });
}

// One take on its own: did it stop and play the same thing again? Looks after every hold or cut.
function replays(f, { maxBack = 9, thr = .66 } = {}) {
  const c = f.co = f.co || coarse(f), o = onsets(f), out = [];
  const sim = (i, j) => { let s = 0, r = 0; const a = i * 24, b = j * 24; for (let k = 0; k < 12; k++) { s += c.V[a + k] * c.V[b + k]; r += c.V[a + 12 + k] * c.V[b + 12 + k]; } return .5 * s + .5 * r; };
  for (let i = 1; i < o.length; i++) {
    const d = o[i] - o[i - 1]; if (d < .3) continue;
    const near = []; for (let j = Math.max(1, i - 25); j < Math.min(o.length, i + 26); j++) near.push(o[j] - o[j - 1]);
    if (d < pct(near, .75) * 1.15) continue;
    const s = Math.round(o[i] / DT); let best = null;
    for (let j = i - 1; j >= 0 && o[i - 1] - o[j] < maxBack; j--) {          // candidate: went back to onset j
      const L = Math.min(Math.round((o[i - 1] - o[j]) / DT) + 3, 40), a = Math.round(o[j] / DT); if (L < 9) continue;
      let D = new Float32Array(9).fill(0);                                     // small DTW, drift up to 0.4 s
      for (let t = 0; t < L; t++) { const E = new Float32Array(9); for (let b = 0; b < 9; b++) { const m = Math.max(D[b], (D[b - 1] ?? -9) - .1, (D[b + 1] ?? -9) - .1); const u = a + t + b - 4; E[b] = m + (u >= 0 && s + t < c.m && u < s ? sim(s + t, u) : 0); } D = E; }
      const v = Math.max(...D) / L; if (!best || v > best.score) best = { score: v, back: o[i - 1] - o[j], to: o[j] };
    }
    if (best && best.score > thr) out.push({ kind: 'replay', at: o[i - 1], resume: o[i], back: best.back, to: best.to, score: best.score });
  }
  return out;
}

// The path may change over a little late: find the struck note in B from which the new place in A fits best.
function settle(A, B, j) {
  const a = A.co, b = B.co, i = Math.round(j.at / DT), p0 = Math.round(j.from / DT) - 1, p1 = Math.round(j.to / DT);
  const sim = (x, y) => { if (x < 0 || x >= a.m || y < 0 || y >= b.m) return 0; let s = 0; for (let k = 0; k < 24; k++) s += a.V[x * 24 + k] * b.V[y * 24 + k]; return s * b.act[y]; };
  const near = (x, y) => Math.max(sim(x, y), sim(x - 1, y) - .05, sim(x + 1, y) - .05, sim(x - 2, y) - .1, sim(x + 2, y) - .1);
  // running score of "already at the new place" against "still at the old one", for a change at each frame
  // in music that repeats, the change could sit anywhere along the repeat: go on as long as both places fit about as well
  const G = new Map(); let s = 0, top = 0; G.set(i, 0);
  for (let u = i - 1; u > 0 && u > i - 450; u--) { s += near(p1 + u - i, u) - near(p0 + u - i + 1, u); top = Math.max(top, s); if (s < top - OPT.slide && u < i - 22) break; G.set(u, s); }
  s = 0; for (let u = i; u < b.m - 1 && u < i + 450; u++) { s += near(p0 + u - i + 1, u) - near(p1 + u - i, u); top = Math.max(top, s); if (s < top - OPT.slide && u > i + 8) break; G.set(u + 1, s); }
  const o = onsets(B), usual = pct(o.map((t, k) => k ? t - o[k - 1] : 0).slice(1), .6); let best = -Infinity, at = i * DT;
  o.forEach((t, k) => {                                    // people go back after a stop, so a gap before the note counts
    const u = Math.floor(t / DT); if (!G.has(u)) return;
    const v = G.get(u) + OPT.gap * Math.min(1, Math.max(0, (k ? t - o[k - 1] : 0) - usual) / .5) - OPT.pull * Math.abs(t - i * DT); if (v > best) { best = v; at = t; }
  });
  return at;
}

// Longest stretch without a new note between two times.
function longest(f, t0, t1) {
  const o = onsets(f); let a = -1; for (const t of o) if (t <= t0) a = t; if (a < 0) a = t0;
  let best = { at: a, len: 0 }, p = a;
  for (const t of [...o.filter(t => t > t0 && t < t1), t1]) { if (t - p > best.len) best = { at: p, len: t - p }; p = t; }
  return best;
}

// A long way back can be taken in two or three hops: count it as one.
function merged(J) {
  const out = [];
  for (const j of J) { const p = out[out.length - 1]; if (p && j.at - p.at < 1.6 && Math.sign(j.to - j.from) === Math.sign(p.to - p.from)) { p.to = j.to; } else out.push({ ...j }); }
  return out;
}

// Where the song gets going in B: from here on it runs alongside A for a few seconds. Before that it is
// tuning or a strum or two, and nothing there is worth a mark.
function lead(map, f) {
  const n = Math.round(OPT.lead / dt), o = onsets(f);
  for (const t of o) { if (t > 20) break; const i = Math.round(t / dt); if (i + n >= map.length) break; let ok = true; for (const q of [.25, .5, .75, 1]) if (Math.abs((map[i + Math.round(q * n)] - map[i]) * dt - q * OPT.lead) > OPT.leadTol * (.4 + .6 * q)) ok = false; if (ok) return t; }
  return o[0] || 0;
}

// How well a stretch of one take fits the place it was put in the other, 0 to 1.
function fitOver(al, oth, mine, t0, t1) {
  let s = 0, n = 0; for (let i = Math.max(0, Math.round(t0 / DT)); i < Math.min(mine.co.m, Math.round(t1 / DT)); i++) { const a = Math.round(al.map[Math.min(al.map.length - 1, i * C + 2)] / C - .5), w = mine.co.act[i]; if (a < 0 || a >= oth.co.m || !w) continue; let v = 0; for (let k = 0; k < 24; k++) v += oth.co.V[a * 24 + k] * mine.co.V[i * 24 + k]; s += w * v / 2; n += w; }
  return n > 3 ? s / n : 0;
}

// Two takes: where one went back, skipped, or took longer than the other, beyond a steady difference in pace.
function compare(fa, fb, opt = {}) {
  fa.co = fa.co || coarse(fa); fb.co = fb.co || coarse(fb);
  const M = alike(fa.co, fb.co, opt.wo ?? OPT.wo), O = { ...OPT, ...opt }; let [ab, ba] = [align(fa, fb, opt, M), align(fb, fa, opt, M, true)];
  // singing, or playing it quite differently, makes chance likeness more common: then going back has to show itself more clearly
  const loose = Math.max(0, Math.min(1, (Math.max(ab.cost, ba.cost) - O.lo) / (O.hi - O.lo)));
  if (loose > .1) { const p = { ...opt, near: O.near + (O.near2 - O.near) * loose, per: O.per + (O.per2 - O.per) * loose }, c = [ab.cost, ba.cost]; ab = align(fa, fb, p, M); ba = align(fb, fa, p, M, true); ab.cost = c[0]; ba.cost = c[1]; }
  const lim = [fa, fb].map(f => { const o = onsets(f); return [o[0] || 0, o[o.length - 1] || f.dur]; });
  const F = [fa, fb], ev = [], over = [Infinity, Infinity];
  for (const [al, me] of [[ab, 1], [ba, 0]]) for (const j of merged(al.jumps)) {
    const mine = F[me], oth = F[1 - me], at = settle(oth, mine, j);
    if (at > lim[me][1] - .5 || at < lim[me][0] + .5) continue;
    if (j.to < j.from - .4) {
      // a long hold can look like going back: then nothing was struck in the stretch that seems to be played twice
      const len = j.from - j.to, g = longest(mine, at - len - .3, at + .1);
      if (g.len > OPT.still * len && g.len > .6) ev.push({ kind: 'longer', take: me, at: g.at, end: g.at + g.len, other: j.to, len });
      else if (lim[1 - me][1] - j.from < O.over) over[me] = Math.min(over[me], at);      // the other take is over: it stopped earlier, so there's nothing left to compare with
      else if (fitOver(al, oth, mine, at, at + Math.max(2, Math.min(len, 12))) > O.again * fitOver(al, oth, mine, 0, 1e9)) ev.push({ kind: 'restart', take: me, at, back: len, other: j.to, reached: j.from });      // what is played again has to fit about as well as the rest does
    }
    else if (j.to > j.from + .6) {                        // the other take has something here that this one hasn't
      const n = onsets(oth).filter(t => t > j.from + .15 && t < j.to - .15), g = [j.from, ...n, j.to]; let hold = 0, h0 = j.from;
      for (let i = 1; i < g.length; i++) if (g[i] - g[i - 1] > hold) { hold = g[i] - g[i - 1]; h0 = g[i - 1]; }
      const len = j.to - j.from;
      if (hold > .6 * len) ev.push({ kind: 'longer', take: 1 - me, at: h0, end: j.to, other: at, len });
      else {                                             // is the extra stretch music heard nowhere else (this take left it out), or the same music again (the other went back)?
        const al = me ? ba : ab, q = fitOver(al, mine, oth, j.from, j.to) / (fitOver(al, mine, oth, 0, 1e9) || 1), M = al.map, m = t => M[Math.max(0, Math.min(M.length - 1, Math.round(t / dt)))] * dt, u = m(j.from + .3), v = m(j.to - .3);
        if (q < O.unsure || v - u < .5 * len && Math.abs(u - at) < 2.5) ev.push({ kind: 'skip', take: me, at, len, other: j.from, span: [j.from, j.to], q });
      }
    }
  }
  // the same hold seen from both sides: keep the hold, drop the "went back"
  for (let i = ev.length - 1; i >= 0; i--) { const r = ev[i]; if (r.kind === 'restart' && ev.some(e => e.kind === 'longer' && e.take === r.take && e.at > r.at - r.back - .8 && e.at < r.at + .6 && e.len > .6 * r.back)) ev.splice(i, 1); }
  for (const s of ev.filter(e => e.kind === 'skip')) {
    const back = ev.filter(e => e.kind === 'restart' && e.take !== s.take && e.at > s.span[0] - 2.5 && e.at < s.span[1] + 2.5), lose = e => ev.splice(ev.indexOf(e), 1);
    if (s.q < O.out && s.len > 2) back.forEach(lose); else if (back.length || s.q < O.unsure) { if (s.q < O.unsure) back.forEach(e => { e.maybe = true; }); lose(s); }
  }
  // time taken per stretch: walk struck notes of B, compare with where they fall in A
  const o = onsets(fb), p = o.map(t => ab.map[Math.min(fb.n - 1, Math.round(t / dt))] * dt), jumpAt = ab.jumps.map(j => j.at);
  const crosses = (a, b) => jumpAt.some(x => x > a - .3 && x < b + .3), R = [];
  for (let i = 1; i < o.length; i++) R.push(crosses(o[i - 1], o[i]) ? null : [o[i] - o[i - 1], p[i] - p[i - 1]]);
  for (let i = 0; i < R.length; i++) {
    let x = 0, y = 0; for (let j = Math.max(0, i - 40); j < Math.min(R.length, i + 41); j++) if (R[j] && Math.abs(j - i) > 1 && Math.abs(R[j][0] - R[j][1]) < .5) { x += R[j][0]; y += R[j][1]; }
    if (!R[i]) continue; const r = y > 0 ? x / y : 1, ex = R[i][0] - R[i][1] * r;
    R[i][2] = ex;
  }
  const least = Math.max(OPT.min, OPT.slow * pct(R.filter(Boolean).map(r => r[0]), OPT.q));      // slow songs: notes far apart are placed less exactly
  for (let i = 0; i < R.length; i++) {
    if (!R[i] || Math.abs(R[i][2]) < .25) continue;
    let s = R[i][2], j = i; while (j + 1 < R.length && R[j + 1] && R[j + 1][2] * s > 0 && Math.abs(R[j + 1][2]) > .12) s += R[++j][2];
    if (Math.abs(s) >= least && !(s > 0 && ev.some(e => e.kind === 'longer' && e.take === 1 && Math.abs(e.at - o[i]) < 1.5))) { const me = s > 0 ? 1 : 0; ev.push({ kind: 'longer', take: me, at: me ? o[i] : p[i], end: me ? o[j + 1] : p[j + 1], other: me ? p[i] : o[i], len: Math.abs(s) }); }
    i = j;
  }
  const go = [lead(ba.map, fa), lead(ab.map, fb)];
  for (let i = ev.length - 1; i >= 0; i--) if ((ev[i].end ?? ev[i].at) < go[ev[i].take] + .3 || ev[i].at < go[ev[i].take] - .1) ev.splice(i, 1);
  for (let i = ev.length - 1; i >= 0; i--) if (ev[i].at > over[ev[i].take] - .5) ev.splice(i, 1);
  // a take that holds only part of the song: nothing to say about the rest of the other one
  const part = m => { const v = m.filter(x => x >= 0).sort(); return [v[Math.floor(v.length * .01)] * dt - .5, v[Math.floor(v.length * .995)] * dt - .3]; }, had = [part(ab.map), part(ba.map)];
  for (let i = ev.length - 1; i >= 0; i--) { const [a, b] = had[ev[i].take], l = lim[ev[i].take]; if (b - a > .85 * (l[1] - l[0])) continue; if (ev[i].at < a || ev[i].at > b) ev.splice(i, 1); }
  // one entry per hold, the longer one; and say whether notes were played in the extra time
  ev.sort((a, b) => (b.len || 0) - (a.len || 0));
  const keep = ev.filter((e, i) => e.kind !== 'longer' || !ev.some((x, k) => k < i && x.kind === 'longer' && x.take === e.take && Math.abs(x.at - e.at) < 1));
  for (const e of keep) if (e.kind === 'longer') { const n = onsets(F[e.take]).filter(t => t > e.at + .1 && t < e.end - .1).length; e.busy = n >= 2; }
  return { ev: keep.sort((a, b) => a.at - b.at), ab, ba };
}

// Slower or faster without changing pitch (WSOLA), for a short stretch to practise.
// Slower at the same pitch: short overlapping pieces, each laid where it fits the last one. A picked note is laid down whole, once:
// pieces that overlap a pick would otherwise repeat it a few times, which sounds like a stutter.
function picks(x, sr) {                                     // where strings are struck: a jump in the high part of the sound, over 3 ms steps
  const h = Math.round(.003 * sr), n = Math.floor(x.length / h), E = new Float32Array(n), L = []; for (let i = 0; i < n; i++) { let e = 0; for (let j = i * h + 2, z = j + h - 2; j < z; j++) { const d = x[j] - 2 * x[j - 1] + x[j - 2]; e += d * d; } E[i] = Math.log(e / h + 1e-9); }
  for (let i = 8; i < n - 2; i++) { let a = 0; for (let k = 2; k < 8; k++) a += E[i - k] / 6; const up = E[i] - a, last = L[L.length - 1]; if (up > 1.6 && E[i] - E[i - 1] > .7) { if (last && i - last.i < 20) { if (up > last.up + 1.5) L[L.length - 1] = { i, up }; } else L.push({ i, up }); } }
  return L.map(o => o.i * h - Math.round(.002 * sr)).filter(t => t > 0);
}
function slower(x, sr, rate) {
  const W = Math.round(.05 * sr) & ~1, H = W / 2, S = Math.round(.012 * sr), n = Math.floor(x.length / rate), out = new Float32Array(n + W), P = rate < .99 ? picks(x, sr) : [], hold = Math.round(.02 * sr);
  const w = new Float32Array(W); for (let i = 0; i < W; i++) w[i] = .5 - .5 * Math.cos(2 * Math.PI * i / W);
  let prev = 0, p = 0, off = null;
  const fit = (c, k) => { let s = 0; const e = Math.min(H, x.length - c, x.length - prev - H); for (let i = 0; i < e; i += k) s += x[c + i] * x[prev + H + i]; return s * k; };
  const near = (a, lo, hi) => {                            // the best place within 12 ms of a, not outside lo to hi: roughly, then closely
    let best = -Infinity, at = Math.max(lo, Math.min(hi, a)); for (let d = -S; d <= S; d += 8) if (a + d >= lo && a + d <= hi) { const s = fit(a + d, 8); if (s > best) { best = s; at = a + d; } }
    const mid = at; best = -Infinity; for (let d = -7; d <= 7; d++) if (mid + d >= lo && mid + d <= hi) { const s = fit(mid + d, 4); if (s > best) { best = s; at = mid + d; } } return at;
  };
  for (let o = 0; o < n; o += H) {
    while (p < P.length && o >= P[p] / rate + hold) { p++; off = null; }
    const t = P[p], T = t / rate; let at;
    if (!o) at = 0;
    else if (p < P.length && o + W > T) { if (off == null) off = near(Math.round(t - (T - o)), 0, x.length) - o; at = o + off; }      // a pick is in this piece: carry straight on through it
    else at = near(Math.round(o * rate), p ? P[p - 1] : 0, p < P.length ? Math.max(0, t - W) : x.length);
    for (let i = 0; i < W; i++) out[o + i] += (o || i >= H ? w[i] : 1) * (x[at + i] || 0);
    prev = at;
  }
  return out.subarray(0, n);
}

// A capo or another tuning moves the whole take by some semitones: the same take, as if it hadn't been moved.
function moved(f, r) {
  const turn = (v, k) => { const o = new Float32Array(v.length); for (let i = 0; i < v.length; i += k) for (let b = 0; b < k; b += 12) for (let c = 0; c < 12; c++) o[i + b + c] = v[i + b + (c + r) % 12]; return o; };
  onsets(f); f.co = f.co || coarse(f); f.fine = f.fine || fineVec(f); return { ...f, pairs: null, co: { ...f.co, V: turn(f.co.V, 24) }, fine: turn(f.fine, 12) };
}
// The same song? How well the two fit, counting for half how much better that is than in the other 11 keys: a
// noisy take of the same song fits loosely but only in its own key, and another song fits about as badly in all.
// Where another key fits best (a capo, another tuning), compare as if that move hadn't been made.
function compareKeys(a, b) {
  const c = compare(a, b), bad = c.fit = Math.max(c.ab.cost, c.ba.cost); if (bad <= OPT.sure) return c;
  const m = Math.min(b.co.m, 400), o = (b.co.m - m) >> 1, bit = v => ({ m, V: v.co.V.subarray(o * 24, (o + m) * 24), act: v.co.act.subarray(o, o + m) });
  const K = Array.from({ length: 12 }, (_, k) => jumpAlign(a.co, bit(k ? moved(b, k) : b)).cost), out = k => { const v = K.filter((_, i) => i !== k).sort((x, y) => x - y); return .5 * (K[k] - v[5]); };
  let r = 0; for (let k = 1; k < 12; k++) if (K[k] < K[r] - (r ? 0 : .03)) r = k;
  c.fit = bad + out(0); if (!r) return c;
  const d = compare(a, moved(b, r)), w = Math.max(d.ab.cost, d.ba.cost); return w < bad ? { ...d, fit: w <= OPT.sure ? w : w + out(r), moved: r } : c;
}

// A take of only part of the song: find where it belongs in the longer one, then compare it with just that stretch. Otherwise the
// longer take has to be put somewhere for all the rest of its length, which looks like another song, or like going back.
const played = f => { const o = onsets(f); return o.length ? o[o.length - 1] - o[0] : 0; };
function crop(f, a, b) { return { n: b - a, L: f.L.subarray(a * NP, b * NP), O: f.O.subarray(a * NP, b * NP), flux: f.flux.subarray(a, b), rms: f.rms.subarray(a, b), dur: (b - a) * dt }; }
function compareAny(a, b) {
  const c = compareKeys(a, b), len = [played(a), played(b)], w = len[0] >= len[1] ? 0 : 1; if (len[1 - w] > OPT.part * len[w] || len[1 - w] < 4) return c;
  const m = [...(w ? c.ba : c.ab).map].filter(v => v >= 0).sort((x, y) => x - y), q = p => m[Math.floor((m.length - 1) * p)], long = w ? b : a, lo = Math.max(0, Math.floor((q(.02) - 150) / C) * C), hi = Math.min(long.n, Math.ceil((q(.98) + 150) / C) * C);
  if ((hi - lo) * dt > .9 * len[w]) return c;
  const x = crop(long, lo, hi), d = w ? compareKeys(a, x) : compareKeys(x, b); if (d.fit > c.fit) return c; d.fit += .02;      // a short stretch finds a likely place in another song more easily, so it has to fit a little better
  const off = lo * dt; for (const e of d.ev) if (e.take === w) { e.at += off; if (e.end != null) e.end += off; } else { e.other += off; if (e.reached != null) e.reached += off; if (e.span) e.span = e.span.map(v => v + off); }
  const [toLong, toShort] = w ? ['ba', 'ab'] : ['ab', 'ba'], old = d[toShort].map, last = old[old.length - 1];
  d[toLong] = { ...d[toLong], map: d[toLong].map.map(v => v < 0 ? v : v + lo) }; d[toShort] = { ...d[toShort], map: Float32Array.from({ length: long.n }, (_, i) => i < lo ? Math.max(0, old[0]) : i >= hi ? last : old[i - lo]) };
  return { ...d, part: w ? 0 : 1 };      // part: which of the two is the part
}

const pairOf = (a, b) => { const m = a.pairs ||= new WeakMap(); let c = m.get(b); if (!c) m.set(b, c = compareAny(a, b)); return c; };
// Which takes are the same song: join groups while they fit each other well enough on average, so that one
// chance likeness between two songs doesn't tie them together. Returns lists of positions in F.
function songs(F) {
  const G = F.map((_, i) => [i]), whole = Math.max(...F.map(played)), bit = F.map(f => played(f) < OPT.part * whole), far = (g, h) => { let s = 0, n = 0; for (const a of g) for (const b of h) { const v = pairOf(F[Math.min(a, b)], F[Math.max(a, b)]).fit; if (bit[a] && bit[b] && v > OPT.other && (g.length > 1 || h.length > 1)) continue; s += v; n++; } return n ? s / n : 9; };      // two parts may have no music in common: a take of the whole song joins them
  for (;;) { let best = OPT.other, at = null; for (let i = 0; i < G.length; i++) for (let j = i + 1; j < G.length; j++) { const v = far(G[i], G[j]); if (v <= best) { best = v; at = [i, j]; } } if (!at) break; G[at[0]] = [...G[at[0]], ...G[at[1]]].sort((x, y) => x - y); G.splice(at[1], 1); }
  return G;
}

// Everything the page shows, for one or more takes. F: features in the order the takes were added.
function summary(F) {
  const n = F.length, span = F.map(f => { const o = onsets(f); return [o[0] || 0, (o[o.length - 1] || f.dur)]; });
  if (n === 1) {
    const g = odd1(F[0]).sort((a, b) => b.len - a.len).slice(0, 6).map(e => ({ kind: 'gap', take: 0, at: e.at, end: e.resume, len: e.len, p: e.at }));
    return { ref: 0, span, spots: g.map(e => ({ p: e.p, items: [e], takes: [0], size: e.len })), maps: [null], odd: [] };
  }
  const P = {}, cost = Array.from({ length: n }, () => Array(n).fill(0)), cnt = Array(n).fill(0);
  for (let a = 0; a < n; a++) for (let b = a + 1; b < n; b++) { const c = P[a + ',' + b] = pairOf(F[a], F[b]); cost[a][b] = cost[b][a] = c.fit; for (const e of c.ev) if (e.kind !== 'skip') cnt[e.take ? b : a] += e.len || e.back; }
  const far = (a, b) => cost[a][b] > OPT.other;
  const odd = F.map((_, k) => F.every((_, j) => j === k || far(k, j))), ok = F.map((_, k) => k).filter(k => !odd[k]);
  if (ok.length < 2) return { odd: F.map((_, k) => k), ref: 0, span, spots: [], maps: [], different: true };
  const whole = Math.max(...ok.map(k => played(F[k]))), full = ok.filter(k => played(F[k]) >= OPT.part * whole), ref = full.reduce((q, k) => cnt[k] < cnt[q] ? k : q, full[0]);      // the clock of the picture: a take of the whole song
  const maps = F.map((f, k) => k === ref || odd[k] ? null : (k > ref ? P[ref + ',' + k].ba : P[k + ',' + ref].ab).map);       // ref time -> take time
  const inv = F.map((f, k) => k === ref || odd[k] ? null : (k > ref ? P[ref + ',' + k].ab : P[k + ',' + ref].ba).map);        // take time -> ref time
  const at = (m, t) => m ? m[Math.max(0, Math.min(m.length - 1, Math.round(t / dt)))] * dt : t;
  let ev = [];
  for (const a of ok) for (const b of ok) if (a < b && (ok.length < 3 || !far(a, b) || full.includes(a) && full.includes(b))) for (const e of P[a + ',' + b].ev) {
    const k = e.take ? b : a, o = e.take ? a : b, end = e.end ?? (e.kind === 'restart' ? e.at + .3 : e.at);
    ev.push({ ...e, take: k, against: o, end, p: e.kind === 'restart' ? at(inv[o], e.reached) : at(inv[k], e.at) });
  }
  // one item per take and place, then one spot per place in the song
  const items = [];
  for (const e of ev.sort((a, b) => (b.kind === 'restart') - (a.kind === 'restart') || (b.len || b.back) - (a.len || a.back))) {
    const s = items.find(x => x.take === e.take && (Math.abs(x.at - e.at) < (e.kind === 'restart' ? Math.max(2, .7 * Math.max(x.back, e.back)) : 2)) && x.kind === e.kind || x.take === e.take && Math.abs(x.at - e.at) < 1.6);
    if (s) { s.seen.add(e.against); s.maybe = s.maybe && e.maybe; } else items.push({ ...e, seen: new Set([e.against]) });
  }
  // a wait that every take has: comparing them can't show it. It may be how the song goes, so it is said apart.
  const waits = ok.map(k => odd1(F[k])), both = [];
  for (const g of waits[0]) { const p = at(inv[ok[0]], g.at), S = waits.map((W, i) => i ? W.map(x => ({ x, d: Math.abs(at(inv[ok[i]], x.at) - p) })).sort((x, y) => x.d - y.d)[0] : { x: g, d: 0 });
    if (S.every(q => q && q.d < 1.2 && q.x.len > .7)) both.push({ p, len: Math.min(...S.map(q => q.x.len)), S }); }
  const spots = [];
  for (const e of items.sort((a, b) => a.p - b.p)) { const s = spots.find(x => Math.abs(x.p - e.p) < 1.8); if (s) s.items.push(e); else spots.push({ p: e.p, items: [e] }); }
  // with more takes the others settle it: several takes without the extra music, and this one went back; several with it, and the one without left it out
  for (const s of spots) {
    for (const e of s.items) if (e.maybe && e.seen.size > 1) e.maybe = false;
    const m = s.items.filter(e => e.maybe), b = m[0]?.against; if (m.length < 2 || m.some(e => e.against !== b)) continue;
    s.items = s.items.filter(e => !m.includes(e)); if (!s.items.some(e => e.take === b)) s.items.push({ kind: 'skip', take: b, at: m[0].other, end: m[0].other, len: pct(m.map(e => e.back), .5), p: s.p, seen: new Set(m.map(e => e.take)) });
  }
  for (const s of spots) if (!s.shared) { s.takes = [...new Set(s.items.map(e => e.take))].sort(); s.size = Math.max(...s.items.map(e => e.len || e.back)); s.items.forEach(e => { e.seen = [...e.seen]; }); }
  spots.sort((a, b) => !!a.doubt - !!b.doubt || b.takes.length - a.takes.length || b.size - a.size);
  // with three takes or more, a real wait or restart shows against most of the takes that are clean there. In tests a mark
  // that only one of two showed was wrong about half the time, one that both showed about one time in twenty: those are kept apart, as doubtful. A wait in another take at
  // the same place excuses a wait, and a restart there excuses a restart (without that, going
  // back at the same bar in two of three takes was nearly always called doubtful, and that is the bar to practise).
  const has = (k, p) => { const m = maps[k], a = at(m, Math.max(0, p - 2)), b = at(m, p + 2); return b - a > 1 && b > span[k][0] && a < span[k][1]; }, doubt = [];
  for (const s of spots) { const T = new Set(s.items.map(e => e.take)), bad = s.items.filter(e => { const free = ok.filter(k => k !== e.take && (!T.has(k) || e.kind !== 'longer' && !(OPT.habit && s.items.some(x => x.take === k && x.kind === 'restart'))) && has(k, s.p)).length; return !e.maybe && free > 1 && e.seen.length * 2 <= free; }); if (!bad.length) continue; s.items = s.items.filter(e => !bad.includes(e)); doubt.push({ p: s.p, items: bad, doubt: true }); }
  for (let i = spots.length - 1; i >= 0; i--) if (!spots[i].items.length) spots.splice(i, 1);
  // With two takes there is no third to ask, and a short wait is as often just how it was played that time (two rounds by one real player: see README).
  if (ok.length === 2) for (const s of spots) if (s.items.every(e => e.kind === 'longer' && e.len < OPT.brief)) s.doubt = true;
  spots.push(...doubt); for (const s of spots) { s.takes = [...new Set(s.items.map(e => e.take))].sort(); s.size = Math.max(...s.items.map(e => e.len || e.back)); }
  for (const b of both.sort((x, y) => y.len - x.len).slice(0, 3)) if (!spots.some(s => !s.doubt && Math.abs(s.p - b.p) < 3)) spots.push({ p: b.p, shared: true, takes: [...ok], size: b.len, items: b.S.map((q, i) => ({ kind: 'gap', take: ok[i], at: q.x.at, end: q.x.resume, len: q.x.len, p: b.p, seen: [] })) });
  // where in the song a take of only part of it starts and ends
  const cover = F.map((_, k) => { const [a, b] = span[ref]; if (k === ref || odd[k] || full.includes(k)) return [a, b]; const v = [...inv[k]].slice(Math.round(span[k][0] / dt), Math.round(span[k][1] / dt)).filter(x => x >= 0).sort((x, y) => x - y); if (!v.length) return [a, b]; const c = [Math.max(a, v[Math.floor(v.length * .01)] * dt), Math.min(b, v[Math.floor(v.length * .99)] * dt)]; return c[1] - c[0] > .85 * (b - a) ? [a, b] : c; });
  const thin = m => m && Float32Array.from({ length: Math.ceil(m.length / C) }, (_, i) => m[i * C] * dt);
  const pitch = F.map((_, k) => { if (k === ref || odd[k]) return 0; const r = ((k > ref ? 1 : -1) * (P[k > ref ? ref + ',' + k : k + ',' + ref].moved || 0) + 12) % 12; return r > 6 ? r - 12 : r; });      // semitones above the reference take
  // fits none of the others closely: played quite differently, or with singing over it. About half of such marks were wrong in tests.
  const loose = F.map((_, k) => !odd[k] && ok.every(j => j === k || cost[k][j] - (P[Math.min(j, k) + ',' + Math.max(j, k)].part != null ? .02 : 0) > OPT.loose));
  return { pitch, loose, cover, ref, span, spots, maps: maps.map(thin), odd: F.map((_, k) => k).filter(k => odd[k]), step: DT };
}
root.TT = { picks, songs, moved, compareAny, odd1, lead, slower, summary, onsets, gaps, replays, compare, SR, HOP, dt, DT, C, features, coarse, jumpAlign, refine, align, OPT };
})(typeof self !== 'undefined' ? self : globalThis);
if (typeof module !== 'undefined') module.exports = globalThis.TT;
