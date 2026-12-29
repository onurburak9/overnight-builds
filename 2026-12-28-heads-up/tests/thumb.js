// node tests/thumb.js <file from model/thumb_checks.py>: the page's rule of thumb is the one that was tested
const C = require("../page/core.js"), K = require("../page/moments.json"), want = JSON.parse(require("fs").readFileSync(process.argv[2])); let bad = 0, n = 0;
for (const k of K) if (want[k.id]) { n++; const z = C.thumb(k).z; if (z.some((v, i) => Math.abs(v - want[k.id][i]) > 1e-3)) bad++; }
console.log("moments", n, "different", bad); process.exit(bad || n < 390 ? 1 : 0);
