// numbered pictures of moments, with no machine numbers and no answers, for a blind guess by a fresh reader
const pp = require(process.argv[2] + "/node_modules/puppeteer"), fs = require("fs"), http = require("http"), path = require("path"), out = process.argv[3], n = +process.argv[4], from = +process.argv[5] || 0, root = path.join(__dirname, "../page");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] })), p = await b.newPage(); await p.setViewport({ width: 1000, height: 800 });
  const K = JSON.parse(fs.readFileSync(root + "/moments.json")).filter(k => !k.gem).sort((a, b) => a.id < b.id ? -1 : 1).slice(from, from + n), key = [];
  await p.evaluateOnNewDocument(ids => { window.claude = { hot: { snapshot() { }, ready: f => f({ set: "All matches", ids, at: 0, ans: [] }) } }; }, K.map(k => k.id));
  await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#play");
  for (let i = 0; i < n; i++) {
    await p.evaluate(() => document.querySelectorAll("[data-m]").forEach(e => { const [x, y] = e.getAttribute("transform").match(/-?[\d.]+/g).map(Number), t = document.createElementNS("http://www.w3.org/2000/svg", "text"), u = document.getElementById("pitch").viewBox.baseVal.width / 1000; t.textContent = e.dataset.m; for (const [k, v] of Object.entries({ x, y: y + 6 * u, "text-anchor": "middle", "font-size": 17 * u, fill: "#c00" })) t.setAttribute(k, v); e.parentNode.append(t); }));
    await (await p.$("#pitch")).screenshot({ path: `${out}/${String(i).padStart(2, "0")}.png` });
    // step on without showing the answer
    for (let t = 0; t < 2 && !(await p.$("#next")); t++) { await p.evaluate(() => document.getElementById("pitch").focus()); await p.keyboard.press("ArrowRight"); await p.click("#play"); } if (i < n - 1) { await p.click("#next"); await p.waitForFunction(() => document.getElementById("play")); }
    key.push([K[i].id, K[i].t]);
  }
  fs.writeFileSync(out + ".key.json", JSON.stringify(key)); await b.close(); srv.close();
})();
