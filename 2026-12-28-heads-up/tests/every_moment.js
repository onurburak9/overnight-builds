// every moment in the game, guessed right the first time, right the second time, and wrong twice; at phone and desktop width
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), root = path.join(__dirname, "../page");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
const K = JSON.parse(fs.readFileSync(root + "/moments.json"));
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] })); let bad = 0, n = 0;
  await Promise.all([[390, 844, 0], [390, 844, 1], [390, 844, 2], [1360, 860, 0]].map(async ([w, h, mode]) => {
    const p = await b.newPage(), errs = []; p.on("pageerror", e => errs.push(e.message)); await p.setViewport({ width: w, height: h }); await p.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
    await p.evaluateOnNewDocument(ids => { window.claude = { hot: { snapshot() { }, ready: f => f({ set: "All matches", ids, at: 0, ans: [] }) } }; }, K.map(k => k.id));
    await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#play");
    const r = await p.evaluate(async (T, mode) => {
      const out = [], $ = i => document.getElementById(i), tap = i => { const e = document.querySelector(`[data-m="${i}"]`), m = e.getScreenCTM(); $("pitch").dispatchEvent(new MouseEvent("click", { clientX: m.e, clientY: m.f, bubbles: true })); };
      for (let i = 0; i < T.length; i++) {
        const N = document.querySelectorAll("[data-m]").length, w = [...Array(N).keys()].filter(j => j !== T[i]), R = $("pitch").getBoundingClientRect(), g = [[T[i]], [w[i % w.length], T[i]], [w[i % w.length], w[(i + 1) % w.length]]][mode], why = [];
        for (const e of document.querySelectorAll("[data-m],[data-o]")) { const m = e.getScreenCTM(); if (m.e < R.left + 4 || m.e > R.right - 4 || m.f < R.top + 4 || m.f > R.bottom - 4) why.push(`player off screen at ${m.e | 0},${m.f | 0}`); }
        for (const j of g) { tap(j); if ($("play").disabled) why.push("tap on " + j + " did nothing"); $("play").click(); }
        if (!$("mv")) why.push("no answer shown: " + $("ask").textContent.slice(0, 50)); else if (/undefined|NaN|null/.test($("ask").textContent + $("more").textContent + $("pitch").innerHTML)) why.push("bad text " + $("more").textContent);
        const said = +/^Yes/.test($("ask").textContent); if ($("mv") && said !== +(mode < 2)) why.push("verdict wrong"); if ($("mv") && !!document.querySelector("[data-off]") !== /pink square/.test($("more").textContent)) why.push("square and sentence disagree"); if (why.length) out.push([i, ...why]); if (!$("next")) { out.push(["stuck at", i]); break; } if (i < T.length - 1) $("next").click();
      }
      return out;
    }, K.map(k => k.t), mode);
    n += K.length; bad += r.length + errs.length; console.log(w, ["right first", "right second", "wrong twice"][mode], "problems", r.length, JSON.stringify(r.slice(0, 5)), errs.slice(0, 2).join("|"));
  }));
  console.log("moments tried", n, "problems", bad); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
