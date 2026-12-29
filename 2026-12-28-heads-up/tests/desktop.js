// node tests/desktop.js <folder with node_modules/puppeteer> <screenshot folder>: the side-by-side view, and moments the player reads and the machine doesn't
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), out = process.argv[3], root = path.join(__dirname, "../page"), Core = require("../page/core.js");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
const M = require(root + "/models.json"), K = require(root + "/moments.json").filter(k => !k.gem && !k.by), top = p => p.indexOf(Math.max(...p));
let bad = 0; const ok = (n, v) => { if (!v) bad++; console.log(v ? "ok  " : "FAIL", n); };
const miss = K.filter(k => top(Core.price(M, k).pick) !== k.t), ids = [];
// worked out here from the models, not read from the page: a cause is named only when taking it away makes the real receiver the first pick
const says = k => { const p = Core.price(M, k).pick[k.t], w = k.o.map((_, j) => Core.price(M, { ...k, o: k.o.filter((_, i) => i !== j) }).pick), v = w.map(a => a[k.t]), d = top(v), h = Core.price(M, { ...k, cf: null, came: null }).pick, D = top(w[d]) === k.t && v[d] >= p + .1, H = top(h) === k.t && h[k.t] >= p + .1; return D && (!H || v[d] >= h[k.t]) ? "defender" : H ? "history" : "none"; };
for (const w of ["history", "history", "defender", "defender", "defender", "none", "none", "none"]) ids.push(miss.find(k => !ids.includes(k) && says(k) === w) || miss.find(k => !ids.includes(k)));
const RX = { none: /^(?!.*(pink square|pink line))/, history: /pink line is how the ball got here/, defender: /defender in the pink square put the machine off/ };
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] }));
  for (const [w, h] of [[1080, 720], [1280, 720], [1440, 900], [1920, 1080]]) {
    const p = await b.newPage(), errs = []; p.on("pageerror", e => errs.push(e.message)); await p.setViewport({ width: w, height: h }); await p.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
    await p.evaluateOnNewDocument(ids => { window.claude = { hot: { snapshot() { }, ready: f => f({ set: "All matches", ids, at: 0, ans: [] }) } }; }, ids.map(k => k.id));
    await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#play");
    const fits = s => p.$eval(s, e => e.getBoundingClientRect().bottom <= innerHeight); let text = 1;
    ok(`${w} pitch, button and set picker on the first screen`, await fits("#pitch") && await fits("#play") && await fits("#set"));
    for (let i = 0; i < 8; i++) {
      await p.evaluate(t => { const e = document.querySelector(`[data-m="${t}"]`).getScreenCTM(); document.getElementById("pitch").dispatchEvent(new MouseEvent("click", { clientX: e.e, clientY: e.f, bubbles: true })); }, ids[i].t); await p.click("#play");
      if (!(await p.$("#mv"))) { ok(`${w} ${i} the right shirt was tapped`, false); break; }
      const m = await p.$eval("#more", e => e.textContent); if (!RX[says(ids[i])].test(m)) { text = 0; console.log(says(ids[i]), m); }
      if (i === 1) { ok(`${w} buttons and picker on the first screen after the answer`, await fits("#next") && await fits("#set")); await p.screenshot({ path: `${out}/d${w}-shown.png` }); } if (i === 7) { await p.click("#mv"); if (!(await p.$("[data-now]"))) ok(`${w} rings the machine's pick while moving`, false); } await p.click("#next");
    }
    ok(`${w} says what counted against each pass, as the models have it`, text); await p.waitForSelector("#again");
    ok(`${w} names the reads the machine missed`, /^You read .* first time\. The machine gave that [\d.]+%\. You beat it on 8 moments in all\./.test(await p.$eval("#more", e => e.textContent)) && (await p.$$("#list .won")).length === 8);
    // moving a player on the last moment must not follow you into the summary
    ok(`${w} the summary shows the real picture`, !(await p.$("[data-now]")) && !!(await p.$("[data-l]")));
    ok(`${w} no sideways scroll, no errors ${errs}`, !errs.length && await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await p.screenshot({ path: `${out}/d${w}-end.png` }); await p.close();
  }
  console.log("kinds in these eight:", ids.map(says).join(" ")); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
