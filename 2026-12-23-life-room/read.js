// Compare marked points in a drawing with the same points in the pose, and say one thing that held and one thing to try.
// Points are [x, y], y down, any unit. Position and size of the drawing never matter; rotation does (that is the lean).
(function (root) {
  const D = 180 / Math.PI, sub = (a, b) => [a[0]-b[0], a[1]-b[1]], len = a => Math.hypot(a[0], a[1]), mid = (a, b) => [(a[0]+b[0])/2, (a[1]+b[1])/2];
  const wrap = a => { while (a > 180) a -= 360; while (a < -180) a += 360; return a; };
  const ANY = ["top", "pit", "hipL", "hipR", "footL", "footR"], TWO = ["top", "chin", ...ANY.slice(1), "shL", "shR"], FIVE = [...TWO, "kneeL", "kneeR", "elbowL", "elbowR", "handL", "handR"];
  const points = secs => secs >= 300 ? FIVE : secs >= 120 ? TWO : ANY;
  const SAY = { top: "top of the head", chin: "chin", pit: "pit of the neck", hipL: "hip", hipR: "other hip", footL: "ankle", footR: "other ankle", shL: "shoulder", shR: "other shoulder", kneeL: "knee", kneeR: "other knee", elbowL: "elbow", elbowR: "other elbow", handL: "wrist", handR: "other wrist" };
  // the numbers that matter, from one set of points. ctx.support says what carries the weight.
  function measure(p, ctx) {
    const m = {}, has = (...k) => k.every(x => p[x]), hips = has("hipL", "hipR") ? mid(p.hipL, p.hipR) : null;
    const base = ctx.support === "L" ? p.footL : ctx.support === "R" ? p.footR : ctx.support === "both" && has("footL", "footR") ? mid(p.footL, p.footR) : null;
    if (base && p.pit) { const v = sub(p.pit, base); m.lean = Math.atan2(v[0], -v[1]) * D; }                       // + leans right
    if (base && p.pit && hips) { const a = sub(p.pit, base), b = sub(hips, base), L = len(a); m.sweep = (a[0]*b[1]-a[1]*b[0]) / (L*L) * 100; } // hips off the neck-to-foot line, % of its length, + to the right
    if (hips && p.pit) { const v = sub(p.pit, hips); m.torso = Math.atan2(v[0], -v[1]) * D; m.torsoLen = len(v); }
    if (hips && has("footL", "footR")) { const a = sub(p.footL, hips), b = sub(p.footR, hips); m.open = Math.abs(wrap((Math.atan2(a[1], a[0]) - Math.atan2(b[1], b[0])) * D)); } // how far the legs stand apart, seen from the hips
    if (p.top && p.chin) m.headLen = len(sub(p.top, p.chin));
    // tilt of a line that has a left and a right end on the page: + means its right end is higher
    const tilt = (a, b) => { const l = a[0] < b[0] ? a : b, r = l === a ? b : a; return Math.atan2(l[1]-r[1], r[0]-l[0]) * D; };
    if (ctx.side) {
      if (has("shL", "shR")) { const [l, r] = ctx.side.sh; m.shoulders = Math.atan2(p[l][1]-p[r][1], p[r][0]-p[l][0]) * D; }
      if (has("hipL", "hipR")) { const [l, r] = ctx.side.hip; m.hips = Math.atan2(p[l][1]-p[r][1], p[r][0]-p[l][0]) * D; }
    } void tilt;
    const leg = s => has("hip"+s, "foot"+s) ? (p["knee"+s] ? len(sub(p["hip"+s], p["knee"+s])) + len(sub(p["knee"+s], p["foot"+s])) : len(sub(p["hip"+s], p["foot"+s]))) : null;
    for (const s of "LR") { const l = leg(s); if (l) m["leg"+s] = l; }
    for (const [k, a, b] of [["thigh", "hip", "knee"], ["shin", "knee", "foot"], ["upper arm", "sh", "elbow"], ["forearm", "elbow", "hand"]]) for (const s of "LR") if (has(a+s, b+s)) { const v = sub(p[b+s], p[a+s]); m[k+s] = Math.atan2(v[0], v[1]) * D; m[k+s+"Len"] = len(v); }
    return m;
  }
  function context(truth, support) {
    const side = (a, b) => truth[a][0] < truth[b][0] ? [a, b] : [b, a];
    return { support, side: { sh: side("shL", "shR"), hip: side("hipL", "hipR") } };
  }
  // which way the far end of a limb has to go, from its angle in the drawing (d) to the pose's (t); angles run from straight down, + to the right
  const way = (t, d) => { const x = Math.sin(t / D) - Math.sin(d / D), y = Math.cos(t / D) - Math.cos(d / D), h = x > 0 ? "right" : "left", v = y > 0 ? "down" : "up"; return Math.abs(x) > 2 * Math.abs(y) ? h : Math.abs(y) > 2 * Math.abs(x) ? v : `${v} and to the ${h}`; };
  // two shoulders (or hips) touched in the other order: the line would be upside down, which nobody draws
  function untangle(truth, drawn) { const o = { ...drawn }; for (const k of ["sh", "hip"]) { const [l, r] = [k + "L", k + "R"]; if (![l, r].every(x => o[x] && truth[x])) continue; const a = sub(truth[r], truth[l]), b = sub(o[r], o[l]); if ((a[0]*b[0] + a[1]*b[1]) < -.5 * len(a) * len(b)) [o[l], o[r]] = [o[r], o[l]]; } return o; }
  const OPEN = 10, side = x => x > 0 ? "right" : "left";
  // Findings: err is in units of the smallest difference worth saying (1 = just worth it)
  function compare(truth, drawn, support, secs) {
    drawn = untangle(truth, drawn); const ctx = context(truth, support), T = measure(truth, ctx), M = measure(drawn, ctx), out = [], num = secs >= 120, r = Math.round;
    const need = points(secs), missing = need.filter(k => !drawn[k]);
    const both = k => T[k] != null && M[k] != null;
    // a lean, curve or tilt: too little, too much (a push, never a fault) or the other way
    const dir = (key, tol, strong, name, words) => { if (!both(key) || tol > 26 || (key === "lean" || key === "sweep") && Math.abs(T.torso) > 90) return; strong = Math.max(strong, tol * .9); const t = T[key], sw = key === "sweep"; if (!sw && Math.abs(t) > 100) return; const e = sw ? M[key] - t : wrap(M[key] - t), d = t + e, past = Math.abs(d) - Math.abs(t);
      if (Math.abs(t) < strong) { out.push({ key, err: Math.abs(e) / tol * .8, plain: true, kind: Math.abs(e) > tol ? "extra" : "held", say: words.none(d) }); return; }
      if (Math.sign(t) !== Math.sign(d) && Math.abs(e) > tol) out.push({ key, err: Math.abs(e) / tol * 1.25, kind: "wrong way", say: words.wrong(t, d) });
      else if (past > 3 * tol) out.push({ key, err: past / tol / 3 + .2, kind: "past", say: words.past ? words.past(t, d) : `You went well past the pose there. Pull it back a little.` });
      else if (past > 0) out.push({ key, err: 0, kind: Math.abs(e) > tol ? "push" : "held", say: Math.abs(e) > tol ? words.push(t, d) : words.held(t, d), worth: Math.abs(t) / strong });
      else out.push({ key, err: Math.abs(e) / tol, kind: Math.abs(e) > tol ? "less" : "held", say: Math.abs(e) > tol ? words.less(t, d) : words.held(t, d), worth: Math.abs(t) / strong }); };
    // how much a careful tap can move each number: a point is good to about 1.2% of the figure's size, so short lines on the page say little
    const all = ["top", "pit", "hipL", "hipR", "footL", "footR"].map(k => truth[k]).filter(Boolean); let size = 0; for (const a of all) for (const b of all) size = Math.max(size, len(sub(a, b)));
    const s0 = .012 * size, turn = (L, f = 1.41) => 2 * f * s0 / Math.max(L, 1e-6) * D, wide = (t, n) => Math.hypot(t, n), hipT = mid(truth.hipL, truth.hipR);
    const baseT = support === "L" ? truth.footL : support === "R" ? truth.footR : mid(truth.footL, truth.footR), axis = len(sub(truth.pit, baseT));
    const deg = x => num ? ` (${Math.abs(r(x))}°)` : "";
    dir("lean", wide(5, turn(axis, 1.3)), 6, "lean", {
      less: (t, d) => `Lean the whole figure further ${side(t)}. ${num ? `The pose leans ${Math.abs(r(t))}°, yours ${Math.abs(r(d))}°.` : "Yours stands straighter than the pose."}`,
      wrong: t => `The whole figure leans ${side(t)}${deg(t)}. Yours goes the other way.`, push: t => `You pushed the lean to the ${side(t)}, and that gives it life.`, held: t => `The lean to the ${side(t)} is there.`,
      past: (t, d) => `You've leaned it well past the pose${num ? `: ${Math.abs(r(t))}° there, ${Math.abs(r(d))}° in yours` : ""}. Pull it back a little.`, none: d => `This one stands nearly upright over its ${support === "both" ? "feet" : "foot"}. Yours leans ${side(d)}.` });
    dir("sweep", axis < .45 * size ? 99 : wide(5, 220 * 1.1 * s0 / axis), 6, "sweep", {
      less: t => `Push the hips further ${side(t)}. The line from the neck to the standing foot bows out there${num ? ` by ${Math.abs(r(t))}% of its length` : ""}, and yours is straighter.`,
      wrong: t => `The hips swing out to the ${side(t)}. Yours swing the other way.`, push: () => "You pushed the main curve, and it works.", held: t => `The hips swing out to the ${side(t)}, and you caught it.`, past: () => "The main curve goes well past the pose. Pull it back a little.", none: d => `From neck to foot this one is close to a straight line. Yours bends to the ${side(d)}.` });
    dir("torso", wide(7, turn(len(sub(truth.pit, hipT)), 1.22)), 10, "torso", {
      less: (t, d) => `Tip the torso further ${side(t)}. ${num ? `It's at ${Math.abs(r(t))}° from upright, yours is at ${Math.abs(r(d))}°.` : "Yours sits more upright than the pose."}`,
      wrong: t => `The torso tips ${side(t)}${deg(t)}. Yours tips the other way.`, push: () => "You pushed the tip of the torso. That reads well.", held: t => Math.abs(t) > 70 ? `The torso lies almost flat, head to the ${side(t)}, and yours does too.` : `The torso tips ${side(t)}, just like the pose.`, past: (t, d) => `The torso tips well past the pose${num ? `: ${Math.abs(r(t))}° there, ${Math.abs(r(d))}° in yours` : ""}. Pull it back a little.`, none: d => `The torso is almost upright here. Yours tips ${side(d)}.` });
    if (num) for (const [key, name] of [["shoulders", "shoulder"], ["hips", "hip"]]) if (Math.abs(T[key] ?? 90) < 55) dir(key, wide(7, turn(len(key === "hips" ? sub(truth.hipL, truth.hipR) : sub(truth.shL, truth.shR)))), 8, name, {
      less: (t, d) => `Tilt the ${name} line more: its ${side(t)} end is higher. The pose has ${Math.abs(r(t))}°, yours ${Math.abs(r(d))}°.`, wrong: t => `The ${name} line tilts the other way: its ${side(t)} end is the higher one.`,
      push: () => `You pushed the tilt of the ${name}s. That's what makes a stance.`, held: t => `The ${name} line tilts up to the ${side(t)}, and yours does too.`, past: (t, d) => `The ${name} line tilts well past the pose: ${Math.abs(r(t))}° there, ${Math.abs(r(d))}° in yours.`, none: d => `The ${name} line is close to level. Yours rises to the ${side(d)}.` });
    // the legs' spread: in a short pose the big width of the figure is as much the gesture as its lean. At five minutes each limb has its own note.
    // the whole figure drawn too narrow (short poses, every point marked): the slope of the box around the points, which a push or a shaky hand moves by less than 4 degrees
    if (secs < 300 && !missing.length) { const box = p => { const x = need.map(k => p[k][0]), y = need.map(k => p[k][1]); return Math.atan2(Math.max(...y) - Math.min(...y), Math.max(...x) - Math.min(...x)) * D; }, e = box(drawn) - box(truth); out.push({ key: "shape", err: Math.max(0, e) / 4.5, kind: e > 4.5 ? "narrow" : "held", plain: true, say: "Make the whole figure wider. The pose reaches further from side to side." }); }
    if (secs < 300 && both("open") && T.open > 20) { const tl = wide(OPEN, turn(Math.min(len(sub(truth.footL, hipT)), len(sub(truth.footR, hipT))), 1.7)), e = M.open - T.open; if (tl < 30) out.push(e < -tl ? { key: "open", err: -e / tl, kind: "less", say: `Open the legs wider. ${num ? `They stand about ${r(T.open)}° apart, yours ${r(M.open)}°.` : "In the pose the feet are much further apart."}` }
      : e > 3 * tl ? { key: "open", err: e / tl / 3 + .2, kind: "past", say: `Bring the feet closer together. Yours stand wider than the pose.` } : { key: "open", err: e > 0 ? 0 : -e / tl, kind: e > tl ? "push" : "held", plain: e <= tl && (T.open < 55 || Math.abs(e) > .5 * tl), say: e > tl ? "You pushed the spread of the legs, and it works." : "The legs open about as wide as in the pose.", worth: .3 }); }
    // proportions only when there was time for them
    if (both("torsoLen")) {
      const q = (a, b, tol, big, small) => { tol = wide(tol, 1.8 * 1.41 * s0 * Math.hypot(1 / T[a], 1 / T[b])); if (tol > .45 || !both(a) || !both(b) || T[b] < 1e-6 || M[b] < 1e-6) return; const e = Math.log((M[a]/M[b]) / (T[a]/T[b])); out.push({ key: a + "/" + b, err: Math.abs(e) / tol, kind: Math.abs(e) > tol ? (e > 0 ? "long" : "short") : "held", say: Math.abs(e) > tol ? (e > 0 ? big : small)(r((Math.exp(Math.abs(e)) - 1) * 100)) : `${a === "headLen" ? "The head sits well against the torso" : "The legs and the torso are in proportion"}.`, worth: .6 }); };
      if (num) q("headLen", "torsoLen", .2, p => "Make the head smaller. It's large for this torso" + (num ? `, by about ${p}%.` : "."), p => "Make the head bigger. It's small for this torso" + (num ? `, by about ${p}%.` : "."));
      if (secs >= 300) {
      const s = (T.legL || 0) > (T.legR || 0) ? "L" : "R"; q("leg" + s, "torsoLen", .16, p => `Shorten the legs, or give the torso more length. The longer leg is about ${p}% too long.`, p => `Give the legs more length. The longer one is about ${p}% too short.`);
      const bent = {}; for (const k of ["thigh", "shin", "upper arm", "forearm"]) for (const z of "LR") if (both(k + z) && T[k + z + "Len"] > .35 * T.torsoLen) { const e = wrap(M[k + z] - T[k + z]), tl = wide(12, turn(T[k + z + "Len"])); if (tl > 22) continue; if (Math.abs(e) > tl) bent[k + z] = e;
        const up = { shin: "thigh", forearm: "upper arm" }[k]; if (up && bent[up + z] * e > 0) continue; // the part above carries this one along: say it once, there
        out.push({ key: k + z, limb: [k, z], err: Math.abs(e) / tl, kind: Math.abs(e) > tl ? "angle" : "held", say: Math.abs(e) > tl ? `Swing the marked ${k}: its ${{ thigh: "knee", shin: "ankle", "upper arm": "elbow", forearm: "wrist" }[k]} end belongs further ${way(T[k + z], M[k + z])}, by about ${Math.abs(r(e))}°.` : `The ${k} angles hold up.`, worth: .4 }); } }
    }
    return { T, M, out, missing, need };
  }
  // one thing that held, one thing to try
  function notes(truth, drawn, support, secs) {
    const c = compare(truth, drawn, support, secs), n = c.need.length;
    const low = ["footL", "footR"].filter(k => c.missing.includes(k)).length, gone = c.missing.length;
    if (n - gone < 3) return { ...c, keep: null, next: { key: "reach", say: "Too few points to read this one. Next time, put the whole figure down first: one line from head to foot, then the rest." } };
    const narrow = c.out.find(f => f.kind === "narrow"); // squeezing a figure turns its lines, which can pass for a push: no praise for that, and a note of its own only when nothing else is said
    const bad = c.out.filter(f => f.err > 1 && f.kind !== "held" && f.kind !== "push" && f !== narrow).sort((a, b) => b.err - a.err);
    const good = c.out.filter(f => ((f.kind === "push" && !narrow) || f.kind === "held") && !f.plain).sort((a, b) => (b.kind === "push") - (a.kind === "push") || (b.worth || 0) - (a.worth || 0));
    const LINE = ["lean", "sweep", "torso"], keep0 = good[0] || null;
    // never praise the push of the main line and fault that same line in one breath
    let keep = keep0, next = bad.find(f => !(keep0 && keep0.kind === "push" && LINE.includes(keep0.key) && LINE.includes(f.key) && f.kind !== "wrong way")) || null;
    if (keep && next && keep.kind === "push" && LINE.includes(keep.key) && LINE.includes(next.key)) keep = good.find(f => f.kind === "held" && !LINE.includes(f.key)) || null;
    // "the lean is there" beside "the torso tips too far" reads as two opinions about one thing
    if (keep && next && ["lean", "torso"].includes(keep.key) && ["lean", "torso"].includes(next.key)) keep = good.find(f => !["lean", "torso"].includes(f.key)) || null;
    const pushed = c.out.some(f => f.kind === "push");
    if ((low === 2 || (support.length === 1 && !drawn["foot" + support])) && secs <= 60) next = { key: "reach", say: "You ran out of time before the feet. Start with one line from the head to the standing foot, then hang the rest on it." };
    if (!next && narrow) { next = narrow; if (keep && keep.key === "open") keep = good.find(f => f.key !== "open") || null; }
    if (!keep && gone === 0 && !(next && next.kind === "wrong way")) keep = { key: "whole", say: "You got the whole figure on the page." };
    if (!next) next = { key: "clear", say: pushed ? "You went further than the pose, and it still reads. Same pose again in half the time." : secs >= 120 ? "Nothing here is off by more than I can measure. Try it again in half the time." : ["The big shape is there. Same pose again, and this time push it further than you see it.", "The big shape is there. Again, with half as many lines.", "That reads. Again, and this time put the weight in first.", "That reads. Again, with one line from head to foot before anything else."][Math.floor(Math.abs((drawn.top || drawn.pit || [0])[0]) * 997) % 4] };
    return { ...c, keep, next };
  }
  // a second try at the same pose: what became of last time's note
  const NAME = { shape: "width of the figure", open: "spread of the legs", lean: "lean", sweep: "main curve", torso: "tip of the torso", shoulders: "shoulder line", hips: "hip line", "headLen/torsoLen": "head size", "legL/torsoLen": "leg length", "legR/torsoLen": "leg length" };
  function since(truth, before, after, support, secs) {
    const a = notes(truth, before, support, secs), b = notes(truth, after, support, secs), key = a.next.key; if (key === "clear") return null;
    if (key === "reach") return b.next.key === "reach" ? null : { key, say: "Last time you ran out of time. This time the whole figure is there." };
    const f = b.out.find(o => o.key === key), g = a.out.find(o => o.key === key); if (!f || !g) return null; const name = NAME[key] || (f.limb ? f.limb[0] : null); if (!name) return null; const cut = g.err - f.err; // bench/since.js: under one unit, a shaky hand alone can do it
    if (f.err <= 1) return cut > 1 ? { key, better: 2, say: `Last time the ${name} was off. It's there now.` } : null; // closer than this is within a tap's wobble
    if (cut > 1) return { key, better: 1, say: `The ${name} is closer than last time, not there yet.` };
    if (cut < -1) return { key, better: -1, say: `The ${name} is further off than last time.` };
    return { key, better: 0, say: `The ${name} is about where it was last time.` };
  }
  const Read = { since, way, points, SAY, measure, context, compare, notes, ANY, TWO, FIVE };
  if (typeof module !== "undefined") module.exports = Read; else root.Read = Read;
})(typeof self !== "undefined" ? self : this);
