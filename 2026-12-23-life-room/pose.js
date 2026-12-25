// One pose from poses.json -> skinned mesh, camera and the 2D points the reader uses. Shared by the page, the tests and the benchmark.
(function (root) {
  const Fig = root.Fig || require("./figure.js");
  const JO = { shL: "upperarm01.L", shR: "upperarm01.R", elbowL: "lowerarm01.L", elbowR: "lowerarm01.R", handL: "wrist.L", handR: "wrist.R", footL: "foot.L", footR: "foot.R" };
  const MK = { top: "top", pit: "pit", hipL: "hipL", hipR: "hipR", kneeL: "kneeL", kneeR: "kneeR", chin: "chin" };
  const i16 = s => { const b = typeof atob === "function" ? Uint8Array.from(atob(s), c => c.charCodeAt(0)) : new Uint8Array(Buffer.from(s, "base64")); return new Int16Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)); };
  function figures(d) { const o = {}; for (const k in d.builds) o[k] = Fig.load({ ...d, ...d.builds[k] }); return o; }
  function build(f, pose, which, turnIx, lift) {
    const a = i16(pose.q[which]), q = []; for (let i = 0; i < a.length; i += 4) { const l = Math.hypot(a[i], a[i+1], a[i+2], a[i+3]); q.push([a[i]/l, a[i+1]/l, a[i+2]/l, a[i+3]/l]); }
    const X = Fig.joints(f, q), v = Fig.skin(f, q, X), lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    for (let i = 0; i < v.length; i++) { const k = i % 3; if (v[i] < lo[k]) lo[k] = v[i]; if (v[i] > hi[k]) hi[k] = v[i]; }
    const c = lo.map((x, i) => (x + hi[i]) / 2), turn = pose.turns[(turnIx || 0) % pose.turns.length][0], P = {};
    for (const k in JO) P[k] = X[f.id[JO[k]]]; const spot = Fig.spots(f, q, X, v); for (const k in MK) P[k] = spot[MK[k]];
    // sitting poses were captured on a seat: put a stool where the hips rest
    let stool = null; if (pose.group === "sitting") { const L = X[f.id["upperleg01.L"]], R = X[f.id["upperleg01.R"]], K = [0, 1, 2].map(i => (X[f.id["lowerleg01.L"]][i] + X[f.id["lowerleg01.R"]][i]) / 2), m = [0, 1, 2].map(i => (L[i] + R[i]) / 2), a = Math.atan2(L[0]-R[0], L[2]-R[2]), fw = [Math.sin(a - Math.PI / 2), Math.cos(a - Math.PI / 2)], sg = (K[0]-m[0])*fw[0] + (K[2]-m[2])*fw[1] < 0 ? -1 : 1; let top = 1e9;
      for (let i = 0; i < f.n; i++) if (Math.hypot(v[3*i]-m[0]+fw[0]*sg*.4, v[3*i+2]-m[2]+fw[1]*sg*.4) < 1.1 && v[3*i+1] < top && v[3*i+1] > m[1] - 2) top = v[3*i+1]; stool = { x: m[0] - fw[0]*sg*.35, z: m[2] - fw[1]*sg*.35, a, top: top + .1, bottom: lo[1], w: 1.75, d: 1.6 }; }
    return { stool, f, q, X, v, lo, hi, c, turn, lift: lift ?? pose.lift ?? .07, P, support: pose.support, pose, which };
  }
  // camera that fits the figure into a frame of this aspect (width / height), with some air around it
  function frame(b, aspect, turn, lift) {
    const fov = .4, t = turn ?? b.turn, l = lift ?? b.lift; let d = 60, c = b.c.slice(), cam;
    for (let k = 0; k < 4; k++) { cam = Fig.camera(t, l, c, d, fov); let x0 = 9, x1 = -9, y0 = 9, y1 = -9, z = 0, n = 0;
      for (let i = 0; i < b.v.length; i += 21) { const p = cam.project([b.v[i - i % 3], b.v[i - i % 3 + 1], b.v[i - i % 3 + 2]]); if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0]; if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1]; z += p[2]; n++; }
      const mx = (x0 + x1) / 2, my = (y0 + y1) / 2 , s = Math.tan(fov / 2) * z / n; c = c.map((q, i) => q + cam.R[i] * mx * s - cam.U[i] * my * s); d *= Math.max((y1 - y0) / 2 / .82, (x1 - x0) / 2 / (.84 * aspect)); }
    return Fig.camera(t, l, c, d, fov);
  }
  const flat = (b, cam) => { const o = {}; for (const k in b.P) { const p = cam.project(b.P[k]); o[k] = [p[0], p[1]]; } return o; };
  const Pose = { figures, build, frame, flat, JO, MK };
  if (typeof module !== "undefined") module.exports = Pose; else root.Pose = Pose;
})(typeof self !== "undefined" ? self : this);
