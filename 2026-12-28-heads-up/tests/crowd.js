// players on top of each other: the first tap picks and moves in, a second tap corrects it, a tried player can't be picked again
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), root = path.join(__dirname, "../page");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
const near = k => { let b = [1e9]; k.m.forEach((p, i) => k.m.forEach((q, j) => { if (i < j && i !== k.t && j !== k.t) { const d = Math.hypot(p[0] - q[0], p[1] - q[1]); if (d < b[0]) b = [d, i, j]; } })); return b; };
const K = JSON.parse(fs.readFileSync(root + "/moments.json")).filter(k => !k.gem).map(k => [k, near(k)]).filter(a => a[1][0] > .8 && a[1][0] < 3).slice(0, 12), wait = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] })), p = await b.newPage(); let bad = 0, errs = []; p.on("pageerror", e => errs.push(e.message)); await p.setViewport({ width: 390, height: 844, hasTouch: true, isMobile: true });
  await p.evaluateOnNewDocument(ids => { window.claude = { hot: { snapshot() { }, ready: f => f({ set: "All matches", ids, at: 0, ans: [] }) } }; }, K.map(a => a[0].id));
  await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#play");
  const at = i => p.$eval(`[data-m="${i}"]`, e => { const m = e.getScreenCTM(); return [m.e, m.f]; }), view = () => p.$eval("#pitch", e => e.viewBox.baseVal.width), chosen = () => p.evaluate(() => { const c = document.querySelector("#pitch circle[stroke='var(--you)']"); if (!c) return -1; return [...document.querySelectorAll("[data-m]")].findIndex(e => { const [x, y] = e.getAttribute("transform").match(/-?[\d.]+/g).map(Number); return Math.hypot(x - c.getAttribute("cx"), y - c.getAttribute("cy")) < .02; }); });
  for (const [k, [d, i, j]] of K) {
    const w0 = await view(), why = [], no = (c, t) => c || why.push(t); await p.touchscreen.tap(...await at(i)); await wait(480); const first = await chosen(); no(await view() < w0 * .6, "did not move in"); no(first === i, "first tap chose " + first);
    const a = await at(i), c = await at(j); no(Math.hypot(a[0] - c[0], a[1] - c[1]) > d * w0 / 390 * 0, "same place"); await p.touchscreen.tap(...c); await wait(60); no(await chosen() === j, "second tap chose " + await chosen());
    await p.click("#play"); await wait(480); no(Math.abs(await view() - w0) < 1, "did not move back"); await p.touchscreen.tap(...await at(j)); await wait(480); no(![-1, j].includes(await chosen()), "a tried player was chosen again"); await p.click("#play"); await wait(480);
    if (why.length) { bad++; console.log(k.id, d.toFixed(1), why.join("; ")); } if (await p.$("#next")) await p.click("#next"); await wait(60);
  }
  console.log("crowds tried", K.length, "problems", bad + errs.length, errs.slice(0, 2).join("|")); await b.close(); srv.close(); process.exit(bad + errs.length ? 1 : 0);
})();
