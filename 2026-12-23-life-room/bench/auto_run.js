// node bench/auto_run.js OUT.json dev|test [part of parts] : place the dots on the 420 planted drawings by program, for bench/run.js (AUTO=OUT.json)
const A = require("./auto.js"), V = Object.fromEntries(require("./views.json").map(v => [v.id, v])), [out, half, part = 0, of = 1] = process.argv.slice(2), r = {}, M = {}; let i = 0;
for (const d of require("./drawings.json")) { if ((V[d.view].pose % 2 === 0) !== (half === "dev")) continue; if (i++ % of !== +part) continue; r[d.id] = A.guess(M[d.view] ||= A.model(V[d.view]), d.strokes); } require("fs").writeFileSync(out, JSON.stringify(r));
