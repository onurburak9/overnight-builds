// The land itself: heights, what can be seen from a place, and what a careful person would notice there.
// Metres east (x) and north (y) of the area's centre. Bearings are true, clockwise from north, in degrees.
(function (root) {
'use strict';
const D = Math.PI / 180, N = 1024, NEAR = 10, FAR = 60, HN = NEAR * N / 2, HF = FAR * N / 2;
const PLAY = 2560;                       // half the playing square
const BEND = (1 - 0.13) / (2 * 6371000); // the Earth's curve, less what air bends back
const EYE = 1.7, REACH = 29000;
const mod = (a, n) => ((a % n) + n) % n, turn = (a, b) => mod(a - b + 180, 360) - 180;
const NAMES16 = ['north', 'north-northeast', 'northeast', 'east-northeast', 'east', 'east-southeast', 'southeast', 'south-southeast', 'south', 'south-southwest', 'southwest', 'west-southwest', 'west', 'west-northwest', 'northwest', 'north-northwest'];
const dir8 = b => NAMES16[2 * (Math.round(mod(b, 360) / 45) % 8)];

// rgba bytes of the two pictures -> heights
function unpack(nearRGBA, farRGBA) {
  const near = new Float32Array(N * N), far = new Float32Array(N * N), cover = new Uint8Array(N * N);
  for (let i = 0; i < N * N; i++) {
    near[i] = (nearRGBA[4 * i] * 256 + nearRGBA[4 * i + 1]) * 0.25 - 100;
    cover[i] = nearRGBA[4 * i + 2];
    far[i] = (farRGBA[4 * i] * 256 + farRGBA[4 * i + 1]) - 100;
  }
  return { near, far, cover };
}
function grid(g, res, half, x, y) {
  let c = (x + half) / res - 0.5, r = (half - y) / res - 0.5;
  if (c < 0) c = 0; else if (c > N - 1.001) c = N - 1.001;
  if (r < 0) r = 0; else if (r > N - 1.001) r = N - 1.001;
  const i = c | 0, j = r | 0, u = c - i, v = r - j, k = j * N + i;
  return (g[k] * (1 - u) + g[k + 1] * u) * (1 - v) + (g[k + N] * (1 - u) + g[k + N + 1] * u) * v;
}
const EDGE = HN - 40;
function height(L, x, y) {
  const m = Math.max(Math.abs(x), Math.abs(y));
  if (m < EDGE - 300) return grid(L.near, NEAR, HN, x, y);
  const f = grid(L.far, FAR, HF, x, y);
  if (m >= EDGE) return f;
  const t = (EDGE - m) / 300;            // ease from the fine grid to the coarse one, so no false cliff stands at the seam
  return f * (1 - t) + grid(L.near, NEAR, HN, x, y) * t;
}
const coverAt = (L, x, y) => {
  const c = Math.floor((x + HN) / NEAR), r = Math.floor((HN - y) / NEAR);
  return c < 0 || r < 0 || c >= N || r >= N ? 0 : L.cover[r * N + c];
};
// the same with its edges rounded: bit 1 woodland, bit 2 water
const coverSoft = (L, x, y) => {
  const u = (x + HN) / NEAR - 0.5, v = (HN - y) / NEAR - 0.5, c = Math.floor(u), r = Math.floor(v); if (c < 0 || r < 0 || c >= N - 1 || r >= N - 1) return 0;
  const k = r * N + c, a = L.cover[k], b = L.cover[k + 1], d = L.cover[k + N], e = L.cover[k + N + 1]; if (a === b && b === d && d === e) return a;
  const p = u - c, q = v - r, f = w => ((a & w ? 1 : 0) * (1 - p) + (b & w ? 1 : 0) * p) * (1 - q) + ((d & w ? 1 : 0) * (1 - p) + (e & w ? 1 : 0) * p) * q; return (f(1) > 0.5 ? 1 : 0) | (f(2) > 0.5 ? 2 : 0); };
// uphill gradient over about s metres
function slope(L, x, y, s = 20) {
  const gx = (height(L, x + s, y) - height(L, x - s, y)) / (2 * s), gy = (height(L, x, y + s) - height(L, x, y - s)) / (2 * s);
  return { gx, gy, deg: Math.atan(Math.hypot(gx, gy)) / D, down: mod(Math.atan2(-gx, -gy) / D, 360) };
}
// distances to look at along a line of sight: close together near the feet, 1.2% apart further out
const STEPS = (() => { const a = []; let d = 2; while (d < REACH) { a.push(d); d += Math.max(2, d * 0.012); } return Float64Array.from(a); })();

// The height of the skyline, in degrees above level, for each of n bearings.
function skyline(L, x, y, n = 36, eye = EYE, reach = REACH) {
  const h0 = height(L, x, y) + eye, out = new Float32Array(n), at = new Float32Array(n);
  for (let k = 0; k < n; k++) {
    const b = k * 360 / n * D, sx = Math.sin(b), sy = Math.cos(b);
    let best = -9, where = 0;
    for (let i = 0; i < STEPS.length; i++) {
      const d = STEPS[i]; if (d > reach) break;
      const t = (height(L, x + sx * d, y + sy * d) - h0) / d - d * BEND;
      if (t > best) { best = t; where = d; }
    }
    out[k] = Math.atan(best) / D; at[k] = where;
  }
  return { up: out, at };
}
function seen(L, x, y, tx, ty, lift = 2, eye = EYE) { // can the ground at t (plus lift) be seen from x,y?
  const d = Math.hypot(tx - x, ty - y), h0 = height(L, x, y) + eye;
  const goal = (height(L, tx, ty) + lift - h0) / d - d * BEND;
  for (let i = 0; i < STEPS.length && STEPS[i] < d - 15; i++) {
    const s = STEPS[i], f = s / d;
    if ((height(L, x + (tx - x) * f, y + (ty - y) * f) - h0) / s - s * BEND > goal) return false;
  }
  return true;
}
const bearing = (x, y, tx, ty) => mod(Math.atan2(tx - x, ty - y) / D, 360);

// A whole turn of the view: for each column the visible ground, as a distance for every pixel (0 = sky).
// Columns run clockwise from bearing 0. Rows run from `top` degrees down, at ppd pixels a degree.
function panorama(L, x, y, { ppd = 8, top = 46, bottom = -38, eye = EYE, reach = REACH, b0 = 0, span = 360 } = {}) {
  const w = Math.round(span * ppd), h = Math.round((top - bottom) * ppd), dist = new Float32Array(w * h);
  const h0 = height(L, x, y) + eye;
  for (let c = 0; c < w; c++) {
    const b = (b0 + (c + 0.5) / ppd) * D, sx = Math.sin(b), sy = Math.cos(b);
    let row = h;                          // lowest row not painted yet is row-1
    let pd = 0.5;
    for (let i = 0; i < STEPS.length && row > 0; i++) {
      const d = STEPS[i]; if (d > reach) break;
      const a = Math.atan((height(L, x + sx * d, y + sy * d) - h0) / d - d * BEND) / D;
      let r = Math.ceil((top - a) * ppd - 0.5); if (r < 0) r = 0;
      if (r < row) {                      // ground between the last seen point and this one fills the rows between
        const from = row, tall = from - r, jump = d - pd > Math.max(4, d * 0.03);
        for (let q = from - 1; q >= r; q--) dist[q * w + c] = jump ? d : pd + (d - pd) * ((from - q) / tall);
        row = r; pd = d;
      } else if (r === row) pd = d; 
    }
  }
  return { w, h, ppd, top, bottom, dist, x, y, b0, span, eye };
}
function ground(P, c, r) {               // pixel -> place on the land, or null for sky
  c = Math.floor(c); r = Math.floor(r); if (P.span === 360) c = mod(c, P.w);
  if (r < 0 || r >= P.h || c < 0 || c >= P.w) return null;
  const d = P.dist[r * P.w + c]; if (!d) return null;
  const b = (P.b0 + (c + 0.5) / P.ppd) * D;
  return { x: P.x + Math.sin(b) * d, y: P.y + Math.cos(b) * d, d, bearing: mod(b / D, 360) };
}

// What kind of ground is this? Heights on a ring around the place, compared with the place itself.
function form(L, x, y, r = 160) {
  const h = height(L, x, y), s = [], tol = Math.max(3, r * 0.045);
  for (let k = 0; k < 16; k++) { const b = k * 22.5 * D; s.push(height(L, x + Math.sin(b) * r, y + Math.cos(b) * r) - h); }
  const sign = s.map(v => v > tol ? 1 : v < -tol ? -1 : 0).filter(Boolean);
  let flips = 0; for (let i = 0; i < sign.length; i++) if (sign[i] !== sign[(i + 1) % sign.length]) flips++;
  const up = s.filter(v => v > tol).length, dn = s.filter(v => v < -tol).length;
  if (up + dn <= 5) return 'flat';
  if (dn >= 13 && up === 0) return 'top';
  if (up >= 13 && dn === 0) return 'bowl';
  if (flips >= 4 && up >= 3 && dn >= 3) return 'saddle';
  // on a slope: does the ground fall away to both sides (spur) or rise on both sides (draw)?
  const k0 = slope(L, x, y, 40).down; let side = 0; for (const o of [-110, -90, -70, 70, 90, 110]) side += height(L, x + Math.sin((k0 + o) * D) * r, y + Math.cos((k0 + o) * D) * r) - h;
  const bend = side / 6 / r;
  if (bend < -0.06) return 'spur';
  if (bend > 0.06) return 'draw';
  return 'side';
}
// how far the ground to left and right stands above (+) or below (-) you, r metres away across the slope
function bow(L, x, y, r) { const b = slope(L, x, y, 40).down, h = height(L, x, y), q = o => height(L, x + Math.sin((b + o) * D) * r, y + Math.cos((b + o) * D) * r) - h; return [q(-90), q(90)]; }
const walkSpeed = g => 6000 / 60 * Math.exp(-3.5 * Math.abs(g + 0.05)) * 0.8; // Tobler, with a pack, metres a minute

const api = { N, NEAR, FAR, HN, HF, PLAY, EYE, REACH, BEND, STEPS, NAMES16, mod, turn, dir8, unpack, height, coverAt, coverSoft, slope, skyline, seen, bearing, panorama, ground, form, bow, walkSpeed };
if (typeof module !== 'undefined') module.exports = api; else root.Land = api;
})(typeof self !== 'undefined' ? self : this);
