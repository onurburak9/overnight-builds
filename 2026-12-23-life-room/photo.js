// A photo of paper: find the sheet, take the camera's tilt out, and leave the line on clean paper. No library, no network.
// Pictures are {w, h, d} with d = RGBA bytes. Corners go top left, top right, bottom right, bottom left, in pixels.
(function (root) {
  const cross = (a, b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]], dot = (a, b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2], dist = (a, b) => Math.hypot(a[0]-b[0], a[1]-b[1]);
  const area = q => Math.abs(q.reduce((s, p, i) => s + p[0]*q[(i+1)%q.length][1] - q[(i+1)%q.length][0]*p[1], 0)) / 2;
  const convex = q => { const s = q.map((p, i) => { const a = q[(i+1)%4], b = q[(i+2)%4]; return Math.sign((a[0]-p[0])*(b[1]-a[1]) - (a[1]-p[1])*(b[0]-a[0])); }); return s.every(x => x === s[0] && x); };
  function small(im, side) { // box-average brightness and colour at a small size
    const k = Math.max(1, Math.max(im.w, im.h) / side), w = Math.floor(im.w / k), h = Math.floor(im.h / k), g = new Float32Array(w * h), rgb = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let a = 0, e = 0, f = 0, n = 0; for (let j = Math.floor(y*k); j < Math.floor((y+1)*k); j++) for (let i = Math.floor(x*k); i < Math.floor((x+1)*k); i++) { const o = (j * im.w + i) * 4; a += im.d[o]; e += im.d[o+1]; f += im.d[o+2]; n++; } const o = y*w+x; rgb[o*3] = a / n; rgb[o*3+1] = e / n; rgb[o*3+2] = f / n; g[o] = (.3*a + .59*e + .11*f) / n; }
    return { w, h, k, g, rgb };
  }
  // straight line through points, ignoring the stragglers (torn edge, a thumb, a spiral)
  function fitLine(ps) { let use = ps, L = null; for (let r = 0; r < 6 && use.length > 3; r++) { const n = use.length, mx = use.reduce((s, p) => s + p[0], 0) / n, my = use.reduce((s, p) => s + p[1], 0) / n; let a = 0, b = 0, c = 0; for (const p of use) { a += (p[0]-mx)**2; b += (p[0]-mx)*(p[1]-my); c += (p[1]-my)**2; }
      const t = .5 * Math.atan2(2*b, a - c); L = [-Math.sin(t), Math.cos(t), 0]; L[2] = -(L[0]*mx + L[1]*my); const e = ps.map(p => Math.abs(L[0]*p[0] + L[1]*p[1] + L[2])), s = e.slice().sort((x, y) => x - y)[Math.floor(e.length * .6)]; use = ps.filter((p, i) => e[i] <= Math.max(.8, 2 * s)); } return L; }
  const meet = (l, m) => { const p = cross(l, m); return Math.abs(p[2]) < 1e-9 ? null : [p[0]/p[2], p[1]/p[2]]; };
  // The four corners of a bright sheet on something darker, or null when that isn't what the picture shows.
  function findSheet(im, least = .15) {
    const s = small(im, 240), { w, h, g, k } = s, hist = new Array(256).fill(0); for (const v of g) hist[Math.min(255, Math.round(v))]++;
    let sum = 0, all = g.length; hist.forEach((n, i) => sum += n * i); let nb = 0, sb = 0, best = -1, th = 128; for (let i = 0; i < 256; i++) { nb += hist[i]; if (!nb || nb === all) continue; sb += hist[i]*i; const v = nb * (all-nb) * (sb/nb - (sum-sb)/(all-nb))**2; if (v > best) { best = v; th = i; } }
    // many cut-offs, not one: a shadow across a pale table fools any single one. The winner is the quad whose four sides are all sharp steps from paper to table.
    const sorted = Float32Array.from(g).sort(), pct = p => sorted[Math.floor(p * (sorted.length - 1))]; let hi = null; const cuts = [th, ...[.08, .14, .2, .26, .32, .38, .44, .5, .56, .62, .68, .74, .8].map(pct)].map(t => g.map(v => v > t ? 1 : 0));
    // and by edges: soft shadows let it through, a sharp step stops it
    const jump = new Float32Array(g.length); for (let y = 1; y < h-1; y++) for (let x = 1; x < w-1; x++) { const i = y*w+x; jump[i] = Math.hypot(g[i+1] - g[i-1], g[i+w] - g[i-w]); }
    for (const t of [6, 9, 13, 18, 26]) cuts.push(jump.map(v => v < t ? 1 : 0));
    // and by colour: paper that is no brighter than its table is still another colour. Measured from the middle of the picture.
    const mid = tint(s, (x, y) => Math.abs(x / w - .5) < .2 && Math.abs(y / h - .5) < .2), far = g.map((_, i) => off(s, i, mid)); for (const t of [14, 22, 32, 45, 60]) cuts.push(far.map(v => v < t ? 1 : 0));
    for (const on of cuts) { const q = quad(s, on, least); if (!q) continue; const e = sides(s, q.q); q.edge = e.low; q.score = (e.low + .3 * e.tight) * (.7 + .3 * q.score); if (!hi || q.score > hi.score) hi = q; }
    return hi && hi.edge >= .8 ? { corners: hi.q.map(p => [Math.max(0, Math.min(im.w, (p[0] + .5) * k)), Math.max(0, Math.min(im.h, (p[1] + .5) * k))]), score: hi.score } : null;
  }
  // An open sketchbook with a dark fold gives one page. Blacken that one and look again: a second sheet counts only when it lies along a side of the
  // first, as long as that side and of the same tint. Anything else on the table is left alone.
  function nextPage(im, q) {
    const c = q.reduce((s, p) => [s[0] + p[0]/4, s[1] + p[1]/4], [0, 0]), z = q.map(p => { const L = dist(p, c), k = 1 + .006 * Math.max(im.w, im.h) / L; return [c[0] + (p[0]-c[0])*k, c[1] + (p[1]-c[1])*k]; }), d = new Uint8ClampedArray(im.d);
    for (let y = 0; y < im.h; y++) { let a = im.w, b = -1; z.forEach((p, i) => { const r = z[(i+1)%4]; if ((p[1] <= y) === (r[1] <= y)) return; const x = p[0] + (r[0]-p[0]) * (y - p[1]) / (r[1] - p[1]); a = Math.min(a, x); b = Math.max(b, x); }); for (let x = Math.max(0, Math.ceil(a)); x <= Math.min(im.w - 1, b); x++) { const o = (y * im.w + x) * 4; d[o] = d[o+1] = d[o+2] = 20; } }
    const f = findSheet({ w: im.w, h: im.h, d }, Math.min(.15, .55 * area(q) / im.w / im.h)); return f && beside(q, f.corners) != null && alike(im, q, f.corners) ? f : null;
  }
  // Every sheet the picture shows, one or two, in reading order. Pages too small to trust alone count when two of them lie side by side.
  function findSheets(im) {
    let f = findSheet(im), small = false; if (!f) { f = findSheet(im, .07); small = true; } if (!f) return []; const o = nextPage(im, f.corners); if (!o) return small ? [] : [f.corners];
    return inOrder([f.corners, o.corners]);
  }
  const inOrder = z => z.length < 2 || [2, 1].includes(beside(z[0], z[1])) ? z : [z[1], z[0]];
  // which side of q the sheet o lies along (0 top, 1 right, 2 bottom, 3 left), or null
  function beside(q, o) { for (let i = 0; i < 4; i++) { const a = q[i], b = q[(i+1)%4], c = o[(i+3)%4], d = o[(i+2)%4], L = dist(a, b), M = dist(d, c); if (dist(a, c) < .16 * L && dist(b, d) < .16 * L && M > .8 * L && M < 1.25 * L && area(o) > .45 * area(q) && area(o) < 2.2 * area(q)) return i; } return null; }
  function alike(im, q, o) { const s = small(im, 120), at = z => tint(s, (x, y) => z.every((p, i) => { const r = z[(i+1)%4]; return (r[0]-p[0])*(y*s.k-p[1]) - (r[1]-p[1])*(x*s.k-p[0]) > 0; })), a = at(q), b = at(o), sum = v => v[0] + v[1] + v[2]; return Math.hypot(...a.map((v, i) => 600 * (v / sum(a) - b[i] / sum(b)))) < 22 && (Math.min(sum(a), sum(b)) > .55 * Math.max(sum(a), sum(b)) || steady());
    // one page in shadow: then the light falls off gradually, so just left and right of the fold the two are still close
    function steady() { const i = beside(q, o), near = (z, i) => { const p = z[i], r = z[(i+1)%4], u = z[(i+3)%4], v = z[(i+2)%4], g = []; for (let t = 1; t < 20; t++) { const e = [0, 1].map(c => (p[c] + (r[c]-p[c]) * t/20) * .86 + (u[c] + (v[c]-u[c]) * t/20) * .14), k = Math.floor(e[1] / s.k) * s.w + Math.floor(e[0] / s.k); g.push(s.g[k] || 0); } return g.sort((a, b) => a - b)[12]; }; if (i == null) return false; const A = near(q, i), B = near(o, (i+2)%4); return Math.min(A, B) > .7 * Math.max(A, B) && Math.min(sum(a), sum(b)) > .4 * Math.max(sum(a), sum(b)); } }
  const off = ({ rgb }, i, c) => Math.hypot(rgb[i*3] - c[0], rgb[i*3+1] - c[1], rgb[i*3+2] - c[2]);
  // the usual colour of some part of the picture: the middle value of each channel
  function tint({ w, h, rgb }, inside) { const v = [[], [], []]; for (let y = 0; y < h; y += 3) for (let x = 0; x < w; x += 3) if (inside(x, y)) for (let c = 0; c < 3; c++) v[c].push(rgb[(y*w+x)*3+c]); return v.map(a => a.sort((p, q) => p - q)[a.length >> 1] ?? 0); }
  // how much of the weakest side is a sharp step from paper to table. Real paper curls, so the step may sit a few spots (SLACK) off the straight line.
  const SLACK = 2, HUE = 10;
  // colour with the light taken out: how far a spot's tint is from the paper's, as if both were equally bright. A shadow is no step here.
  const hue = ({ rgb }, i, c) => { const a = rgb[i*3], b = rgb[i*3+1], d = rgb[i*3+2], k = 600 / Math.max(60, a + b + d), m = 600 / Math.max(60, c[0] + c[1] + c[2]); return Math.hypot(a*k - c[0]*m, b*k - c[1]*m, d*k - c[2]*m); };
  function sides(s, z) { const { w, h, g } = s, idx = (x, y) => Math.max(0, Math.min(h-1, Math.round(y))) * w + Math.max(0, Math.min(w-1, Math.round(x))), inq = (x, y) => z.every((p, i) => { const r = z[(i+1)%4]; return (r[0]-p[0])*(y-p[1]) - (r[1]-p[1])*(x-p[0]) > 0; }), paper = tint(s, inq); let low = 1, tight = 1;
    z.forEach((p, i) => { const r = z[(i+1)%4], L = dist(p, r), n = [-(r[1]-p[1])/L, (r[0]-p[0])/L]; let on = 0, N = 40, path = new Array(2 * SLACK + 1).fill(0);
      for (let j = 0; j < N; j++) { const u = .05 + .9 * j / (N-1), x = p[0] + (r[0]-p[0])*u, y = p[1] + (r[1]-p[1])*u, at = o => idx(x + n[0]*o, y + n[1]*o);
        const step = o => { const a = at(o+2), b = at(o-2), c = at(o+5), d = at(o-5), v = g[a] - g[b]; if (v > 6 && v > 1.5 * Math.min(Math.abs(g[c] - g[a]) + Math.abs(g[b] - g[d]), 12)) return true;
          const A = hue(s, a, paper), B = hue(s, b, paper); return B - A > HUE && hue(s, c, paper) < A + 6 && hue(s, d, paper) - A > .5 * HUE; };
        // follow the edge: from one spot to the next it may wander by one, the way a curl does, not jump about
        const was = path; path = []; for (let o = -SLACK; o <= SLACK; o++) { const hit = step(o) ? 1 : 0; if (!o) on += hit; path[o + SLACK] = hit + Math.max(...[-1, 0, 1].map(e => was[o + SLACK + e] ?? 0)); } }
      const ok = Math.max(...path); low = Math.min(low, ok / N); tight = Math.min(tight, on / N); }); return { low, tight }; }
  function quad({ w, h }, on, least) {
    const lab = new Int32Array(w * h).fill(-1);
    const st = new Int32Array(on.length); let big = null; // st is both the waiting line and, at the end, the patch itself
    for (let i = 0; i < on.length; i++) { if (!on[i] || lab[i] >= 0) continue; let n = 1; st[0] = i; lab[i] = i; const go = q => { if (on[q] && lab[q] < 0) { lab[q] = i; st[n++] = q; } }; for (let t = 0; t < n; t++) { const j = st[t], x = j % w; if (x) go(j-1); if (x < w-1) go(j+1); if (j >= w) go(j-w); if (j < w*(h-1)) go(j+w); } if (!big || n > big.length) big = st.slice(0, n); }
    if (!big || big.length < least * w * h) return null;
    const row = Array.from({ length: h }, () => [w, -1]), col = Array.from({ length: w }, () => [h, -1]); for (const j of big) { const x = j % w, y = (j - x) / w; if (x < row[y][0]) row[y][0] = x; if (x > row[y][1]) row[y][1] = x; if (y < col[x][0]) col[x][0] = y; if (y > col[x][1]) col[x][1] = y; }
    // rough corners first: the outline points furthest along the four diagonals, for a few turns of the axes, biggest area wins
    const edge = []; row.forEach(([a, b], y) => b >= 0 && edge.push([a, y], [b, y])); col.forEach(([a, b], x) => b >= 0 && edge.push([x, a], [x, b])); let q = null, qa = 0;
    for (let t = -40; t <= 40; t += 5) { const c = Math.cos(t*Math.PI/180), n = Math.sin(t*Math.PI/180), far = f => edge.reduce((m, p) => f(p[0]*c + p[1]*n, p[1]*c - p[0]*n) > f(m[0]*c + m[1]*n, m[1]*c - m[0]*n) ? p : m), z = [far((x, y) => -x-y), far((x, y) => x-y), far((x, y) => x+y), far((x, y) => y-x)], a = area(z); if (a > qa) { qa = a; q = z; } }
    if (!q || qa < least * w * h || !convex(q)) return null;
    // then a line along each side, from the outline points near it
    const lines = q.map((p, i) => { const r = q[(i+1)%4], L = dist(p, r), near = edge.filter(e => { const u = ((e[0]-p[0])*(r[0]-p[0]) + (e[1]-p[1])*(r[1]-p[1])) / L / L, d = Math.abs((r[0]-p[0])*(p[1]-e[1]) - (p[0]-e[0])*(r[1]-p[1])) / L; return u > .06 && u < .94 && d < .05 * L; }); return near.length > 8 ? fitLine(near) : null; });
    if (lines.some(l => !l)) return null; const z = lines.map((l, i) => meet(lines[(i+3)%4], l)); if (z.some(p => !p || p[0] < -.06*w || p[1] < -.06*h || p[0] > 1.06*w || p[1] > 1.06*h) || !convex(z)) return null;
    if ([0, 1].some(i => { const r = dist(z[i], z[i+1]) / dist(z[i+2], z[(i+3)%4]); return r > 2.5 || r < .4; })) return null; // half a page cut off by a line across it: no camera makes one side that much longer
    // it has to look like a sheet: full of bright, dark outside, not simply the whole picture
    const E = z.map((p, i) => { const r = z[(i+1)%4], L = dist(p, r), a = (r[1]-p[1]) / L, b = (r[0]-p[0]) / L; return [-a, b, a*p[0] - b*p[1]]; }), far = (x, y) => Math.min(E[0][0]*x + E[0][1]*y + E[0][2], E[1][0]*x + E[1][1]*y + E[1][2], E[2][0]*x + E[2][1]*y + E[2][2], E[3][0]*x + E[3][1]*y + E[3][2]); let a = 0, b = 0, c = 0, e = 0; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const v = lab[y*w+x] === lab[big[0]]; const t = far(x, y); if (t > 0) { a++; if (v || !on[y*w+x]) b += v ? 1 : .75; } else if (t <= -2) { c++; if (!v) e++; } }
    if (a > .97 * w * h || c < .02 * w * h || b < .8 * a) return null; return { q: z, score: Math.min(b / a + .04, e / Math.max(1, c)) };
  }
  // eight numbers that carry four corners to four others
  function homography(from, to) { const A = []; from.forEach(([x, y], i) => { const [u, v] = to[i]; A.push([x, y, 1, 0, 0, 0, -u*x, -u*y, u], [0, 0, 0, x, y, 1, -v*x, -v*y, v]); });
    for (let i = 0; i < 8; i++) { let p = i; for (let r = i+1; r < 8; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r; [A[i], A[p]] = [A[p], A[i]]; if (Math.abs(A[i][i]) < 1e-12) return null; for (let r = 0; r < 8; r++) if (r !== i) { const f = A[r][i] / A[i][i]; for (let c = i; c < 9; c++) A[r][c] -= f * A[i][c]; } } return A.map((r, i) => r[8] / r[i]).concat(1); }
  const through = (H, [x, y]) => { const w = H[6]*x + H[7]*y + H[8]; return [(H[0]*x + H[1]*y + H[2]) / w, (H[3]*x + H[4]*y + H[5]) / w]; };
  // The sheet's real width / height, from how its corners fall in the picture (Zhang and He's whiteboard method). The lens is worked out when the
  // perspective is strong enough to show it, and taken as a phone's main camera when it isn't.
  function shape(q, w, h) {
    const [a, b, d, c] = q.map(p => [p[0] - w/2, p[1] - h/2, 1]), long = Math.max(w, h), flat = (dist(q[0], q[1]) + dist(q[3], q[2])) / (dist(q[0], q[3]) + dist(q[1], q[2])); // a TL, b TR, c BL, d BR
    const k2 = dot(cross(a, d), c) / dot(cross(b, d), c), k3 = dot(cross(a, d), b) / dot(cross(c, d), b), n2 = [0, 1, 2].map(i => k2*b[i] - a[i]), n3 = [0, 1, 2].map(i => k3*c[i] - a[i]); if (![...n2, ...n3].every(isFinite)) return flat;
    let f2 = -(n2[0]*n3[0] + n2[1]*n3[1]) / (n2[2]*n3[2]); const f = Math.sqrt(f2) / long; if (!(Math.abs(n2[2]) > .08 && Math.abs(n3[2]) > .08 && f > .55 && f < 1.6)) f2 = (.74 * long) ** 2;
    const r = Math.sqrt(((n2[0]**2 + n2[1]**2) / f2 + n2[2]**2) / ((n3[0]**2 + n3[1]**2) / f2 + n3[2]**2)); return isFinite(r) && r > .2 && r < 5 ? r : flat;
  }
  function straighten(im, q, side = 1000) {
    const r = shape(q, im.w, im.h), w = Math.round(r >= 1 ? side : side * r), h = Math.round(r >= 1 ? side / r : side), e = .004 * Math.max(w, h), H = homography([[-e, -e], [w + e, -e], [w + e, h + e], [-e, h + e]], q), d = new Uint8ClampedArray(w * h * 4); if (!H) return null;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const p = through(H, [x + .5, y + .5]), u = Math.max(0, Math.min(im.w - 1.001, p[0] - .5)), v = Math.max(0, Math.min(im.h - 1.001, p[1] - .5)), i = u | 0, j = v | 0, a = u - i, b = v - j, o = (j * im.w + i) * 4, t = (y * w + x) * 4; for (let c = 0; c < 3; c++) d[t+c] = (im.d[o+c]*(1-a) + im.d[o+4+c]*a) * (1-b) + (im.d[o+im.w*4+c]*(1-a) + im.d[o+im.w*4+4+c]*a) * b; d[t+3] = 255; }
    return { w, h, d };
  }
  // even out the light: each spot is divided by the paper's own brightness around it, so shadows go and pencil stays
  function clean(im, alone = true) { // alone: false for one page of a pair, which has no fold of its own
    const s = small(im, 150), { w, h } = s, n = 4, tmp = new Float32Array(w * h); let bg = s.g;
    // brightest nearby, then darkest of those: lines thinner than the window vanish, and a shadow's edge stays where it is
    for (const pick of [Math.max, Math.min]) for (const [sx, sy] of [[1, 0], [0, 1]]) { const to = new Float32Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let v = bg[y*w+x]; for (let o = -n; o <= n; o++) { const i = x + sx*o, j = y + sy*o; if (i >= 0 && j >= 0 && i < w && j < h) v = pick(v, bg[j*w+i]); } to[y*w+x] = v; } bg = to; }
    // shading and dark hair are islands: a shadow comes in from the rim. A dark patch that never reaches the rim is filled up to the paper round it, so it stays on the page as ink.
    { const f = new Float32Array(w * h).fill(1e9); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (!x || !y || x === w-1 || y === h-1) f[y*w+x] = bg[y*w+x]; for (let go = true, t = 0; go && t < 60; t++) { go = false; for (const s of [1, -1]) for (let k = s > 0 ? 0 : w*h-1; k >= 0 && k < w*h; k += s) { const x = k % w, y = (k - x) / w; if (!x || !y || x === w-1 || y === h-1) continue; const v = Math.max(bg[k], Math.min(f[k-1], f[k+1], f[k-w], f[k+w])); if (v < f[k]) { f[k] = v; go = true; } } } bg = f; }
    for (let r = 0; r < 1; r++) { for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let t = 0, c = 0; for (let j = Math.max(0, y-1); j <= Math.min(h-1, y+1); j++) for (let i = Math.max(0, x-1); i <= Math.min(w-1, x+1); i++) { t += bg[j*w+i]; c++; } tmp[y*w+x] = t / c; } bg.set(tmp); }
    const d = new Uint8ClampedArray(im.d.length); for (let y = 0; y < im.h; y++) for (let x = 0; x < im.w; x++) { const u = Math.max(0, Math.min(w - 1.001, (x + .5) / s.k - .5)), v = Math.max(0, Math.min(h - 1.001, (y + .5) / s.k - .5)), i = u | 0, j = v | 0, a = u - i, b = v - j, o = (y * im.w + x) * 4, l = Math.max(24, (bg[j*w+i]*(1-a) + bg[j*w+i+1]*a) * (1-b) + (bg[(j+1)*w+i]*(1-a) + bg[(j+1)*w+i+1]*a) * b);
      const e = (.3*im.d[o] + .59*im.d[o+1] + .11*im.d[o+2]) / l, t = Math.max(0, Math.min(1, (.95 - e) / .5)), q = Math.pow(t, .8); d[o] = 244 - q * 206; d[o+1] = 240 - q * 207; d[o+2] = 232 - q * 195; d[o+3] = 255; }
    const out = unrule({ w: im.w, h: im.h, d }); return alone ? unfold(out) : out;
  }
  // Both pages of a sketchbook straightened as one: the fold runs from edge to edge through the middle and would tie the drawings together. A sheet at least
  // 1.2 times as wide as the fold is long, and one dark line there from rim to rim, nowhere else: it goes back to paper.
  function unfold(im) {
    const s = small(im, 320), { w, h, g, k } = s, up = w > h, W = up ? w : h, H = up ? h : w; if (W < 1.2 * H) return im; const at = (x, y) => up ? g[y*w+x] : g[x*w+y], rows = Array.from({ length: H }, (_, y) => y), lo = Math.floor(.38 * W), hi = Math.ceil(.62 * W); let best = null;
    const hit = (x, y) => { for (let o = -1; o <= 1; o++) if (at(x + o, y) < 200) return 1; return 0; };
    for (let a = lo; a <= hi; a++) for (let b = Math.max(lo, a - 12); b <= Math.min(hi, a + 12); b++) { let n = 0; for (let y = 0; y < H; y++) { n += hit(Math.round(a + (b - a) * y / (H-1)), y); if (y - n > .07 * H) break; } if (n <= .93 * H) continue; let ink = 0; for (const y of rows) ink += 255 - at(Math.round(a + (b - a) * y / (H-1)), y); if (!best || ink > best.ink) best = { a, b, ink }; } // the darkest of them: the middle of the fold
    if (!best || best.ink < 105 * H) return im; // a hard shadow leaves a pale line of its own: not worth cutting a drawing for
    // how wide, at full size: outwards from the line until most of its length is paper again, so that a thin line takes little of a drawing with it
    const M = up ? im.h : im.w, across = up ? im.w : im.h, line = y => (best.a + (best.b - best.a) * Math.min(1, y / k / (H-1)) + .5) * k, px = (x, y) => (up ? y * im.w + x : x * im.w + y) * 4, dark = o => { let n = 0, all = 0; for (let y = 0; y < M; y += 5) { all++; if (im.d[px(Math.round(line(y)) + o, y)] < 226) n++; } return n / all; }, far = Math.ceil(.06 * across);
    const edge = d => { let last = 0; for (let o = 0; o <= far; o++) if (dark(d*o) > .25) last = o; else if (o - last > 1.5 * k) return last ? last + 1 : 0; return -1; }, l = edge(-1), r = edge(1); if (l < 0 || r < 0) return im;
    // a floor line or an axis has the figure touching it; the drawings on two pages keep off the fold. So if any stroke meets the line, it's a drawing and stays.
    const meets = (d, e) => { let run = 0; for (let y = Math.round(.03 * M); y < .97 * M; y++) { let on = true; for (let o = e + 3; o <= e + 8 && on; o++) on = im.d[px(Math.round(line(y)) + d*o, y)] < 185; run = on ? run + 1 : 0; if (run > 1) return true; } return false; }; if (meets(-1, l) || meets(1, r)) return im;
    const d = new Uint8ClampedArray(im.d); for (let y = 0; y < M; y++) { const m = Math.round(line(y)); for (let x = Math.max(0, m - l); x <= Math.min(across - 1, m + r); x++) { const o = px(x, y); d[o] = 244; d[o+1] = 240; d[o+2] = 232; } }
    return { w: im.w, h: im.h, d };
  }
  // A close photo with paper from edge to edge has no sheet to find, but its light is uneven. An export from a drawing app has the same white, or
  // another flat colour, everywhere. True only for the first: that one gains from cleaning, the other is left as it came.
  function closeUp(im) { const same = new Map(); let n = 0, most = 0; for (let i = 0; i < im.d.length; i += 4 * 37) { const k = im.d[i] << 16 | im.d[i+1] << 8 | im.d[i+2], c = (same.get(k) || 0) + 1; same.set(k, c); most = Math.max(most, c); n++; } if (most > .3 * n) return false; // no camera gives a third of the picture one exact colour
    const s = small(im, 60), { w, h, g } = s, top = []; for (let y = 0; y + 6 <= h; y += 6) for (let x = 0; x + 6 <= w; x += 6) { const v = []; for (let j = 0; j < 6; j++) for (let i = 0; i < 6; i++) v.push(g[(y+j)*w + x+i]); top.push(v.sort((a, b) => a - b)[29]); }
    top.sort((a, b) => a - b); const p = q => top[Math.round(q * (top.length - 1))], paper = tint(s, () => true); if (p(.5) < 70 || Math.max(...paper) - Math.min(...paper) > .45 * Math.max(...paper) || p(.25) < .5 * p(.9)) return false; return p(.9) - p(.1) > .035 * p(.9); }
  // does the paper's tint run out to the sides? With a table or a floor along two of them, the corners are better shown by hand.
  function fills(im) { const s = small(im, 60), { w, h, g } = s;
    const mid = tint(s, (x, y) => Math.abs(x / w - .5) < .3 && Math.abs(y / h - .5) < .3), lum = mid[0]*.3 + mid[1]*.59 + mid[2]*.11, own = i => hue(s, i, mid) < 22 && g[i] > .45 * lum; let off2 = 0;
    for (const side of [i => i, i => (h-1)*w + i, i => i*w, i => i*w + w-1].map((f, j) => { const n = j < 2 ? w : h; let c = 0; for (let i = 0; i < n; i++) if (own(f(i))) c++; return c / n; })) if (side < .5) off2++;
    return off2 < 2; }
  // Lined and squared notebooks: take the printing off the cleaned page, leave what was drawn over it. A printed line runs across most of the page, may bow
  // a little, and comes with at least five others. One long line on plain paper (a floor, a horizon) is a drawing and stays.
  function unrule(im) {
    const { w, h, d } = im, dark = new Uint8Array(w * h), k = Math.max(2, Math.round(.004 * Math.max(w, h))); // k: a printed line with its blur is thinner than this many pixels either way
    for (let i = 0; i < dark.length; i++) dark[i] = 244 - Math.min(244, d[i*4]);
    for (const [n, m, sx, sy] of [[w, h, 1, w], [h, w, w, 1]]) { // along, across, and the steps between neighbours: first the lines that run sideways, then the upright ones
      const B = 24, len = Math.floor(n / B); if (len < 6) continue; const ink = dark.slice(); // each direction looks at the page as it came: taking off the lines across leaves the upright ones in pieces
      // once the page has shown that it's printed, a second look takes the stray lines the first one lost, and the margin
      for (let look = 0; look < 2; look++) { const peaks = [];
      for (let b = 0; b < B; b++) { const f = new Float32Array(m); for (let y = 0; y < m; y++) { let c = 0; for (let x = b * len; x < (b+1) * len; x++) if (ink[x*sx + y*sy] > 7) c++; f[y] = c / len; } const p = []; for (let y = k; y < m-k; y++) { if (f[y] <= .6 || f[y-1] > .6 && f[y-1] >= f[y]) continue; let e = y; while (e < m-k && f[e+1] > .6 && f[e+1] >= f[e]) e++; let z = e; while (z < m-k && f[z+1] > .9 * f[e]) z++; if (z - e <= 2*k && f[e-k] < .6 * f[e] && f[Math.min(m-1, z+k)] < .6 * f[e]) p.push((e + z) / 2); y = z; } peaks.push(p); }
      let runs = []; for (let b = 0; b < B; b++) { const free = new Set(peaks[b]); for (const r of runs) { const [lb, ly] = r[r.length-1], back = r[Math.max(0, r.length-5)], slope = r.length > 2 ? (ly - back[1]) / (lb - back[0]) : 0, to = ly + slope * (b - lb); let best = null; for (const y of free) if (Math.abs(y - to) <= Math.max(2, .6 * k) && (best === null || Math.abs(y - to) < Math.abs(best - to))) best = y; if (best !== null) { r.push([b, best]); free.delete(best); } } for (const y of free) runs.push([[b, y]]); }
      runs = runs.filter(r => r.length >= .55 * B); if (runs.length < (look ? 1 : 6)) break;
      if (!look) { if (runs.filter(r => r[0][0] < 2 && r[r.length-1][0] > B - 3).length < .6 * runs.length) break; // printing reaches both edges; drawn steps and hatching seldom do
        const y = runs.map(r => r.reduce((t, p) => t + p[1], 0) / r.length).sort((a, b) => a - b), gaps = y.slice(1).map((v, i) => v - y[i]), g = gaps.slice().sort((a, b) => a - b)[gaps.length >> 1], even = gaps.filter(v => { const q = v / g; return Math.round(q) >= 1 && Math.abs(q - Math.round(q)) < .2; }).length; if (even < .7 * gaps.length) break; } // and is evenly spaced
      for (const r of runs) { const at = x => { const u = (x + .5) / len - .5; let i = 0; while (i < r.length - 2 && r[i+1][0] < u) i++; const [a, p] = r[i], [c, q] = r[i+1]; return p + (q - p) * Math.max(-3, Math.min(4, (u - a) / (c - a))); }, tone = []; for (let x = 0; x < n; x += 3) { const y = Math.round(at(x)); if (y >= 0 && y < m) tone.push(ink[x*sx + y*sy]); } const T = (look ? 1.8 : 1.5) * tone.sort((a, b) => a - b)[tone.length >> 1] + 14;
        for (let x = 0; x < n; x++) { const y0 = Math.round(at(x)); for (let y = Math.max(0, y0-k); y <= Math.min(m-1, y0+k); y++) { const i = x*sx + y*sy; if (ink[i] <= T) { d[i*4] = 244; d[i*4+1] = 240; d[i*4+2] = 232; ink[i] = 0; } } } } } }
    return im;
  }
  // the separate drawings on one cleaned sheet, as boxes [x, y, w, h] in pixels, in reading order
  function drawings(im) {
    const { w, h, k, g } = small(im, 160), ink = g.map(v => v < 226 ? 1 : 0), n = 3, near = new Uint8Array(w * h), lab = new Int32Array(w * h).fill(-1); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (x < 2 || y < 2 || x > w-3 || y > h-3) ink[y*w+x] = 0; else if (ink[y*w+x]) for (let j = Math.max(0, y-n); j <= Math.min(h-1, y+n); j++) for (let i = Math.max(0, x-n); i <= Math.min(w-1, x+n); i++) if ((i-x)**2 + (j-y)**2 <= n*n + 1) near[j*w+i] = 1;
    let out = []; for (let s = 0; s < near.length; s++) { if (!near[s] || lab[s] >= 0) continue; const st = [s]; lab[s] = s; let a = w, b = h, c = -1, d = -1, m = 0; while (st.length) { const j = st.pop(), x = j % w, y = (j - x) / w; if (ink[j]) { m++; a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y); } for (const [q, ok] of [[j-1, x > 0], [j+1, x < w-1], [j-w, y > 0], [j+w, y < h-1]]) if (ok && near[q] && lab[q] < 0) { lab[q] = s; st.push(q); } } out.push([a, b, c + 1, d + 1, m]); }
    const L = Math.max(w, h), big = b => Math.max(b[2]-b[0], b[3]-b[1]) > .09 * L && b[4] > 18 && !(Math.min(b[2]-b[0], b[3]-b[1]) < 4); let main = out.filter(big), rest = out.filter(b => !big(b) && b[4] > 3 && b[0] > 1 && b[1] > 1 && b[2] < w-1 && b[3] < h-1);
    const join = (a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3]), a[4] + b[4]], over = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1])) / Math.min((a[2]-a[0])*(a[3]-a[1]), (b[2]-b[0])*(b[3]-b[1]));
    for (let again = true; again;) { again = false; for (let i = 0; i < main.length && !again; i++) for (let j = i+1; j < main.length; j++) if (over(main[i], main[j]) > .6) { main[i] = join(main[i], main[j]); main.splice(j, 1); again = true; break; } }
    // a wide soft patch that runs off the page is a crease's shadow or the table, not a drawing: lines are thin, so few of their spots are ink all round
    const patch = b => { let all = 0, core = 0; for (let y = b[1]; y < b[3]; y++) for (let x = b[0]; x < b[2]; x++) { if (!ink[y*w+x]) continue; all++; let c = 1; for (let j = -1; j <= 1 && c; j++) for (let i = -1; i <= 1; i++) if (!ink[(y+j)*w+x+i]) { c = 0; break; } core += c; } return core > .15 * all; }, rim = b => b[0] < 4 || b[1] < 4 || b[2] > w-4 || b[3] > h-4;
    if (main.some(b => !rim(b))) main = main.filter(b => !rim(b) || !patch(b));
    // something small at the very edge is a thumb or a shadow
    const top = Math.max(0, ...main.map(b => Math.max(b[2]-b[0], b[3]-b[1]))); main = main.filter(b => Math.max(b[2]-b[0], b[3]-b[1]) > .45 * top || !(b[0] < 4 || b[1] < 4 || b[2] > w-4 || b[3] > h-4));
    // a loose foot or hand goes with the drawing it's closest to, if that's close
    for (const r of rest) { let bi = -1, bd = .06 * L; main.forEach((b, i) => { const d = Math.hypot(Math.max(0, b[0]-r[2], r[0]-b[2]), Math.max(0, b[1]-r[3], r[1]-b[3])); if (d < bd) { bd = d; bi = i; } }); if (bi >= 0) main[bi] = join(main[bi], r); }
    const H = main.map(b => b[3]-b[1]).sort((a, b) => a - b)[main.length >> 1] || 1; return main.sort((a, b) => Math.round((a[1]+a[3]-b[1]-b[3]) / H / 1.2) || a[0]-b[0]).map(b => { const p = 5; const x = Math.max(0, b[0]-p), y = Math.max(0, b[1]-p); return [x, y, Math.min(w, b[2]+p) - x, Math.min(h, b[3]+p) - y].map(v => Math.round(v * k)); });
  }
  const Photo = { closeUp, fills, drawings, unrule, unfold, findSheet, findSheets, inOrder, nextPage, beside, homography, through, shape, straighten, clean, area, convex };
  if (typeof module !== "undefined") module.exports = Photo; else root.Photo = Photo;
})(typeof self !== "undefined" ? self : this);
