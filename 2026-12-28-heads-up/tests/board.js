// a board of your own: play every moment of the main pool by always choosing the most advanced teammate, then read the summary
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), out = process.argv[3], root = path.join(__dirname, "../page");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
const K = JSON.parse(fs.readFileSync(root + "/moments.json")).filter(k => !k.gem && !k.by).slice(0, 48);
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] })), p = await b.newPage(); let bad = 0; const ok = (n, v) => { if (!v) bad++; console.log(v ? "ok  " : "FAIL", n); }; p.on("pageerror", e => ok("error " + e.message, 0));
  await p.setViewport({ width: 390, height: 844 }); await p.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
  for (const [n, want] of [[8, /32 more moments/], [48, /Your board, 48 moments/]]) {
    await p.evaluateOnNewDocument(ids => { localStorage.clear(); window.claude = { hot: { snapshot() { }, ready: f => f({ set: "All matches", ids, at: 0, ans: [] }) } }; }, K.slice(0, n).map(k => k.id));
    await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#play");
    await p.evaluate(K => { const $ = i => document.getElementById(i), tap = i => { const m = document.querySelector(`[data-m="${i}"]`).getScreenCTM(); $("pitch").dispatchEvent(new MouseEvent("click", { clientX: m.e, clientY: m.f, bubbles: true })); $("play").click(); }; for (const k of K) { const o = k.m.map((m, i) => i).sort((a, b) => k.m[b][0] - k.m[a][0]); tap(o[0]); if (!$("mv")) tap(o[1]); $("next").click(); } }, K.slice(0, n));
    const t = await p.$eval("#mine", e => e.textContent); ok(`${n} moments: ${t.slice(0, 60)}`, want.test(t)); if (n === 48) { ok("always forward shows as forward", /You see the bold pass more often/.test(await p.$eval("#mine", e => e.textContent))); console.log(t); await p.screenshot({ path: out + "/mine.png" }); }
  }
  await p.click("#again"); ok("hidden in the next round", await p.$eval("#mine", e => getComputedStyle(e).display === "none")); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
