// Warm up: short drills that tie a shape on the map to a shape in the land. Pure choice of questions first, page after.
(function (root) {
'use strict';
const L = typeof module !== 'undefined' ? require('./land.js') : root.Land, C = typeof module !== 'undefined' ? require('./clues.js') : root.Clues;
const D = Math.PI / 180, SPAN = 72;
const SHAPE = { spur: ['Spur', 'The lines bulge downhill, away from the high ground.'], draw: ['Draw', 'The lines point uphill, toward the high ground. Water would run here.'], top: ['Top', 'Closed rings, with the highest line in the middle.'], saddle: ['Saddle', 'High ground on two sides, lower ground on the other two.'], side: ['Plain hillside', 'The lines run side by side, close to straight.'] };
// heights of the skyline across the arrow's 72 degrees, every 6
function ahead(A, x, y, b) { const o = [], h0 = L.height(A, x, y) + L.EYE; for (let a = -33; a <= 33; a += 6) { const q = (b + a) * D, sx = Math.sin(q), sy = Math.cos(q); let m = -9; for (let i = 0; i < L.STEPS.length; i += 2) { const d = L.STEPS[i]; const t = (L.height(A, x + sx * d, y + sy * d) - h0) / d - d * L.BEND; if (t > m) m = t; } o.push(Math.atan(m) / D); } return o; }
const apart = (p, q) => Math.sqrt(p.reduce((s, v, i) => s + (v - q[i]) ** 2, 0) / p.length);
const openGround = (A, x, y) => !L.coverAt(A, x, y) && ![[60, 0], [-60, 0], [0, 60], [0, -60]].some(([a, b]) => L.coverAt(A, x + a, y + b));
// Which view does the arrow see? One true view and two from elsewhere that look clearly different.
function viewQuestion(A, rnd) {
  const ok = []; for (let n = 0; n < 900 && ok.length < 3; n++) { const x = (rnd() - 0.5) * 4000, y = (rnd() - 0.5) * 4000, b = Math.round(rnd() * 72) * 5; if (!openGround(A, x, y)) continue;
    const s = ahead(A, x, y, b), hi = Math.max(...s), lo = Math.min(...s); if (hi > 26 || hi - lo < 7) continue; if (ok.every(o => apart(o.s, s) > 6)) ok.push({ x, y, b, s }); }
  if (ok.length < 3) return null; const right = rnd() * 3 | 0; return { kind: 'view', options: ok, right, x: ok[right].x, y: ok[right].y, b: ok[right].b };
}
// What shape is the ground at the dot? Only places where the shape holds at several sizes.
function shapeQuestion(A, rnd, want) {
  const peak = want === 'top', pass = want === 'saddle';
  for (let n = 0; n < 9000; n++) { let x = (rnd() - 0.5) * 4200, y = (rnd() - 0.5) * 4200; if ((peak || pass) && L.form(A, x, y) !== want) continue;
    // go to the middle of the thing: the highest point of a top, the level point of a saddle
    if (peak || pass) { const v = (a, b) => peak ? -L.height(A, a, b) : L.slope(A, a, b, 15).deg; let now = v(x, y); for (let i = 0; i < 40; i++) { let m = null; for (const [a, b] of [[8, 0], [-8, 0], [0, 8], [0, -8], [8, 8], [-8, 8], [8, -8], [-8, -8]]) { const t = v(x + a, y + b); if (t < now) { now = t; m = [a, b]; } } if (!m) break; x += m[0]; y += m[1]; }
      const h = L.height(A, x, y), ring = r => Array.from({ length: 24 }, (_, i) => L.height(A, x + Math.sin(i * 15 * D) * r, y + Math.cos(i * 15 * D) * r) - h), p = ring(90), q = ring(170);
      if (peak && (Math.max(...p) > -2 || Math.max(...q) > -7)) continue;
      if (pass) { if (L.slope(A, x, y, 15).deg > 4) continue; const runs = z => { let f = 0; z.forEach((a, i) => { if ((a > 0) !== (z[(i + 1) % 24] > 0)) f++; }); return f; }; if (runs(p) !== 4 || runs(q) !== 4) continue; // two ways up and two ways down, each worth the name
        const lobes = []; let st = 0; while ((q[st] > 0) === (q[(st + 23) % 24] > 0)) st++; for (let i = 0, sg = null; i < 24; i++) { const a = q[(st + i) % 24]; if ((a > 0) !== sg) { lobes.push(0); sg = a > 0; } lobes[lobes.length - 1] = Math.max(lobes.at(-1), Math.abs(a)); } if (Math.min(...lobes) < 8) continue; } }
    const f = L.form(A, x, y); if (f !== want) continue;
    if (!peak && !pass && (L.form(A, x, y, 120) !== f || L.form(A, x, y, 210) !== f || [[35, 0], [-35, 0], [0, 35], [0, -35]].some(([a, b]) => L.form(A, x + a, y + b) !== f))) continue;
    const g = L.slope(A, x, y, 40); if (f === 'spur' || f === 'draw' || f === 'side') { if (g.deg < 9 || g.deg > 32) continue;
      const h = L.height(A, x, y), bow = d => (L.height(A, x + Math.sin((g.down + 90) * D) * d, y + Math.cos((g.down + 90) * D) * d) + L.height(A, x + Math.sin((g.down - 90) * D) * d, y + Math.cos((g.down - 90) * D) * d)) / 2 - h, p = bow(90), q = bow(160); // how far the ground bows across the slope
      if (f === 'spur' && (p > -5 || q > -14)) continue; if (f === 'draw' && (p < 5 || q < 14)) continue; if (f === 'side' && (Math.abs(p) > 3 || Math.abs(q) > 6)) continue; } return { kind: 'shape', x, y, b: f === 'draw' ? L.mod(g.down + 180, 360) : g.down, right: f }; }
  return null;
}
// Somewhere to look at a shape from: out over the low side, a little above it.
function lookout(A, q) { const g = L.slope(A, q.x, q.y, 60); let best = null; const h = L.height(A, q.x, q.y);
  for (let k = 0; k < 16; k++) { const b = g.down + k * 22.5, x = q.x + Math.sin(b * D) * 480, y = q.y + Math.cos(b * D) * 480, z = L.height(A, x, y), v = z + (k && k < 15 && q.right !== 'top' && q.right !== 'saddle' ? 999 : 0); if (!best || v < best.v) best = { x, y, z, v, b: L.mod(b + 180, 360) }; }
  return { x: best.x, y: best.y, eye: Math.max(30, h + 95 - best.z), b: best.b }; }
const api = { lookout, SPAN, SHAPE, ahead, apart, viewQuestion, shapeQuestion };
if (typeof module !== 'undefined') module.exports = api; else root.Drill = api;
})(typeof self !== 'undefined' ? self : this);
