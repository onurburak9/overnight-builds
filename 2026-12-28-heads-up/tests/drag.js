// node tests/drag.js <folder with node_modules/puppeteer> [from]: 65 moments at 720 px, the first defender dragged into the way of the pass the machine likes best, with a real mouse; the numbers must change every time
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), from = +process.argv[3] || 0, root = path.join(__dirname, "../page");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
const K = require(root + "/moments.json").filter(k => !k.gem && !k.by).slice(from, from + 65);
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] })), p = await b.newPage(); await p.setViewport({ width: 720, height: 900 }); await p.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
  await p.evaluateOnNewDocument(ids => { window.claude = { hot: { snapshot() { }, ready: f => f({ set: "All matches", ids, at: 0, ans: [] }) } }; }, K.map(k => k.id));
  await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#play"); let bad = 0;
  const at = s => p.$eval(s, e => { const m = e.getScreenCTM(); return [m.e, m.f]; }), into = () => p.evaluate(() => { const m = (e, f) => { const r = document.querySelector(e).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }, a = m("[data-now]"), b = m("#ball"); return [0, 1].map(i => a[i] * .7 + b[i] * .3); }), nums = () => p.evaluate(() => [...document.querySelectorAll("#pitch text")].map(t => t.textContent).join());
  for (let i = 0; i < K.length; i++) {
    await p.evaluate(t => { const e = document.querySelector(`[data-m="${t}"]`).getScreenCTM(); document.getElementById("pitch").dispatchEvent(new MouseEvent("click", { clientX: e.e, clientY: e.f, bubbles: true })); document.getElementById("play").click(); document.getElementById("mv").click(); }, K[i].t);
    const was = await nums(), o = await at('[data-o="0"]'), c = await into();
    await p.mouse.move(...o); await p.mouse.down(); await p.mouse.move(...c, { steps: 6 }); await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))); await p.mouse.up(); const now = await nums();
    if (now === was) { bad++; console.log("no change", K[i].id, "moved", Math.hypot(o[0] - c[0], o[1] - c[1]).toFixed(0), "px"); } await p.click("#next");
  }
  console.log("dragged", K.length, "no change", bad); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
