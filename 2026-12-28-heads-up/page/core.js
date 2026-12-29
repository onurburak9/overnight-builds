// The same features and models as model/data.py and model/choose.py, so a dragged player is priced live.
const Core = (() => {
  const BALL = 16, RUN = 7, clip = (x, a, b) => Math.min(b, Math.max(a, x)), hyp = Math.sqrt;
  const sig = x => 1 / (1 + Math.exp(-x));
  function option(ball, mates, opps) {
    const [bx, by] = ball, dB = opps.map(o => hyp((o[0] - bx) ** 2 + (o[1] - by) ** 2)).sort((a, b) => a - b);
    const ahead = opps.reduce((s, o) => s + sig((o[0] - bx) / 1.5), 0);
    return mates.map(m => {
      const vx = m[0] - bx, vy = m[1] - by, d = Math.max(hyp(vx * vx + vy * vy), .5), ux = vx / d, uy = vy / d;
      let near = 1e9, lane = 1e9, late = 1e9, cone = 0, goalside = 0;
      for (const o of opps) {
        const t = clip(ux * (o[0] - bx) + uy * (o[1] - by), 0, d), sx = bx + ux * t - o[0], sy = by + uy * t - o[1], seg = hyp(sx * sx + sy * sy);
        near = Math.min(near, hyp((m[0] - o[0]) ** 2 + (m[1] - o[1]) ** 2)); lane = Math.min(lane, seg);
        cone += Math.exp(-.5 * (seg / (1 + .12 * t)) ** 2); goalside += sig((o[0] - m[0]) / 1.5);
        for (let k = 1; k <= 10; k++) {
          const f = k / 10, x = bx + vx * f - o[0], y = by + vy * f - o[1];
          late = Math.min(late, hyp(x * x + y * y) / RUN - d * f / BALL);
        }
      }
      return [d, vx, Math.abs(vy), bx, Math.abs(by - 40), m[0], Math.abs(m[1] - 40), near, lane, late, cone, dB[0], dB[1] ?? 40, goalside, ahead];
    });
  }
  function context(ball, mates, cf, came, held) {
    const c = cf ? [ball[0] - cf[0], ball[1] - cf[1]] : [0, 0], f = came ? [came[0] - ball[0], came[1] - ball[1]] : [0, 0];
    const nc = hyp(c[0] ** 2 + c[1] ** 2), nf = hyp(f[0] ** 2 + f[1] ** 2);
    return mates.map(m => {
      const v = [m[0] - ball[0], m[1] - ball[1]], d = Math.max(hyp(v[0] ** 2 + v[1] ** 2), .5);
      const turn = (a, n) => n > .5 ? Math.acos(clip((v[0] * a[0] + v[1] * a[1]) / (d * n), -1, 1)) : Math.PI / 2;
      return [turn(c, nc), nc, turn(f, nf), nf, Math.min(held, 15), came ? hyp((m[0] - came[0]) ** 2 + (m[1] - came[1]) ** 2) : 40, +(nc > .5), +!!came];
    });
  }
  function tree(ts, x) {
    let s = 0;
    for (const t of ts) { let n = t[0]; while (n[0] >= 0) n = t[x[n[0]] <= n[1] ? n[2] : n[3]]; s += n[1]; }
    return s;
  }
  const rank = v => { const o = v.map((_, i) => i).sort((a, b) => v[a] - v[b] || a - b), r = []; o.forEach((i, k) => r[i] = k); return r; };
  const f32 = Math.fround;
  function price(M, k) {
    const X = option(k.ball, k.m, k.o).map(r => r.map(f32)), C = context(k.ball, k.m, k.cf, k.came, k.held).map(r => r.map(f32));
    const p = X.map(x => sig(tree(M.comp, x))), best = Math.max(...p), dmin = Math.min(...X.map(x => x[0]));
    const R = [rank(X.map(x => x[0])), rank(X.map(x => -x[7])), rank(X.map(x => -x[5])), rank(p.map(x => -x))];
    const z = X.map((x, i) => { const a = [...x, ...C[i], p[i], best - p[i], ...R.map(r => r[i]), X.length, x[0] - dmin]; return tree(M.choice, M.cols.map(c => a[c])); });
    const top = Math.max(...z), e = z.map(v => Math.exp(v - top)), s = e.reduce((a, b) => a + b);
    return { arrive: p, pick: e.map(v => v / s) };
  }
  // the rule of thumb (model/thumb.py): nobody behind the way the passer is running, then the pass a defender would be last to reach. Seconds late, and who is ruled out
  function thumb(k) {
    const X = option(k.ball, k.m, k.o), C = context(k.ball, k.m, k.cf, k.came, k.held), late = X.map(x => x[9]), out = C.map(c => !!c[6] && c[0] > Math.PI / 2);
    return { late, out, z: late.map((v, i) => v - (out[i] ? 100 : 0)) };
  }
  // exact two-sided sign test: of the moments only one side got right, could the split be a coin?
  function luck(a, b) { const n = a + b; let c = 1, s = 0; for (let i = 0; i <= Math.min(a, b); i++) { s += c; c = c * (n - i) / (i + 1); } return Math.min(1, 2 * s / 2 ** n); }
  return { option, context, price, luck, thumb };
})();
if (typeof module !== "undefined") module.exports = Core;
