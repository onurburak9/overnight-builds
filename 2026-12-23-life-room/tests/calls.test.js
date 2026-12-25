const test = require("node:test"), assert = require("node:assert"), C = require("../calls.js");
// run a whole pose on a clock that ticks every `step` seconds and collect what is said
const run = (secs, step = .2, off = 0) => { const o = []; let b = secs; for (let t = off + step; b > 0; t += step) { const n = Math.max(0, secs - t), s = C.due(secs, b, n); if (s) o.push([Math.round(n), s]); b = n; } return o; };
test("each length says its calls once, at the right second", () => {
  assert.deepEqual(run(30), [[10, "Ten seconds."]]); assert.deepEqual(run(60), [[10, "Ten seconds."]]);
  assert.deepEqual(run(120), [[60, "Halfway."], [10, "Ten seconds."]]); assert.deepEqual(run(300), [[150, "Halfway."], [60, "One minute left."], [10, "Ten seconds."]]); assert.deepEqual(run(0), []); });
test("odd tick lengths never repeat or drop a call", () => { for (const st of [.05, .17, .33, .9, 1, 2.3]) for (const off of [0, .01, .11]) assert.deepEqual(run(300, st, off).map(x => x[1]), ["Halfway.", "One minute left.", "Ten seconds."], `${st} ${off}`); });
test("a tab that slept past a call doesn't say it late", () => { assert.equal(C.due(300, 200, 40), null); assert.equal(C.due(300, 200, 9), "Ten seconds."); assert.equal(C.due(300, 12, 3), null); });
test("a class: lengths are said when they change, and the last pose is announced", () => { const l = [30, 30, 60, 300]; assert.deepEqual(l.map((_, i) => C.opening(l, i)), ["Thirty seconds.", "", "One minute.", "Five minutes."]); assert.deepEqual(l.map((_, i) => C.closing(l, i)), ["Change.", "Change.", "Change. Last pose.", "Pencils down."]); assert.equal(C.opening([0], 0), "No clock."); });
