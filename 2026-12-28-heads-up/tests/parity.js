const fs = require("fs"), C = require("../page/core.js"), dir = __dirname + "/../page/";
const M = JSON.parse(fs.readFileSync(dir + "models.json")), K = JSON.parse(fs.readFileSync(process.argv[2]));
const t = performance.now(), r = K.map(k => C.price(M, k)); console.error("ms per frame", ((performance.now() - t) / K.length).toFixed(2));
console.log(JSON.stringify(r));
