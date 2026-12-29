// How special is the defender in the pink square? The same question asked of teammates who did NOT get the ball.
const Core = require("../page/core.js"), K = require("../page/moments.json").filter(k => !k.gem && !k.by), M = require("../page/models.json");
const top = p => p.indexOf(Math.max(...p)), gap = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const seg = (p, a, b) => { const v = [b[0] - a[0], b[1] - a[1]], t = Math.max(0, Math.min(1, ((p[0] - a[0]) * v[0] + (p[1] - a[1]) * v[1]) / (v[0] ** 2 + v[1] ** 2 || 1))); return gap(p, [a[0] + v[0] * t, a[1] + v[1] * t]); };
const st = { real: [], other: [] }; let miss = 0, where = {}, second = [];
for (const k of K) {
  const P = Core.price(M, k), p = P.pick, b = top(p); if (b === k.t) continue; miss++;
  const wo = k.o.map((_, j) => Core.price(M, { ...k, o: k.o.filter((_, i) => i !== j) }).pick);
  for (let i = 0; i < k.m.length; i++) {
    if (i === b) continue; const v = wo.map(w => w[i]), d = top(v), up = v[d] - p[i], q = { p: p[i], up, flip: top(wo[d]) === i };
    st[i === k.t ? "real" : "other"].push(q);
    if (i === k.t && up >= .1) {
      const o = k.o[d], near = top(k.o.map(x => -gap(x, k.m[i]))) === d, lane = seg(o, k.ball, k.m[i]) < 3, w = near ? "marks the receiver" : lane ? "in the lane" : gap(o, k.ball) < 6 ? "on the passer" : "elsewhere";
      (where[w] ??= []).push(k.id); second.push(up - [...v].sort((a, b) => b - a)[1] + p[i]);
    }
  }
}
const n = a => a.length, sum = (n, a) => `${n.padEnd(34)} n ${String(a.length).padStart(4)}  lifted 10+ ${(100 * a.filter(x => x.up >= .1).length / a.length).toFixed(0)}%  becomes first ${(100 * a.filter(x => x.up >= .1 && x.flip).length / a.length).toFixed(0)}%  mean lift ${(100 * a.reduce((s, x) => s + x.up, 0) / a.length).toFixed(1)}`;
console.log("misses", miss); console.log(sum("real receiver", st.real)); console.log(sum("teammates who didn't get it", st.other));
for (const [a, b] of [[0, .05], [.05, .15], [.15, .3], [.3, 1]]) for (const w of ["real", "other"]) console.log(sum(`  ${w}, had ${a * 100}-${b * 100}%`, st[w].filter(x => x.p >= a && x.p < b)));
console.log("where the marked defender stands", Object.fromEntries(Object.entries(where).map(([a, b]) => [a, b.length]))); second.sort((a, b) => a - b); console.log("lead over the next defender, points: median", (100 * second[second.length >> 1]).toFixed(0), " under 5:", second.filter(x => x < .05).length, "of", second.length);
