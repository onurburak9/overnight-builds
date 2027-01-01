// What you could notice from a place, and how much of the map each thing leaves. Also: how far one can have walked.
(function (root) {
'use strict';
const L = typeof module !== 'undefined' ? require('./land.js') : root.Land;
const D = Math.PI / 180, STEP = 50, M = 2 * L.PLAY / STEP | 0, DIRS = 36; // candidate places every 50 m, 102 a side
const cx = i => -L.PLAY + 35 + (i % M) * STEP, cy = i => L.PLAY - 35 - Math.floor(i / M) * STEP;
const cellOf = (x, y) => Math.min(M - 1, Math.max(0, Math.round((x + L.PLAY - 35) / STEP))) + M * Math.min(M - 1, Math.max(0, Math.round((L.PLAY - 35 - y) / STEP)));
const { mod, turn } = L;
// looser steps than the picture uses: 3% apart is plenty for a skyline to a tenth of a degree or so
const COARSE = (() => { const a = []; let d = 6; while (d < L.REACH) { a.push(d); d += Math.max(8, d * 0.03); } return Float64Array.from(a); })();

function look(A, x, y, reach = L.REACH) {
  const h0 = L.height(A, x, y) + L.EYE, up = new Float32Array(DIRS), at = new Float32Array(DIRS), wet = new Float32Array(DIRS);
  for (let k = 0; k < DIRS; k++) {
    const b = k * 10 * D, sx = Math.sin(b), sy = Math.cos(b); let best = -9, where = 0;
    for (let i = 0; i < COARSE.length; i++) {
      const d = COARSE[i]; if (d > reach) break;
      const X = x + sx * d, Y = y + sy * d, t = (L.height(A, X, Y) - h0) / d - d * L.BEND;
      if (t > best) { best = t; where = d; if (!wet[k] && d < 3000 && (L.coverAt(A, X, Y) & 2)) wet[k] = d; }
    }
    up[k] = Math.atan(best) / D; at[k] = where;
  }
  const g = L.slope(A, x, y, 30);
  return { up, at, wet, deg: g.deg, down: g.down, form: L.form(A, x, y), cov: L.coverAt(A, x, y), h: h0 - L.EYE };
}
// the same for every candidate place in the square
function survey(A, reach, tick) { const o = new Array(M * M); for (let i = 0; i < M * M; i++) { o[i] = look(A, cx(i), cy(i), reach); if (tick && i % 512 === 0) tick(i / (M * M)); } return o; }

const sector = (f, b, half) => { let m = -90; for (let a = -half; a <= half; a += 10) m = Math.max(m, f.up[mod(Math.round((b + a) / 10), DIRS)]); return m; };
function top(f) { let m = 0; for (let k = 1; k < DIRS; k++) if (f.up[k] > f.up[m]) m = k; return { b: m * 10, up: f.up[m] }; }
function low(f) { // the widest stretch of bearings where the skyline is low and well away from you
  let best = null; for (let s = 0; s < DIRS; s++) { let n = 0; while (n < DIRS && f.up[(s + n) % DIRS] < 1.3 && f.at[(s + n) % DIRS] > 900) n++; if (!best || n > best.n) best = { s, n }; }
  if (!best || best.n < 5) return null;
  // a second open side, at least 40 degrees wide and clear of the first
  let more = null; for (let s = 0; s < DIRS; s++) { let n = 0; while (n < DIRS && f.up[(s + n) % DIRS] < 1.3 && f.at[(s + n) % DIRS] > 900 && mod(s + n - best.s, DIRS) > best.n && mod(s + n - best.s, DIRS) < DIRS - 1) n++; if (n >= 4 && (!more || n > more.n)) more = { s, n }; }
  return { ...best, more }; }
const FORMS = { spur: 'on a spur, a ridge that runs downhill: the ground drops to your left and to your right', draw: 'in a draw, a small valley: the ground rises to your left and to your right', top: 'on a top: the ground falls away all round', saddle: 'in a saddle: it rises two ways and falls two ways', flat: 'on a flat: nothing near you rises or falls much', bowl: 'in a bowl: the ground rises all round' };
const fist = d => d < 2 ? 'barely above level' : d < 7 ? `${Math.round(d)}° up, about ${Math.max(1, Math.round(d / 2))} fingers at arm’s length` : d < 13 ? `${Math.round(d)}° up, about a fist at arm’s length` : `${Math.round(d)}° up, about ${['a fist and a half', 'two fists', 'two and a half fists', 'three fists', 'three and a half fists', 'four fists', 'four and a half fists', 'five fists', 'five and a half fists', 'six fists'][Math.min(9, Math.max(0, Math.round(d / 5) - 3))]} at arm’s length`;
// "to the east", or "between east and southeast" when it lies within 5 degrees of the edge between the two
const toward = b => { const o = turn(b, Math.round(mod(b, 360) / 45) * 45); return Math.abs(o) < 17.5 ? `to the ${L.dir8(b)}` : `between ${L.dir8(b - 12)} and ${L.dir8(b + 12)}`; };
const round50 = d => d < 300 ? Math.round(d / 50) * 50 : d < 1500 ? Math.round(d / 100) * 100 : Math.round(d / 500) * 500;
const far = d => d >= 1000 ? `${(round50(d) / 1000).toString()} km` : `${Math.max(50, round50(d))} m`;
const steepWord = d => d < 9 ? 'gently' : d < 18 ? 'steadily' : d < 27 ? 'steeply' : 'very steeply';

// The nearest stretch of open water that is at least 6 degrees wide, and for 5 of them half a degree tall, in the view, looked for every 1 degree.
function water(A, x, y) {
  const h0 = L.height(A, x, y) + L.EYE, hit = new Float32Array(360), tall = new Float32Array(360);
  for (let k = 0; k < 360; k++) { const sx = Math.sin(k * D), sy = Math.cos(k * D); let best = -9, wood = -9, first = 0;
    for (let i = 0; i < L.STEPS.length; i++) { const d = L.STEPS[i]; if (d > 3000) break; const X = x + sx * d, Y = y + sy * d, h = L.height(A, X, Y), t = (h - h0) / d - d * L.BEND, c = L.coverAt(A, X, Y);
      if (t > best) { best = t; if ((c & 2) && t > wood) { if (!hit[k]) { hit[k] = d; first = t; } if (d < hit[k] * 1.6 + 200) tall[k] = Math.atan(t) / D - Math.atan(first) / D; } }
      if ((c & 1) && !(c & 2) && d > 12) wood = Math.max(wood, (h + 7 - h0) / d); } } // trees in front hide it
  for (let k = 0; k < 360; k++) if (!hit[k]) for (let n = 1; n <= 5; n++) { const p = hit[mod(k - 1, 360)], q = hit[mod(k + n, 360)]; if (p && q > 0 && Math.abs(q - p) < 0.35 * p) { for (let j = 0; j < n; j++) hit[mod(k + j, 360)] = Math.max(p, q); break; } } // a knoll in front does not make two lakes
  let out = null; for (let k = 0; k < 360; k++) { if (!hit[k] || hit[mod(k - 1, 360)]) continue; const run = []; let v = 0, clear = 0; for (let n = 0; n < 360 && hit[mod(k + n, 360)]; n++) { run.push(hit[mod(k + n, 360)]); v = Math.max(v, tall[mod(k + n, 360)]); if (tall[mod(k + n, 360)] >= 0.5) clear++; }
    const m = Math.min(...run), near = run.map((d, i) => [d, i]).filter(([d]) => d < m * 1.4 + 20).map(r => r[1]), b = mod(k + (near[0] + near.at(-1)) / 2, 360); if (run.length >= 6 && v >= 0.8 && clear >= 5 && (!out || m < out.d)) { // how far round the same water reaches: on from the near part until the distance jumps
      let a = near[0], z = near.at(-1); while (a > 0 && run[a - 1] < run[a] * 1.35 + 20) a--; while (z < run.length - 1 && run[z + 1] < run[z] * 1.35 + 20) z++; out = { b, d: m, wide: run.length, from: mod(k + a, 360), to: mod(k + z, 360), reach: z - a + 1 }; } }
  return out;
}
// Clues for a place, big land first. Each: kind, text, and keep(look) which says whether another place fits it too.
function clues(A, f, { cloud = 0, x, y } = {}) {
  const c = [], t = top(f);
  if (!cloud) {
    if (t.up >= 4) { const fine = L.skyline(A, x, y, 180).up; let m = 0; for (let k = 1; k < 180; k++) if (fine[k] > fine[m]) m = k; const peak = fine[m], tol = Math.max(3, t.up * 0.3);
      // stretches of skyline within a degree of the top; a dip of less than 1.5 degrees does not part them
      const arcs = [], used = new Uint8Array(180); for (let n = 0; n < 180; n++) { const k = (m + n) % 180; if (used[k] || fine[k] < peak - 1) continue; let a = k, z = k; const go = (s, e) => { let j = e, last = e; for (let i = 0; i < 179; i++) { j = mod(j + s, 180); if (fine[j] < peak - 2.5) break; if (fine[j] >= peak - 1) last = j; } return last; }; a = go(-1, k); z = go(1, k); const w = mod(z - a, 180); for (let i = 0; i <= w; i++) used[(a + i) % 180] = 1; arcs.push({ b: mod(2 * a + w, 360), w: 2 * w }); }
      const match = (g, b) => { const u = top(g), here = sector(g, b, 20); return Math.abs(here - t.up) <= tol && (arcs.length > 1 ? u.up - here < 2.2 : Math.abs(turn(u.b, b)) <= 40 || u.up - here < 1.5); };
      const [p, q] = arcs, keep = g => g === f || arcs.slice(0, 2).every(a => match(g, a.b)), say = text => c.push({ kind: 'high', size: 'big', b: p.b, text, keep });
      if (arcs.length === 1) say(p.w >= 120 ? '' : p.w >= 34 ? `The highest ground on the skyline is a long crest, all about the same height. Its middle is ${toward(p.b)}, ${fist(peak)}.` : `The highest ground on the skyline is ${toward(p.b)}, ${fist(peak)}.`);
      else if (arcs.length === 2 && L.dir8(p.b) !== L.dir8(q.b) && p.w < 60 && q.w < 60) say(`Two places on the skyline stand highest, and about level with each other: one ${toward(p.b)}, one ${toward(q.b)}, ${fist(peak)}.`);
      else c.push({ kind: 'high', size: 'big', text: `No one top stands out. Several parts of the skyline are about equally high, ${fist(peak)}.`, keep: g => g === f || Math.abs(top(g).up - peak) <= tol });
      if (!c[0].text) c[0] = { kind: 'high', size: 'big', text: `No one top stands out. The skyline is about equally high for a third of the way round or more, ${fist(peak)}.`, keep: g => g === f || Math.abs(top(g).up - peak) <= tol }; }
    const o = low(f);
    if (o) { const mid = mod(o.s * 10 + (o.n - 1) * 5, 360), wide = o.n * 10, ks = [o, o.more].flatMap(q => q ? Array.from({ length: q.n }, (_, i) => (q.s + i) % DIRS) : []);
      c.push({ kind: 'open', size: 'big', b: mid, text: wide >= 300 ? 'You look over almost everything around you: you are high up.' : `The view is open ${toward(mid)}. For about ${Math.round(wide / 10) * 10}° of the circle you see only low, far-off land or water near eye level.${o.more && Math.abs(turn(o.more.s * 10 + (o.more.n - 1) * 5, mid)) > 45 ? ` It opens out ${toward(mod(o.more.s * 10 + (o.more.n - 1) * 5, 360))} too.` : ''}`,
        keep: g => ks.filter(k => g.up[k] < 3).length >= ks.length * 0.8 }); }
    const over = g => { let n = 0; for (const u of g.up) if (u >= 4) n++; return n; };
    if (!o && over(f) >= 30) c.push({ kind: 'closed', size: 'big', text: 'Higher ground surrounds you, or nearly.', keep: g => over(g) >= 25 });
    const lake = water(A, x, y);
    if (lake) { const w = Math.round(lake.b / 10) % DIRS, d = lake.d;
      c.push({ kind: 'water', size: 'big', b: lake.b, d, text: `The nearest water you can see is ${toward(lake.b)}, about ${far(d)} away.${lake.reach >= 40 && lake.reach < 300 && Math.abs(turn(lake.from + lake.reach / 2, lake.b)) >= 12 && L.dir8(lake.from) !== L.dir8(lake.to) ? ` It stretches from ${L.dir8(lake.from)} round to ${L.dir8(lake.to)}.` : ''}`,
        keep: g => { if (g === f) return true; for (let a = -3; a <= 3; a++) { const q = g.wet[mod(w + a, DIRS)]; if (q && q > d / 1.7 - 60 && q < d * 1.7 + 60) return true; } return false; } }); }
  }
  const firm = f.form !== 'side' && [[30, 0], [-30, 0], [0, 30], [0, -30]].filter(([a, b]) => L.form(A, x + a, y + b) === f.form).length >= 3 && [120, 210].some(r => L.form(A, x, y, r) === f.form);
  const tight = L.bow(A, x, y, 35), past = L.bow(A, x, y, 240), near = L.bow(A, x, y, 90), wide = L.bow(A, x, y, 160), sign = f.form === 'spur' ? -1 : 1;
  const plain = f.form === 'spur' || f.form === 'draw' ? Math.min(...tight.map(v => v * sign)) > 0.5 && Math.min(...past.map(v => v * sign)) > 15 && Math.min(...near.map(v => v * sign)) > 5 && Math.min(...wide.map(v => v * sign)) > Math.max(14, 0.35 * Math.max(...wide.map(v => v * sign))) : f.form === 'bowl' ? [60, 100, 160, 240].every(r => { for (let b = 0; b < 360; b += 20) if (L.height(A, x + Math.sin(b * D) * r, y + Math.cos(b * D) * r) - f.h < -1.2) return false; return true; }) : f.form === 'top' ? [30, 60, 100, 160, 240].every(r => { for (let b = 0; b < 360; b += 20) if (L.height(A, x + Math.sin(b * D) * r, y + Math.cos(b * D) * r) - f.h > 1.2) return false; return true; }) : f.form === 'saddle' ? f.deg < 7 : f.form === 'flat' ? f.deg < 5 && [40, 80, 120, 160, 250].every(r => { for (let b = 0; b < 360; b += 20) if (Math.abs(L.height(A, x + Math.sin(b * D) * r, y + Math.cos(b * D) * r) - f.h) > r * 0.1) return false; return true; }) : true; // said only when anyone standing there would agree
  if (firm && plain) c.push({ kind: 'form', size: 'small', form: f.form, text: `You are ${FORMS[f.form]}.`, keep: g => g.form === f.form });
  // which way it falls is said the way it looks: halfway between the slope underfoot and the slope of the 80 m around
  const wider = L.slope(A, x, y, 80), down = wider.deg > 3 ? mod(f.down + turn(wider.down, f.down) / 2, 360) : f.down;
  if (f.deg >= 5) { const tol = Math.max(5, f.deg * 0.35);
    c.push({ kind: 'slope', size: 'small', b: down, text: `The ground under you falls ${steepWord(f.deg)} ${toward(down).replace(/^between/, 'towards a point between')}, about ${Math.round(f.deg)}°.`,
      keep: g => g.deg > 3 && Math.abs(g.deg - f.deg) <= tol && Math.abs(turn(g.down, f.down)) <= 35 }); }
  else if (f.deg >= 3 && [15, 45].every(s => { const q = L.slope(A, x, y, s); return q.deg >= 3 && Math.abs(turn(q.down, f.down)) < 30; })) c.push({ kind: 'slope', size: 'small', b: down, text: `The ground under you is not quite level: it falls a little ${toward(down).replace(/^between/, 'towards a point between')}.`, keep: g => g.deg < 9 && (g.deg < 1.5 || Math.abs(turn(g.down, f.down)) <= 50) });
  else c.push({ kind: 'level', size: 'small', text: 'The ground under you is nearly level.', keep: g => g.deg < 6.5 });
  return c;
}
// Strike the map clue by clue. zone: list of candidate cells to begin with. Clues that say almost nothing new are dropped.
function strike(all, list, zone) {
  let left = zone.slice(); const out = [];
  for (const c of list) { const next = left.filter(i => c.keep(all[i])); if (next.length > left.length * 0.85 && out.length) continue; out.push({ ...c, left: next, share: next.length / zone.length }); left = next; }
  return { steps: out, left };
}
// the near shape, for cloud: what a person sees of the closest 300 m
function patches(cells) { const s = new Set(cells), o = []; for (const c of cells) { if (!s.has(c)) continue; const q = [c], p = []; s.delete(c); while (q.length) { const a = q.pop(); p.push(a); const X = a % M, Y = a / M | 0; for (let dx = -2; dx <= 2; dx++) for (let dy = -2; dy <= 2; dy++) { const u = X + dx, v = Y + dy; if (u < 0 || v < 0 || u >= M || v >= M) continue; const n = v * M + u; if (s.delete(n)) q.push(n); } } o.push(p); } return o.sort((a, b) => b.length - a.length); }

// How steep the ground is, every 12.5 m, whichever way you cross it.
const TOO_STEEP = 35, SLOW = 28, HM = 4 * M - 3; // degrees: no way through, and half as fast
function steepness(A) { if (A.steep) return A.steep; const o = A.steep = new Uint8Array(HM * HM); for (let j = 0; j < HM; j++) for (let i = 0; i < HM; i++) { const d = L.slope(A, -L.PLAY + 35 + i * STEP / 4, L.PLAY - 35 - j * STEP / 4, 12).deg; o[j * HM + i] = d > TOO_STEEP ? 2 : d > SLOW ? 1 : 0; } return o; }
// The same with water as no way through, for planned walks.
function barriers(A) { if (A.bars) return A.bars; const o = A.bars = Uint8Array.from(steepness(A)); for (let j = 0; j < HM; j++) for (let i = 0; i < HM; i++) if (L.coverAt(A, -L.PLAY + 35 + i * STEP / 4, L.PLAY - 35 - j * STEP / 4) & 2) o[j * HM + i] = 2; return o; }
// How many times longer a step between two places takes because the hillside is steep. Infinity: nobody would go that way. off: the first step away from the start, let off.
function rough(S, X, Y, u, v, off) { let k = 1; for (let n = 0; n <= 4; n++) { const s = S[((4 - n) * Y + n * v) * HM + (4 - n) * X + n * u]; if (s === 2 && (!off || n === 4)) return Infinity; if (s) k = 2; } return k; }
// Minutes on foot from a place to every candidate, by the quickest way over the ground (Tobler's speed, with a pack; not across water or hillsides over 35 degrees).
function walk(A, x, y, S = steepness(A)) {
  const n = M * M, t = new Float32Array(n).fill(Infinity), H = Float32Array.from({ length: n }, (_, i) => L.height(A, cx(i), cy(i))), wet = Uint8Array.from({ length: n }, (_, i) => L.coverAt(A, cx(i), cy(i)) >> 1 & 1);
  const s = cellOf(x, y), heap = [[0, s]]; t[s] = 0;
  const push = v => { let i = heap.push(v) - 1; while (i) { const p = (i - 1) >> 1; if (heap[p][0] <= v[0]) break; heap[i] = heap[p]; i = p; } heap[i] = v; };
  const pop = () => { const r = heap[0], v = heap.pop(); if (heap.length) { let i = 0; for (;;) { let c = 2 * i + 1; if (c >= heap.length) break; if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++; if (heap[c][0] >= v[0]) break; heap[i] = heap[c]; i = c; } heap[i] = v; } return r; };
  const nb = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1], [2, 1], [2, -1], [-2, 1], [-2, -1], [1, 2], [-1, 2], [1, -2], [-1, -2]];
  while (heap.length) { const [q, i] = pop(); if (q > t[i]) continue; const X = i % M, Y = i / M | 0;
    for (const [a, b] of nb) { const u = X + a, v = Y + b; if (u < 0 || v < 0 || u >= M || v >= M) continue; const j = v * M + u; if (wet[j]) continue; const d = STEP * Math.hypot(a, b), g = (H[j] - H[i]) / d; if (Math.abs(g) > 0.8) continue; const k = rough(S, X, Y, u, v, i === s); if (k > 2) continue; const w = Math.fround(q + k * d / L.walkSpeed(g)); if (w < t[j]) { t[j] = w; push([w, j]); } } }
  return t;
}
// The way walked: back from a place to the start, always to the neighbour that the quickest way came from. Points 50 m or so apart, start first.
function path(A, times, x, y, S = steepness(A)) {
  const o = [[x, y]]; let i = cellOf(x, y); for (let n = 0; n < 400 && times[i] > 0; n++) { const X = i % M, Y = i / M | 0; let b = -1, v = Infinity;
    for (let a = -2; a <= 2; a++) for (let c = -2; c <= 2; c++) { const u = X + a, w = Y + c; if ((!a && !c) || u < 0 || w < 0 || u >= M || w >= M) continue; if ((Math.abs(a) === 2 || Math.abs(c) === 2) && Math.abs(a) + Math.abs(c) !== 3) continue; const j = w * M + u; if (times[j] >= times[i]) continue; const d = STEP * Math.hypot(a, c), g = (L.height(A, cx(i), cy(i)) - L.height(A, cx(j), cy(j))) / d, t = times[j] + rough(S, u, w, X, Y, times[j] === 0) * d / L.walkSpeed(g); if (Math.abs(g) <= 0.8 && t < v) { v = t; b = j; } }
    if (b < 0) break; i = b; o.push([cx(i), cy(i), times[i]]); } o[0].push(times[cellOf(x, y)]); return o.reverse(); }
// What you would have noticed on the way: minutes, rough direction, climb and drop, streams and trails crossed.
function leg(A, from, to, times = walk(A, from.x, from.y), S = steepness(A)) {
  const way = path(A, times, to.x, to.y, S); way[0] = [from.x, from.y, 0]; return describe(A, from, to, way, times[cellOf(to.x, to.y)]);
}
function describe(A, from, to, way, end) { // way: [x, y, minutes, 1 if that piece is on a trail]
  // climb and drop from the land every 10 m along the way, from low to high point; ups and downs under 8 m don't count
  const hs = [L.height(A, from.x, from.y)]; for (let i = 1; i < way.length; i++) { const [a, b] = way[i - 1], [c, d] = way[i], n = Math.max(1, Math.ceil(Math.hypot(c - a, d - b) / 10)); for (let k = 1; k <= n; k++) hs.push(L.height(A, a + (c - a) * k / n, b + (d - b) * k / n)); }
  let up = 0, down = 0, lo = hs[0], hi = hs[0], dir = 0; // dir: 1 climbing since lo, -1 dropping since hi
  for (const h of hs) { if (dir >= 0) { if (h > hi) hi = h; else if (hi - h > 8) { if (dir) up += hi - lo; dir = -1; lo = h; continue; } } if (dir <= 0) { if (h < lo) lo = h; else if (h - lo > 8) { if (dir) down += hi - lo; dir = 1; hi = h; } } }
  if (dir > 0) up += hi - lo; else if (dir < 0) down += hi - lo;
  const cross = (lines, what) => { const o = []; for (let i = 1; i < way.length; i++) { const [a, b, t0] = way[i - 1], [c, d, t1] = way[i]; if (what === 'trail' && way[i][3]) continue; for (const l of lines) for (let k = 1; k < l.length; k++) { const [p, q] = l[k - 1], [r, s] = l[k]; if (Math.max(p, r) < Math.min(a, c) || Math.min(p, r) > Math.max(a, c) || Math.max(q, s) < Math.min(b, d) || Math.min(q, s) > Math.max(b, d)) continue;
    const w = (c - a) * (s - q) - (d - b) * (r - p); if (!w) continue; const u = ((p - a) * (s - q) - (q - b) * (r - p)) / w, v = ((p - a) * (d - b) - (q - b) * (c - a)) / w; if (u >= 0 && u < 1 && v > -1e-9 && v < 1 + 1e-9 && !(what === 'trail' && (way[i - 1][3] && u < 0.02 || way[i + 1] && way[i + 1][3] && u > 0.98))) o.push({ what, on: way[i][3] || 0, t: t0 + (t1 - t0) * u, x: a + (c - a) * u, y: b + (d - b) * u }); } } return o; };
  // walking along a line crosses it again and again: crossings less than 3 minutes apart count once
  let kept = -9; const met = [[A.streams, 'stream'], [A.dry || [], 'dry'], [A.trails, 'trail']].flatMap(([l, w]) => cross(l, w).filter(c => c.t > 1).sort((a, b) => a.t - b.t).filter((c, i, o) => { if (w !== 'trail') return !i || c.t - o[i - 1].t > 3; if (c.t - kept <= 3) return false; kept = c.t; return true; })).sort((a, b) => a.t - b.t);
  const early = cross(A.trails, 'trail').some(c => c.t > 0.15 && c.t <= 1);
  return { early, way, mins: Math.max(5, Math.round(end / 5) * 5), b: Math.round(L.bearing(from.x, from.y, to.x, to.y) / 45) * 45 % 360, up, down, met, end };
}
// Where you can be, having left a known place some minutes ago in roughly a known direction.
function zone(from, times, mins, b) {
  const o = []; for (let i = 0; i < M * M; i++) { const X = cx(i), Y = cy(i); if (times[i] < mins * 0.65 - 2 || times[i] > mins * 1.4 + 2) continue; if (Math.abs(turn(L.bearing(from.x, from.y, X, Y), b)) <= 35) o.push(i); } return o;
}
// The straight line between two places: does it cross ground too steep to walk? Metres of it over 35 degrees.
function sheer(A, a, b) { const d = Math.hypot(b.x - a.x, b.y - a.y); let n = 0; for (let t = 30; t < d - 30; t += 10) if (L.slope(A, a.x + (b.x - a.x) * t / d, a.y + (b.y - a.y) * t / d, 12).deg > TOO_STEEP) n += 10; return n; }
const everywhere = () => Array.from({ length: M * M }, (_, i) => i);
const api = { STEP, M, DIRS, cx, cy, cellOf, look, survey, top, low, clues, strike, patches, walk, path, leg, describe, barriers, zone, sheer, steepness, rough, TOO_STEEP, everywhere, water, far, fist, toward };
if (typeof module !== 'undefined') module.exports = api; else root.Clues = api;
})(typeof self !== 'undefined' ? self : this);
