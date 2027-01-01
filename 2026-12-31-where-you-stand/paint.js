// Draws the land: an ink-and-wash view from a place, and the contour map of the square.
(function (root) {
'use strict';
const L = typeof module !== 'undefined' ? require('./land.js') : root.Land;
const D = Math.PI / 180;
const hash = (a, b) => { let n = Math.imul(a | 0, 374761393) + Math.imul(b | 0, 668265263); n = Math.imul(n ^ (n >>> 13), 1274126177); return ((n ^ (n >>> 16)) >>> 0) / 4294967296; };
const mix = (a, b, t) => a + (b - a) * t;
function noise(x, y) { const i = Math.floor(x), j = Math.floor(y), u = x - i, v = y - j, s = u * u * (3 - 2 * u), t = v * v * (3 - 2 * v);
  return mix(mix(hash(i, j), hash(i + 1, j), s), mix(hash(i, j + 1), hash(i + 1, j + 1), s), t); }
const DAY = { sky0: [118, 168, 196], sky1: [238, 236, 220], haze: [188, 208, 214], lit: [226, 200, 142], shade: [104, 92, 92], woodLit: [122, 142, 78], woodShade: [44, 66, 58], water: [70, 128, 150], ink: [38, 34, 40], rock: [206, 198, 186] };

// sky wash that joins up where north meets north
const sky = (b, r) => { const t = b / 360; return noise(b / 9, r) * (1 - t) + noise(b / 9 - 40, r) * t; };

// The sun of a mid-afternoon in October: from the southwest, 34 degrees up.
const SUN = (() => { const b = 232 * D, e = 34 * D; return [Math.sin(b) * Math.cos(e), Math.cos(b) * Math.cos(e), Math.sin(e)]; })();

// Returns RGBA bytes for panorama P. cloud: metres you can see through it, or 0. lines: feet between contour lines drawn on the land, or 0.
function view(A, P, { cloud = 0, lines = 0, pal = DAY } = {}) {
  const { w, h, ppd, dist, b0 } = P, a0 = b0 * ppd, out = new Uint8ClampedArray(w * h * 4), elev = lines ? new Float32Array(w * h) : null;
  const foot = L.coverAt(A, P.x, P.y);
  for (let c = 0; c < w; c++) {
    const b = (b0 + (c + 0.5) / ppd) * D, sx = Math.sin(b), sy = Math.cos(b);
    for (let r = 0; r < h; r++) {
      const q = r * w + c, d = dist[q], k = 4 * q; let R, G, B;
      if (!d) {
        const t = Math.min(1, Math.max(0, (r + 0.5) / (P.top * ppd))) ** 1.5;
        const wob = (sky((a0 + c) / ppd, r / ppd / 3.2) - 0.5) * 16 * (1 - t * 0.5);
        R = mix(pal.sky0[0], pal.sky1[0], t) + wob; G = mix(pal.sky0[1], pal.sky1[1], t) + wob; B = mix(pal.sky0[2], pal.sky1[2], t) + wob * 0.7;
        if (cloud) { R = 226; G = 229; B = 228; }
      } else {
        const x = P.x + sx * d, y = P.y + sy * d;
        const s = Math.max(10, Math.min(60, d * 0.008)), g = L.slope(A, x, y, s), n = 1 / Math.sqrt(1 + g.gx * g.gx + g.gy * g.gy);
        const lam = Math.max(0, (-g.gx * SUN[0] - g.gy * SUN[1] + SUN[2]) * n), t = Math.min(1, Math.max(0, lam * 1.28 - 0.08)) * (cloud ? 0.15 : 1) + (cloud ? 0.5 : 0);
        const jx = (noise(x / 9, y / 9) - 0.5) * 22, jy = (noise(x / 9 + 50, y / 9) - 0.5) * 22, c0 = L.coverSoft(A, x, y), cov = d < 9 ? foot : (c0 & 2) | (L.coverSoft(A, x + jx * 0.7, y + jy * 0.7) & 1), steep = Math.min(1, Math.max(0, (Math.hypot(g.gx, g.gy) - 0.55) / 0.5));
        const grain = noise(x / 14, y / 14), fine = d < 400 ? noise(x / 1.1, y / 1.1) : 0.5;
        let lit = pal.lit, sh = pal.shade;
        if (cov & 1) { lit = pal.woodLit; sh = pal.woodShade; }
        R = mix(sh[0], lit[0], t); G = mix(sh[1], lit[1], t); B = mix(sh[2], lit[2], t);
        if (!(cov & 1)) { R = mix(R, mix(sh[0], pal.rock[0], t), steep); G = mix(G, mix(sh[1], pal.rock[1], t), steep); B = mix(B, mix(sh[2], pal.rock[2], t), steep); }
        const v = ((cov & 1 ? 34 : 18) * (grain - 0.5) + 20 * (fine - 0.5)); R += v; G += v; B += v;
        if (cov & 2) { const z = (noise(x / 40, y / 9) - 0.5) * 16; R = pal.water[0] + z; G = pal.water[1] + z; B = pal.water[2] + z; }
        const f = cloud ? 1 - Math.exp(-((d / cloud) ** 2.2)) : 1 - Math.exp(-d / 17000), H = cloud ? [226, 229, 228] : pal.haze;
        R = mix(R, H[0], f); G = mix(G, H[1], f); B = mix(B, H[2], f);
        if (cloud) { const m = 0.3 * R + 0.59 * G + 0.11 * B; R = mix(R, m, 0.45); G = mix(G, m, 0.45); B = mix(B, m * 1.03, 0.45); }
        if (lines) elev[q] = L.height(A, x, y) / 0.3048;
      }
      out[k] = R; out[k + 1] = G; out[k + 2] = B; out[k + 3] = 255;
    }
  }
  // ink where nearer ground stands in front of further ground or sky
  const thick = Math.max(1, Math.round(ppd / 7));
  for (let c = 0; c < w; c++) for (let r = 1; r < h; r++) {
    const d = dist[r * w + c], u = dist[(r - 1) * w + c]; if (!d) continue;
    const gap = u ? (u - d) / d : 9; if (gap < 0.07 || (u && u - d < 12)) continue;
    const fade = cloud ? Math.exp(-((d / cloud) ** 2.2)) : Math.exp(-d / 22000), wob = 0.72 + 0.5 * noise((a0 + c) / ppd / 1.4, r / ppd);
    const a = Math.min(1, (u ? 0.25 + gap * 0.9 : 0.95) * fade * wob), tk = d < 1500 && gap > 0.5 ? thick + 1 : thick;
    for (let z = 0; z < tk && r + z < h; z++) { const k = 4 * ((r + z) * w + c), f = a * (z === tk - 1 && tk > 1 ? 0.55 : 1); for (let i = 0; i < 3; i++) out[k + i] = mix(out[k + i], pal.ink[i], f); }
  }
  if (lines) for (let c = 0; c < w; c++) for (let r = 0; r < h - 1; r++) {
    const q = r * w + c, a = elev[q], b2 = elev[q + w], c1 = Math.min(w - 1, c + 1), b3 = elev[r * w + c1]; if (!dist[q] || dist[q] > 9000) continue;
    const near = (x) => dist[x] && Math.abs(dist[x] - dist[q]) < dist[q] * 0.06 + 3;
    const n = Math.floor(a / lines), m = near(q + w) ? Math.floor(b2 / lines) : n, o = near(r * w + c1) ? Math.floor(b3 / lines) : n;
    if (m !== n || o !== n) { const idx = Math.max(n, m, o) % 5 === 0, k = 4 * q, f = (idx ? 0.95 : 0.55) * Math.exp(-dist[q] / 9000); if (Math.abs(m - n) > 1 && !idx) continue; out[k] = mix(out[k], 190, f); out[k + 1] = mix(out[k + 1], 52, f); out[k + 2] = mix(out[k + 2], 24, f); }
  }
  return out;
}

// Contour lines of the square (and a little beyond) as line pieces: {step, pieces: Map level -> Float32Array of x1,y1,x2,y2}
function contours(A, step = 40, half = L.PLAY + 100) {
  const res = L.NEAR, n = Math.round(2 * half / res), z = new Float32Array((n + 1) * (n + 1));
  for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) {
    const v = L.height(A, -half + i * res, half - j * res) / 0.3048; z[j * (n + 1) + i] = Math.abs(v / step - Math.round(v / step)) < 1e-5 ? v + 0.01 : v; }
  const lev = new Map();
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const a = z[j * (n + 1) + i], b = z[j * (n + 1) + i + 1], c = z[(j + 1) * (n + 1) + i + 1], d = z[(j + 1) * (n + 1) + i];
    const lo = Math.ceil(Math.min(a, b, c, d) / step), hi = Math.floor(Math.max(a, b, c, d) / step);
    for (let k = Math.max(1, lo); k <= hi; k++) { // the sea has no contour of its own
      const v = k * step, p = [], X = -half + i * res, Y = half - j * res;
      if ((a < v) !== (b < v)) p.push(X + res * (v - a) / (b - a), Y);
      if ((b < v) !== (c < v)) p.push(X + res, Y - res * (v - b) / (c - b));
      if ((d < v) !== (c < v)) p.push(X + res * (v - d) / (c - d), Y - res);
      if ((a < v) !== (d < v)) p.push(X, Y - res * (v - a) / (d - a));
      if (p.length < 4) continue;
      if (!lev.has(k)) lev.set(k, []);
      const o = lev.get(k);
      if (p.length === 4) o.push(p[0], p[1], p[2], p[3]);
      else { const mid = (a + b + c + d) / 4 >= v; if ((a >= v) === mid) o.push(p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7]); else o.push(p[0], p[1], p[6], p[7], p[2], p[3], p[4], p[5]); }
    }
  }
  return { step, lev };
}
// Small things that give size to the land: trees where the map shows woodland, grass and stones near the feet.
// ctx draws on a canvas the size of P. Trees are drawn from far to near and only where the ground they stand on can be seen.
function sprinkle(ctx, A, P, { cloud = 0, tree = 'pine', pal = DAY } = {}) {
  const { w, h, ppd, dist, top, b0, span } = P, h0 = L.height(A, P.x, P.y) + (P.eye || L.EYE), all = [], pad = 27;
  const put = (x, y, kind, cell) => {
    const dx = x - P.x, dy = y - P.y, d = Math.hypot(dx, dy); if (d < 1.5) return;
    let b = L.mod(Math.atan2(dx, dy) / D - b0, 360); if (b > 180 + span / 2) b -= 360; if (b < -pad || b > span + pad) return;
    const a = Math.atan((L.height(A, x, y) - h0) / d - d * L.BEND) / D, c = b * ppd, r = (top - a) * ppd; if (r < 0 || r > h + 40) return;
    const q = dist[Math.min(h - 1, Math.max(0, Math.round(r) + 1)) * w + Math.min(w - 1, Math.max(0, Math.round(c)))]; const half = kind === 'tree' ? 8 * ppd / D / d : 0, edge = span < 360 && (c - half < 0 || c + half > w);
    // a tree that crosses the edge of this strip is judged by a sight line, so the strip beside it says the same
    if (edge ? !L.seen(A, P.x, P.y, x, y, 0.6, P.eye || L.EYE) : !q || q < d * 0.9 - (d > 25 ? 6 : 1.5)) return;
    all.push({ c, r, d, kind, z: hash(cell, 7), tone: hash(cell, 3), k: ppd / D / d });
  };
  const R = cloud ? cloud * 1.5 : 3200;
  for (const [cell, lo, hi] of [[17, 15, 700], [26, 700, 1500], [42, 1500, R]]) {
    const H = Math.min(hi, R); if (lo >= H) continue; const i0 = Math.floor((P.x - H) / cell), i1 = Math.ceil((P.x + H) / cell), j0 = Math.floor((P.y - H) / cell), j1 = Math.ceil((P.y + H) / cell);
    for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) { const x = (i + hash(i, j)) * cell, y = (j + hash(j, i + 9)) * cell, d = Math.hypot(x - P.x, y - P.y); if (d < lo || d >= H) continue;
      const c = L.coverAt(A, x, y); if ((c & 1) && !(c & 2)) put(x, y, 'tree', i * 7919 + j); }
  }
  if (!(P.eye > 5)) for (let i = -24; i <= 24; i++) for (let j = -24; j <= 24; j++) { const x = (Math.round(P.x / 1.4) + i + hash(i, j)) * 1.4, y = (Math.round(P.y / 1.4) + j + hash(j, i)) * 1.4; if (!(L.coverAt(A, x, y) & 2) && hash(i * 31, j * 17) < 0.55) put(x, y, hash(i, j * 3) < 0.13 ? 'stone' : 'tuft', i * 101 + j); }
  all.sort((a, b) => b.d - a.d); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  for (const o of all) {
    const f = cloud ? Math.exp(-((o.d / cloud) ** 2.2)) : Math.exp(-o.d / 9000), H = (o.kind === 'tree' ? (tree === 'pine' ? 13 : 8) * (0.6 + 0.8 * o.z) : o.kind === 'stone' ? 0.1 + o.z * 0.22 : 0.2 + o.z * 0.25) * o.k, x = o.c, y = o.r; if (f < 0.05) continue;
    ctx.globalAlpha = Math.min(1, f);
    if (o.kind === 'tree') {
      const g = pal.woodShade, l = pal.woodLit, m = 0.25 + 0.4 * o.tone; ctx.fillStyle = `rgb(${mix(g[0], l[0], m)},${mix(g[1], l[1], m)},${mix(g[2], l[2], m)})`;
      ctx.beginPath();
      if (tree === 'pine') { const W = H * 0.24; if (H < 9) { ctx.moveTo(x - W, y); ctx.lineTo(x, y - H); ctx.lineTo(x + W, y); } else { ctx.moveTo(x, y - H); for (let n = 1; n <= 4; n++) { ctx.lineTo(x + W * n / 4, y - H * (1 - n / 4.6)); ctx.lineTo(x + W * (n / 4 - 0.14), y - H * (1.02 - n / 4.6)); } ctx.lineTo(x + H * 0.03, y - H * 0.1); ctx.lineTo(x + H * 0.03, y); ctx.lineTo(x - H * 0.03, y); ctx.lineTo(x - H * 0.03, y - H * 0.1); for (let n = 4; n >= 1; n--) { ctx.lineTo(x - W * (n / 4 - 0.14), y - H * (1.02 - n / 4.6)); ctx.lineTo(x - W * n / 4, y - H * (1 - n / 4.6)); } } ctx.closePath(); }
      else { const W = H * 0.62; ctx.moveTo(x - H * 0.04, y); ctx.lineTo(x - H * 0.04, y - H * 0.3); ctx.bezierCurveTo(x - W, y - H * 0.2, x - W, y - H * 0.8, x - W * 0.35, y - H * 0.85); ctx.bezierCurveTo(x - W * 0.2, y - H * 1.05, x + W * 0.35, y - H * 1.05, x + W * 0.45, y - H * 0.8); ctx.bezierCurveTo(x + W, y - H * 0.75, x + W, y - H * 0.25, x + H * 0.04, y - H * 0.3); ctx.lineTo(x + H * 0.04, y); ctx.closePath(); }
      ctx.fill(); if (H > 7) { ctx.strokeStyle = `rgba(${pal.ink},.75)`; ctx.lineWidth = Math.min(1.6, 0.5 + H / 60); ctx.stroke(); }
    } else if (o.kind === 'stone') { const W = H * 1.1; ctx.beginPath(); ctx.moveTo(x - W, y); ctx.lineTo(x - W * 0.7, y - H * 0.8); ctx.lineTo(x + W * 0.1, y - H); ctx.lineTo(x + W * 0.8, y - H * 0.5); ctx.lineTo(x + W, y); ctx.closePath(); ctx.fillStyle = `rgb(${pal.rock.map(v => v - 18 * o.z)})`; ctx.fill(); ctx.strokeStyle = `rgba(${pal.ink},.8)`; ctx.lineWidth = 1.1; ctx.stroke(); }
    else { ctx.strokeStyle = `rgba(${pal.ink},.6)`; ctx.lineWidth = Math.max(0.7, Math.min(1.8, H / 22)); ctx.beginPath(); for (let n = -2; n <= 2; n++) { ctx.moveTo(x + n * H * 0.08, y); ctx.quadraticCurveTo(x + n * H * 0.1, y - H * 0.6, x + n * H * (0.3 + 0.1 * o.z), y - H * (1 - Math.abs(n) * 0.15)); } ctx.stroke(); }
  }
  ctx.globalAlpha = 1;
}
const api = { view, sprinkle, contours, noise, hash, SUN, DAY };
if (typeof module !== 'undefined') module.exports = api; else root.Paint = api;
})(typeof self !== 'undefined' ? self : this);
