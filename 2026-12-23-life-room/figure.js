// The mannequin: decode the packed mesh, pose it (dual quaternion skinning on the CPU), and project it. Runs in the page and in node.
(function (root) {
  const dec = (s, T) => { const b = typeof atob === "function" ? Uint8Array.from(atob(s), c => c.charCodeAt(0)) : new Uint8Array(Buffer.from(s, "base64")); return new T(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)); };
  const qmul = (a, b) => [a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1], a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0], a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3], a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]];
  const qrot = (q, v) => { const [x, y, z, w] = q, tx = 2*(y*v[2]-z*v[1]), ty = 2*(z*v[0]-x*v[2]), tz = 2*(x*v[1]-y*v[0]); return [v[0]+w*tx+y*tz-z*ty, v[1]+w*ty+z*tx-x*tz, v[2]+w*tz+x*ty-y*tx]; };
  function load(d) {
    const f = { head: d.head, parent: d.parent, bones: d.bones, marks: d.marks || {}, at: d.at, id: {}, n: 0 };
    d.bones.forEach((b, i) => f.id[b] = i);
    if (d.scale) { const s = dec(d.v, Int16Array); f.v = Float32Array.from(s, x => x * d.scale); } else f.v = dec(d.v, Float32Array);
    f.n = f.v.length / 3; f.bi = dec(d.bi, Uint8Array); f.bw = Float32Array.from(dec(d.bw, Uint8Array), x => x / 255);
    const q = dec(d.q, Uint16Array); f.quads = q; f.tri = new Uint16Array(q.length / 4 * 6);
    for (let i = 0, k = 0; i < q.length; i += 4) for (const j of [0, 1, 2, 0, 2, 3]) f.tri[k++] = q[i + j];
    return f;
  }
  // height above the hips with every build's hips and neck at the same place, so one set of garment lines fits all
  const tall = f => { const h = f.head[f.id["upperleg01.L"]][1], k = 5.73 / (f.head[f.id["neck01"]][1] - h); return y => 1.42 + (y - h) * k; };
  // world position of every bone's joint; q = one quaternion [x,y,z,w] per bone, turned from the rest pose
  function joints(f, q) {
    const X = [];
    for (let b = 0; b < f.head.length; b++) {
      const p = f.parent[b], h = f.head[b];
      if (p < 0) { X.push(h.slice()); continue; }
      const d = qrot(q[p], [h[0]-f.head[p][0], h[1]-f.head[p][1], h[2]-f.head[p][2]]);
      X.push([X[p][0]+d[0], X[p][1]+d[1], X[p][2]+d[2]]);
    }
    return X;
  }
  const at = (f, q, X, b, v) => { const h = f.head[b], d = qrot(q[b], [v[0]-h[0], v[1]-h[1], v[2]-h[2]]); return [X[b][0]+d[0], X[b][1]+d[1], X[b][2]+d[2]]; };
  function skin(f, q, X) {
    X = X || joints(f, q); const B = q.length, dual = [];
    for (let b = 0; b < B; b++) {
      const h = qrot(q[b], f.head[b]), t = [X[b][0]-h[0], X[b][1]-h[1], X[b][2]-h[2], 0], e = qmul(t, q[b]);
      dual.push([...q[b], e[0]/2, e[1]/2, e[2]/2, e[3]/2]);
    }
    const out = new Float32Array(f.v.length), a = new Float64Array(8);
    for (let i = 0; i < f.n; i++) {
      a.fill(0); const r = dual[f.bi[4*i]];
      for (let k = 0; k < 4; k++) {
        const w = f.bw[4*i+k]; if (!w) continue; const d = dual[f.bi[4*i+k]];
        const s = r[0]*d[0]+r[1]*d[1]+r[2]*d[2]+r[3]*d[3] < 0 ? -w : w; for (let j = 0; j < 8; j++) a[j] += s * d[j];
      }
      const n = Math.hypot(a[0], a[1], a[2], a[3]), q0 = [a[0]/n, a[1]/n, a[2]/n, a[3]/n], c = [-q0[0], -q0[1], -q0[2], q0[3]];
      const t = qmul([a[4]/n, a[5]/n, a[6]/n, a[7]/n], c), v = qrot(q0, [f.v[3*i], f.v[3*i+1], f.v[3*i+2]]);
      out[3*i] = v[0] + 2*t[0]; out[3*i+1] = v[1] + 2*t[1]; out[3*i+2] = v[2] + 2*t[2];
    }
    return calm(f, out);
  }
  // the landmarks in this pose, carried by the bare body
  function spots(f, q, X, v) {
    const K = Object.keys(f.marks), o = {}; if (!f.at) { for (const k of K) { const i = f.marks[k]; o[k] = [v[3*i], v[3*i+1], v[3*i+2]]; } return o; }
    const A = K.map(k => f.at[k]), p = skin({ head: f.head, parent: f.parent, n: K.length, v: A.flatMap(a => a.v), bi: A.flatMap(a => a.bi), bw: A.flatMap(a => a.bw.map(x => x / 255)) }, q, X); K.forEach((k, i) => o[k] = [p[3*i], p[3*i+1], p[3*i+2]]); return o;
  }
  // after posing, the chest and shoulders are evened out a little, where bending pits or creases a skinned surface; fades out at the neck, waist and arms
  function calm(f, p) {
    if (!f.id || f.id["upperleg01.L"] === undefined) return p;
    if (!f.even) { const T = tall(f), st = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); }, near = Array.from({ length: f.n }, () => new Set()), q = f.quads; f.even = [];
      for (let i = 0; i < q.length; i += 4) for (let j = 0; j < 4; j++) { const a = q[i+j], b = q[i+(j+1)%4]; if (a !== b) { near[a].add(b); near[b].add(a); } }
      for (let i = 0; i < f.n; i++) { const x = Math.abs(f.v[3*i]), y = T(f.v[3*i+1]), c = st(2.4, 3.4, y) * (1 - st(6.9, 7.6, y)) * (1 - st(2.7, 3.6, x)); if (c > .01) f.even.push([i, c * .6, [...near[i]]]); } }
    for (let k = 0; k < 10; k++) { const m = f.even.map(([i, c, N]) => { const o = [0, 0, 0]; for (const j of N) for (let a = 0; a < 3; a++) o[a] += p[3*j+a]; return o.map((x, a) => (x / N.length - p[3*i+a]) * c); }); f.even.forEach(([i], j) => { for (let a = 0; a < 3; a++) p[3*i+a] += m[j][a]; }); }
    return p;
  }
  function normals(f, v) {
    const n = new Float32Array(v.length), q = f.quads;
    for (let i = 0; i < q.length; i += 4) {
      const a = 3*q[i], b = 3*q[i+1], c = 3*q[i+2], d = 3*q[i+3];
      const x1 = v[c]-v[a], y1 = v[c+1]-v[a+1], z1 = v[c+2]-v[a+2], x2 = v[d]-v[b], y2 = v[d+1]-v[b+1], z2 = v[d+2]-v[b+2];
      const nx = y1*z2-z1*y2, ny = z1*x2-x1*z2, nz = x1*y2-y1*x2;
      for (const k of [a, b, c, d]) { n[k] += nx; n[k+1] += ny; n[k+2] += nz; }
    }
    for (let i = 0; i < n.length; i += 3) { const l = Math.hypot(n[i], n[i+1], n[i+2]) || 1; n[i] /= l; n[i+1] /= l; n[i+2] /= l; }
    return n;
  }
  // camera: turn (radians round the figure), lift (radians up), looking at c from dist. Returns view-projection helpers.
  function camera(turn, lift, c, dist, fov) {
    const ce = Math.cos(lift), se = Math.sin(lift), ct = Math.cos(turn), st = Math.sin(turn);
    const F = [-st*ce, -se, -ct*ce], R = [ct, 0, -st], U = [-st*se, ce, -ct*se], eye = [c[0]-F[0]*dist, c[1]-F[1]*dist, c[2]-F[2]*dist], k = 1 / Math.tan(fov / 2);
    const dot = (a, b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
    // to picture coordinates: x right, y DOWN, both in units of half the picture height; third is depth
    const project = p => { const d = [p[0]-eye[0], p[1]-eye[1], p[2]-eye[2]], z = dot(d, F); return [dot(d, R)*k/z, -dot(d, U)*k/z, z]; };
    const matrix = (aspect, near, far) => { const a = far/(far-near)*2-1, A = (far+near)/(far-near), B = -2*far*near/(far-near); void a;
      const row = (v, s) => [v[0]*s, v[1]*s, v[2]*s, -dot(v, eye)*s], x = row(R, k/aspect), y = row(U, k), z = row(F, 1);
      return new Float32Array([x[0], y[0], z[0]*A, z[0], x[1], y[1], z[1]*A, z[1], x[2], y[2], z[2]*A, z[2], x[3], y[3], z[3]*A+B, z[3]]); };
    return { eye, F, R, U, project, matrix };
  }
  const Fig = { load, tall, joints, at, skin, spots, normals, camera, qmul, qrot };
  if (typeof module !== "undefined") module.exports = Fig; else root.Fig = Fig;
})(typeof self !== "undefined" ? self : this);
