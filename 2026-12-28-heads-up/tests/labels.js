// how often numbers cover each other or a shirt, over every moment with the answer shown; prints a count and saves a few pictures
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), out = process.argv[3], root = path.join(__dirname, "../page");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
const K = JSON.parse(fs.readFileSync(root + "/moments.json"));
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] })), p = await b.newPage(); await p.setViewport({ width: 390, height: 844 }); await p.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
  await p.evaluateOnNewDocument(ids => { window.claude = { hot: { snapshot() { }, ready: f => f({ set: "All matches", ids, at: 0, ans: [] }) } }; }, K.map(k => k.id));
  await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#play"); // the label sizes depend on the font, so wait for it and say whether it came
  const font = await p.evaluate(async () => { await Promise.race([document.fonts.load("800 16px 'Saira Condensed'"), new Promise(r => setTimeout(r, 8000))]); return [...document.fonts].some(f => /Saira Condensed/.test(f.family) && f.status === "loaded"); });
  const r = await p.evaluate(async n => {
    let clash = 0, total = 0, hidden = 0, off = 0; const worst = [], $ = i => document.getElementById(i);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < 2 && !$("mv"); j++) { const e = document.querySelector(`[data-m="${j}"]`).getScreenCTM(); $("pitch").dispatchEvent(new MouseEvent("click", { clientX: e.e, clientY: e.f, bubbles: true })); $("play").click(); }
      const R = $("pitch").getBoundingClientRect(), T = [...document.querySelectorAll("#pitch text")].map(e => { const q = e.getBoundingClientRect(); return [q.x + q.width / 2, q.y + q.height / 2, q.width / 2 - 1, 6, q]; }), S = [...document.querySelectorAll("[data-m],[data-o]")].map(e => { const m = e.getScreenCTM(); return [m.e, m.f, 7, 7]; });
      const hit = (a, b) => Math.abs(a[0] - b[0]) < a[2] + b[2] - 1 && Math.abs(a[1] - b[1]) < a[3] + b[3] - 1; let c = 0;
      T.forEach((t, x) => { total++; if (t[4].left < R.left - 1 || t[4].right > R.right + 1 || t[4].top < R.top - 4) off++; T.slice(x + 1).forEach(u => { if (hit(t, u)) { clash++; c += 2; } }); S.forEach(u => { if (hit(t, u)) { hidden++; c++; } }); });
      worst.push([c, i]); if (i < n - 1) $("next").click();
    }
    return { total, clash, hidden, off, worst: worst.sort((a, b) => b[0] - a[0]).slice(0, 6) };
  }, K.length);
  console.log(JSON.stringify({ font, ...r })); await b.close(); srv.close();
})();
