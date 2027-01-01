// The quickest way when trails count: open ground as in clues.js but slower, plus every mapped trail as a line to walk along.
(root => {
const L = typeof module !== 'undefined' ? require('./land.js') : root.Land, C = typeof module !== 'undefined' ? require('./clues.js') : root.Clues;
const GAP = 25, JOIN = 16, ROUGH = 0.6, EDGE = L.PLAY - 40, FIND = 2; // metres between points on a trail; lines this close meet; speed off a trail against on it (Tobler); stay on the map. Getting on to a trail costs two minutes, so that it is not used for a few steps only
const inside = (x, y) => Math.abs(x) < EDGE && Math.abs(y) < EDGE;
// Points along every trail inside the square, which ones follow each other, and where lines meet.
function network(A) {
  if (A.net) return A.net; const X = [], Y = [], next = [], joint = [], line = [], grid = new Map(), key = (x, y) => Math.floor(x / 20) + ',' + Math.floor(y / 20);
  const add = (x, y, n) => { const i = X.push(x) - 1; Y.push(y); next.push([]); joint.push([]); line.push(n); const k = key(x, y); grid.has(k) ? grid.get(k).push(i) : grid.set(k, [i]); return i; };
  A.trails.forEach((l, n) => { let last = -1; for (let i = 1; i < l.length; i++) { const [a, b] = l[i - 1], [c, d] = l[i], q = Math.hypot(c - a, d - b), m = Math.max(1, Math.ceil(q / GAP)); for (let k = i > 1 ? 1 : 0; k <= m; k++) { const x = a + (c - a) * k / m, y = b + (d - b) * k / m; if (!inside(x, y)) { last = -1; continue; } const j = add(x, y, n); if (last >= 0) { next[last].push(j); next[j].push(last); } last = j; } } });
  const close = (x, y, r) => { const o = [], gx = Math.floor(x / 20), gy = Math.floor(y / 20), s = Math.ceil(r / 20); for (let a = -s; a <= s; a++) for (let b = -s; b <= s; b++) for (const j of grid.get((gx + a) + ',' + (gy + b)) || []) if (Math.hypot(X[j] - x, Y[j] - y) <= r) o.push(j); return o; };
  for (let i = 0; i < X.length; i++) for (const j of close(X[i], Y[i], JOIN)) if (line[j] !== line[i]) joint[i].push(j);
  return A.net = { X, Y, next, joint, line, close };
}
// Is a point on a trail a real junction? Count the separate ways out of it that go on for 40 m or more.
function ways(N, i) {
  const all = new Set([i]), q = [i], lines = () => new Set([...all].map(a => N.line[a])); // two trails may run side by side for a few metres before a third one joins them
  while (q.length) { const c = q.pop(), have = lines(); for (const j of [...N.joint[c], ...(N.joint[i].length ? N.next[c].filter(k => N.joint[k].some(m => !have.has(N.line[m]))) : [])]) if (!all.has(j) && Math.hypot(N.X[j] - N.X[i], N.Y[j] - N.Y[i]) < 30) { all.add(j); q.push(j); } }
  const out = []; for (const a of all) for (let b of N.next[a]) { if (all.has(b)) continue; let was = a, d = 0, hop = 0; while (Math.hypot(N.X[b] - N.X[i], N.Y[b] - N.Y[i]) < 40 && hop++ < 12) { const on = N.next[b].find(c => c !== was); if (on === undefined) break; was = b; b = on; }
    d = Math.hypot(N.X[b] - N.X[i], N.Y[b] - N.Y[i]); if (d >= 40) { const g = L.bearing(N.X[i], N.Y[i], N.X[b], N.Y[b]); if (!out.some(o => Math.abs(L.turn(o.b, g)) < 20)) out.push({ b: g, a, to: b }); } }
  return out;
}
// Minutes from one place to another with trails, and the way: [x, y, minutes, 1 on a trail]. fromTo: {x, y} each.
function route(A, from, to) {
  const M = C.M, n = M * M, N = network(A), S = C.barriers(A), size = n + N.X.length, t = new Float64Array(size).fill(Infinity), prev = new Int32Array(size).fill(-1), on = new Uint8Array(size);
  const H = A.cellH || (A.cellH = Float32Array.from({ length: n }, (_, i) => L.height(A, C.cx(i), C.cy(i)))), wet = A.cellWet || (A.cellWet = Uint8Array.from({ length: n }, (_, i) => L.coverAt(A, C.cx(i), C.cy(i)) >> 1 & 1)), h = N.h || (N.h = N.X.map((x, i) => L.height(A, x, N.Y[i])));
  const s = C.cellOf(from.x, from.y), goal = C.cellOf(to.x, to.y), heap = [[0, s]]; t[s] = 0;
  const push = v => { let i = heap.push(v) - 1; while (i) { const p = (i - 1) >> 1; if (heap[p][0] <= v[0]) break; heap[i] = heap[p]; i = p; } heap[i] = v; };
  const pop = () => { const r = heap[0], v = heap.pop(); if (heap.length) { let i = 0; for (;;) { let c = 2 * i + 1; if (c >= heap.length) break; if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++; if (heap[c][0] >= v[0]) break; heap[i] = heap[c]; i = c; } heap[i] = v; } return r; };
  const nb = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1], [2, 1], [2, -1], [-2, 1], [-2, -1], [1, 2], [-1, 2], [1, -2], [-1, -2]];
  const try1 = (i, j, w, trail) => { const v = t[i] + w; if (v < t[j] - 1e-9) { t[j] = v; prev[j] = i; on[j] = trail; push([v, j]); } };
  const spot = i => i < n ? [C.cx(i), C.cy(i), H[i]] : [N.X[i - n], N.Y[i - n], h[i - n]];
  const clear = (a, b) => { const d = Math.hypot(b[0] - a[0], b[1] - a[1]), m = Math.ceil(d / 12); for (let k = 0; k <= m; k++) { const x = a[0] + (b[0] - a[0]) * k / m, y = a[1] + (b[1] - a[1]) * k / m; if (L.coverAt(A, x, y) & 2 || L.slope(A, x, y, 12).deg > C.TOO_STEEP) return false; } return true; };
  const pace = (a, b, lim) => { const d = Math.hypot(b[0] - a[0], b[1] - a[1]); if (!d) return 0; const g = (b[2] - a[2]) / d; return d / L.walkSpeed(Math.max(-lim, Math.min(lim, g))); };
  const links = N.links || (N.links = new Map()), ends = j => { if (links.has(j)) return links.get(j); const p = spot(n + j), o = [], c = C.cellOf(p[0], p[1]), u = c % M, v = c / M | 0; for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) { if (u + a < 0 || v + b < 0 || u + a >= M || v + b >= M) continue; const k = (v + b) * M + u + a, q = spot(k); if (!wet[k] && Math.hypot(q[0] - p[0], q[1] - p[1]) < 50 && clear(p, q)) o.push(k); } links.set(j, o); return o; };
  if (!N.back) { N.back = new Map(); for (let j = 0; j < N.X.length; j++) for (const k of ends(j)) N.back.has(k) ? N.back.get(k).push(j) : N.back.set(k, [j]); }
  // setting out from a trail, or ending on one, needs no detour by the grid
  const F = [from.x, from.y, L.height(A, from.x, from.y)], Z = [to.x, to.y, L.height(A, to.x, to.y)], last = new Set(N.close(to.x, to.y, 50).filter(j => clear(spot(n + j), Z)));
  for (const j of N.close(from.x, from.y, 50)) if (clear(F, spot(n + j))) try1(s, n + j, (Math.hypot(F[0] - N.X[j], F[1] - N.Y[j]) < 30 ? 0 : FIND) + pace(F, spot(n + j), 0.8) / ROUGH, 0);
  while (heap.length) { const [q, i] = pop(); if (q > t[i]) continue; if (i === goal) break;
    if (i < n) { const X = i % M, Y = i / M | 0;
      for (const [a, b] of nb) { const u = X + a, v = Y + b; if (u < 0 || v < 0 || u >= M || v >= M) continue; const j = v * M + u; if (wet[j]) continue; const d = C.STEP * Math.hypot(a, b), g = (H[j] - H[i]) / d; if (Math.abs(g) > 0.8) continue; const k = C.rough(S, X, Y, u, v, i === s); if (k > 2) continue; try1(i, j, k * d / L.walkSpeed(g) / ROUGH, 0); }
      for (const j of N.back.get(i) || []) try1(i, n + j, FIND + pace(spot(i), spot(n + j), 0.8) / ROUGH, 0);
    } else { const j = i - n; if (last.has(j)) try1(i, goal, pace(spot(i), Z, 0.8) / ROUGH, 0); for (const k of N.next[j]) try1(i, n + k, pace(spot(i), spot(n + k), 0.4), 1); for (const k of N.joint[j]) try1(i, n + k, pace(spot(i), spot(n + k), 0.1), 1); for (const k of ends(j)) try1(i, k, pace(spot(i), spot(k), 0.8) / ROUGH, 0); } }
  if (!Number.isFinite(t[goal])) return null;
  const ids = []; for (let i = goal; i >= 0; i = prev[i]) ids.push(i); ids.reverse();
  const way = ids.map(i => { const [x, y] = spot(i); return [x, y, t[i], on[i], i < n ? -1 : i - n]; }); way[0] = [from.x, from.y, 0, 0, -1]; way.at(-1)[0] = to.x; way.at(-1)[1] = to.y;
  let by = 0, off = 0; for (let i = 1; i < way.length; i++) { const d = way[i][2] - way[i - 1][2]; way[i][3] ? by += d : off += d; }
  return { way, end: t[goal], by, off, turns: turns(A, N, way) };
}
// How far the trail itself swings just past a place on the way, in degrees, right positive. null: it ends there.
function bends(N, way, i) {
  let a = i; while (a > 0 && way[a][3] && Math.hypot(way[a][0] - way[i][0], way[a][1] - way[i][1]) < 20) a--; const seen = new Set(way.slice(Math.max(0, a - 2), i + 1).map(p => p[4])), inn = L.bearing(way[a][0], way[a][1], way[i][0], way[i][1]); let at = way[i][4], head = inn, n = 0; if (at < 0 || a === i) return 0;
  let most = 0;
  for (; n < 12 && Math.hypot(N.X[at] - way[i][0], N.Y[at] - way[i][1]) < 85; n++) { const from = at, go = [from, ...N.joint[from]].flatMap(k => N.next[k]).filter(k => !seen.has(k) && Math.hypot(N.X[k] - N.X[from], N.Y[k] - N.Y[from]) > 3).map(k => ({ k, g: L.bearing(N.X[from], N.Y[from], N.X[k], N.Y[k]) })).sort((p, q) => Math.abs(L.turn(p.g, head)) - Math.abs(L.turn(q.g, head)))[0]; if (!go) break; for (const k of N.joint[from]) seen.add(k); seen.add(go.k); at = go.k; head = go.g; const s = L.turn(L.bearing(way[i][0], way[i][1], N.X[at], N.Y[at]), inn); if (Math.hypot(N.X[at] - way[i][0], N.Y[at] - way[i][1]) > 60 && Math.abs(s) > Math.abs(most)) most = s; }
  return n ? most : null;
}
// Which way to go at a junction. v: how far your trail turns, right positive. rest: the same for the others.
function side(v, rest) {
  const s = v < 0 ? 'left' : 'right';
  if (Math.abs(v) < 25) { const near = rest.filter(r => Math.abs(r) < 55), l = near.some(r => r < v), r = near.some(r => r > v); return l && r ? 'take the middle one' : l ? 'keep right' : r ? 'keep left' : ''; }
  const same = rest.filter(r => Math.abs(r) > 15 && r < 0 === v < 0); if (!same.length) return Math.abs(v) > 120 ? `turn sharp ${s}` : (Math.abs(v) > 60 ? 'turn ' : 'bear ') + s;
  const less = same.some(r => Math.abs(r) < Math.abs(v)), more = same.some(r => Math.abs(r) > Math.abs(v)); return less && more ? `take the middle one of the trails to the ${s}` : less ? `take the sharper ${s}` : `take the gentler ${s}`;
}
// Where you have to do something: get on a trail, turn at a junction, leave the trail. And junctions you go straight over.
function turns(A, N, way) {
  const o = [], back = (i, s, r) => { let j = i; while (way[j + s] && Math.hypot(way[j][0] - way[i][0], way[j][1] - way[i][1]) < r) { if (s > 0 ? !way[j + 1][3] : !way[j][3]) break; j += s; } return way[j]; };
  for (let i = 1; i < way.length; i++) { const p = way[i], on = p[3], go = way[i + 1] && way[i + 1][3];
    if (!on && go) { const q = back(i, 1, 60); let a = i; while (a > 0 && !way[a - 1][3] && Math.hypot(way[a][0] - p[0], way[a][1] - p[1]) < 90) a--; const b = L.bearing(p[0], p[1], q[0], q[1]); o.push({ t: p[2], x: p[0], y: p[1], what: 'join', b, turn: a < i ? L.turn(b, L.bearing(way[a][0], way[a][1], p[0], p[1])) : 0 }); }
    else if (on && !go && i < way.length - 1) { if (way.at(-1)[2] - p[2] < 2) continue; const q = way[Math.min(way.length - 1, i + 2)]; o.push({ t: p[2], x: p[0], y: p[1], what: 'leave', b: L.bearing(p[0], p[1], q[0], q[1]), at: ways(N, p[4]).length > 2, bend: bends(N, way, i) }); }
    else if (on && go) { const w = ways(N, p[4]); if (w.length < 3) continue; const a = back(i, -1, 40), q = back(i, 1, 40); if (a === p || q === p) continue; const inn = L.bearing(a[0], a[1], p[0], p[1]), out = L.bearing(p[0], p[1], q[0], q[1]), v = L.turn(out, inn); const last = o.at(-1);
      const nearest = g => w.map(k => k.b).sort((p, q) => Math.abs(L.turn(p, g)) - Math.abs(L.turn(q, g)))[0], came = nearest(inn + 180), mine = nearest(out); // the trail you came by and the one you take are not among the others, also when they bend close to the junction
      const rest = w.map(k => k.b).filter(b => Math.abs(L.turn(b, out)) > 20 && Math.abs(L.turn(b, inn + 180)) > 20 && !(b === came && Math.abs(L.turn(b, inn + 180)) < 45) && !(b === mine && Math.abs(L.turn(b, out)) < 45)).map(b => L.turn(b, inn));
      const c = { t: p[2], x: p[0], y: p[1], what: 'fork', b: out, far: L.bearing(p[0], p[1], ...back(i, 1, 110)), turn: v, side: side(v, rest), ways: w.length }; if (last && last.what === 'fork' && Math.hypot(last.x - p[0], last.y - p[1]) < 45) { if (Math.abs(v) > Math.abs(last.turn)) o[o.length - 1] = c; } else o.push(c); } }
  return o;
}
// Past the end, if the walk ends beside a trail and you stayed on it: the first thing within 400 m that tells you.
function beyond(A, way) {
  const N = network(A); let i = way.length - 1; while (i > 0 && !way[i][3]) i--; if (!i || Math.hypot(way[i][0] - way.at(-1)[0], way[i][1] - way.at(-1)[1]) > 75) return null;
  let at = way[i][4], k0 = i, d = 0; while (k0 > 0 && way[k0 - 1][4] >= 0 && Math.hypot(way[k0][0] - way[i][0], way[k0][1] - way[i][1]) < 25) k0--; const was = k0 < i ? way[k0][4] : -1; let head = was >= 0 ? L.bearing(N.X[was], N.Y[was], N.X[at], N.Y[at]) : null; const seen = new Set([...way.slice(k0, i + 1).map(p => p[4]), at]), hit = (a, b) => A.streams.some(l => { for (let k = 1; k < l.length; k++) { const [p, q] = l[k - 1], [r, s] = l[k], w = (b[0] - a[0]) * (s - q) - (b[1] - a[1]) * (r - p); if (!w) continue; const u = ((p - a[0]) * (s - q) - (q - a[1]) * (r - p)) / w, v = ((p - a[0]) * (b[1] - a[1]) - (q - a[1]) * (b[0] - a[0])) / w; if (u >= 0 && u < 1 && v >= 0 && v < 1) return true; } return false; });
  while (d < 400) { const on = [...N.next[at], ...N.joint[at].flatMap(j => N.next[j])].filter(j => !seen.has(j) && Math.hypot(N.X[j] - N.X[at], N.Y[j] - N.Y[at]) > 5).map(j => ({ j, g: L.bearing(N.X[at], N.Y[at], N.X[j], N.Y[j]) })).sort((a, b) => head === null ? 0 : Math.abs(L.turn(a.g, head)) - Math.abs(L.turn(b.g, head)))[0];
    if (!on || head !== null && Math.abs(L.turn(on.g, head)) > 130 && !N.next[at].includes(on.j)) { const edge = Math.max(Math.abs(N.X[at]), Math.abs(N.Y[at])) > EDGE - 60; return { d, t: edge || d < 25 ? '' : 'end' }; }
    const p = [N.X[at], N.Y[at]]; d += Math.hypot(N.X[on.j] - p[0], N.Y[on.j] - p[1]); for (const j of N.joint[at]) seen.add(j); seen.add(on.j); at = on.j; head = on.g;
    if (d > 25) { if (hit(p, [N.X[at], N.Y[at]])) return { d, t: 'stream', x: N.X[at], y: N.Y[at] }; if (ways(N, at).length > 2) return { d, t: 'fork', x: N.X[at], y: N.Y[at] }; } }
  return { d, t: '' };
}
const api = { beyond, side, network, ways, route, ROUGH, GAP };
if (typeof module !== 'undefined') module.exports = api; else root.Trails = api;
})(typeof self !== 'undefined' ? self : this);
