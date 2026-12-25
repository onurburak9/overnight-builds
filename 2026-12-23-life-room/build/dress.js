// node build/dress.js BARE.json OUT.json : the vest and shorts are cloth, not paint. Under them the body's small detail is smoothed away, hollows are bridged,
// and the surface stands a few millimetres off. Run once on what pack.py writes; the page loads the result.
const fs = require("fs"), Fig = require("../figure.js"), tall = Fig.tall;
function dress(f) {
  const n = f.n, T = tall(f), v = f.v, cov = new Float32Array(n), step = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  for (let i = 0; i < n; i++) { const x = Math.abs(v[3*i]), y = T(v[3*i+1]), z = v[3*i+2]; if (y < -1.15 || y > 7 || x > 2.7) continue;
    const neck = Math.max(x - (.95 - .35 * step(5.4, 6.8, y)), (z > .1 ? 6.05 : 6.2) - y), vest = Math.min(Math.max(Math.min(5 - y, 1.5 + (6.4 - y) * .3 - x), Math.min(7 - y, 1.66 - x, neck))), in_ = y < 1.62 ? y + 1.15 : vest; cov[i] = step(0, .35, in_); }
  // blur by distance on the surface, each vertex counted by its area, so dense rings of the mesh weigh no more than sparse ones; the normals keep the two thighs apart
  let nb = Fig.normals(f, v), area = new Float32Array(n), ids = [], all = []; for (let i = 0; i < f.quads.length; i += 4) { const p = [0, 1, 2, 3].map(k => 3 * f.quads[i+k]), d = (a, b) => [0, 1, 2].map(k => v[a+k] - v[b+k]), x = d(p[2], p[0]), y = d(p[3], p[1]), s = Math.hypot(x[1]*y[2]-x[2]*y[1], x[2]*y[0]-x[0]*y[2], x[0]*y[1]-x[1]*y[0]) / 8; for (const a of p) area[a/3] += s; }
  for (let i = 0; i < n; i++) { if (cov[i]) ids.push(i); const y = T(v[3*i+1]); if (y > -3 && y < 8 && Math.abs(v[3*i]) < 3.6) all.push(i); }
  const blur = (p, s) => { const o = Float32Array.from(p), r2 = 6 * s * s; for (const i of ids) { let W = 0, X = 0, Y = 0, Z = 0; const a = 3*i; for (const j of all) { const b = 3*j, dx = v[a]-v[b], dy = v[a+1]-v[b+1], dz = v[a+2]-v[b+2], d2 = dx*dx + dy*dy + dz*dz; if (d2 > r2) continue; const c = nb[a]*nb[b] + nb[a+1]*nb[b+1] + nb[a+2]*nb[b+2]; if (c < -.3) continue; const w = area[j] * Math.exp(-d2 / (2*s*s)); W += w; X += w*p[b]; Y += w*p[b+1]; Z += w*p[b+2]; } const c = cov[i]; o[a] += (X/W - p[a]) * c; o[a+1] += (Y/W - p[a+1]) * c; o[a+2] += (Z/W - p[a+2]) * c; } return o; };
  const smooth = (p, s) => { const a = blur(p, s), b = blur(a, s); return a.map((x, i) => 2 * x - b[i]); };   // the second pass gives back the size a blur takes
  let pre = v; for (let k = 0; k < 3; k++) { pre = blur(pre, .35); nb = Fig.normals(f, pre); }   // small bumps point every way, so the normals are taken again after each light pass
  const soft = smooth(blur(blur(v, .45), .45), .75), wide = blur(soft, .8), nn = Fig.normals(f, soft), out = Float32Array.from(soft);
  for (let i = 0; i < n; i++) if (cov[i]) { let lift = 0; for (let a = 0; a < 3; a++) lift += (wide[3*i+a] - soft[3*i+a]) * nn[3*i+a]; const up = Math.max(0, lift) * .7 + .035 * cov[i]; for (let a = 0; a < 3; a++) out[3*i+a] += nn[3*i+a] * up; }
  return out;
}

const d = JSON.parse(fs.readFileSync(process.argv[2])), S = d.scale;
// the landmarks the notes are measured from stay where they are on the body itself, whatever the cloth and the smoothing do
const by = Buffer.from(d.bi, "base64"), wt = Buffer.from(d.bw, "base64"); for (const k in d.builds) { const f = Fig.load({ ...d, ...d.builds[k] }), at = d.builds[k].at = {}; for (const m in f.marks) { const i = f.marks[m]; at[m] = { v: [...f.v.slice(3*i, 3*i+3)].map(x => +x.toFixed(4)), bi: [...by.subarray(4*i, 4*i+4)], bw: [...wt.subarray(4*i, 4*i+4)] }; } }
for (const k in d.builds) { const f = Fig.load({ ...d, ...d.builds[k] }), o = dress(f), i16 = Int16Array.from(o, x => Math.round(x / S)); d.builds[k].v = Buffer.from(i16.buffer).toString("base64"); }

// The rig's bone weights change in steps round the shoulders, which pits the surface when an arm goes up. The same blur by distance evens them out, on one build, for both.
{ const f = Fig.load({ ...d, ...d.builds.a }), n = f.n, B = f.bones.length, T = tall(f), v = f.v, nb = Fig.normals(f, v), area = new Float32Array(n), W = new Float32Array(n * B), S0 = +(process.env.EVEN || .45), step = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  for (let i = 0; i < n; i++) for (let k = 0; k < 4; k++) W[i*B + f.bi[4*i+k]] += f.bw[4*i+k];
  for (let i = 0; i < f.quads.length; i += 4) { const p = [0, 1, 2, 3].map(k => 3 * f.quads[i+k]), e = (a, b) => [0, 1, 2].map(k => v[a+k] - v[b+k]), x = e(p[2], p[0]), y = e(p[3], p[1]), s = Math.hypot(x[1]*y[2]-x[2]*y[1], x[2]*y[0]-x[0]*y[2], x[0]*y[1]-x[1]*y[0]) / 8; for (const a of p) area[a/3] += s; }
  let P = W; const much = i => { const x = Math.abs(v[3*i]), y = T(v[3*i+1]); return step(2.6, 3.4, y) * (1 - step(7.1, 7.8, y)) * (1 - step(3.4, 4.4, x)); }, near = []; for (let i = 0; i < n; i++) { const x = Math.abs(v[3*i]), y = T(v[3*i+1]); if (x < 5.5 && y > 1.5 && y < 9) near.push(i); }
  for (let pass = 0; pass < 2; pass++) { const o = Float32Array.from(P); for (const i of near) { const c = much(i); if (!c) continue; const a = 3*i, sum = new Float64Array(B); let t = 0; for (const j of near) { const b = 3*j, d2 = (v[a]-v[b])**2 + (v[a+1]-v[b+1])**2 + (v[a+2]-v[b+2])**2; if (d2 > 6*S0*S0 || nb[a]*nb[b] + nb[a+1]*nb[b+1] + nb[a+2]*nb[b+2] < -.1) continue; const w = area[j] * Math.exp(-d2 / (2*S0*S0)); t += w; for (let k = 0; k < B; k++) if (P[j*B+k]) sum[k] += w * P[j*B+k]; } for (let k = 0; k < B; k++) o[i*B+k] += (sum[k] / t - P[i*B+k]) * c; } P = o; }
  const bi = Buffer.alloc(4*n), bw = Buffer.alloc(4*n); for (let i = 0; i < n; i++) { const top = [...Array(B).keys()].sort((x, y) => P[i*B+y] - P[i*B+x]).slice(0, 4), t = top.reduce((q, k) => q + P[i*B+k], 0); top.forEach((k, j) => { bi[4*i+j] = k; bw[4*i+j] = Math.round(P[i*B+k] / t * 255); }); } d.bi = bi.toString("base64"); d.bw = bw.toString("base64"); }
d.dressed = true; fs.writeFileSync(process.argv[3], JSON.stringify(d));
