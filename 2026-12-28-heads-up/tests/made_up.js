// node tests/made_up.js <folder with node_modules/puppeteer> [screenshot folder]: the made-up sample holds nothing from real matches and plays a full round
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), out = process.argv[3], root = path.join(__dirname, "../sample"), real = path.join(__dirname, "../page");
const read = f => fs.readFileSync(f, "utf8"), K = JSON.parse(read(root + "/moments.json")), BE = JSON.parse(read(root + "/before.json")), data = ["moments", "before", "readers", "teams"].map(f => read(`${root}/${f}.json`)).join("");
let bad = 0; const ok = (n, v) => { if (!v) bad++; console.log(v ? "ok  " : "FAIL", n); }, wait = t => new Promise(r => setTimeout(r, t));
if (fs.existsSync(real + "/moments.json")) {
  const L = JSON.parse(read(real + "/moments.json")), names = new Set(L.flatMap(k => [k.who, k.to, k.home, k.away, k.comp, ...k.then.map(s => s[1])]).concat(JSON.parse(read(real + "/readers.json")).map(r => r.p)));
  ok(`none of ${names.size} real names is in the sample`, ![...names].some(n => data.includes(JSON.stringify(n))));
  const at = new Set(L.map(k => k.ball + "|" + k.end)); ok("no real pass is in the sample", !K.some(k => at.has(k.ball + "|" + k.end)));
} else console.log("--   real files aren't here, so names weren't compared");
ok("same files as the page", ["core.js", "app.js", "models.json"].every(f => read(`${root}/${f}`) === read(`${real}/${f}`)));
ok("enough moments", K.filter(k => !k.gem).length >= 66 && K.filter(k => k.gem).length === 12);
ok("each receiver is there and not the passer", K.every(k => k.m[k.t] && k.who !== k.to && Math.hypot(k.m[k.t][0] - k.ball[0], k.m[k.t][1] - k.ball[1]) >= 4));
ok("every run-up fits its moment", K.every(k => !BE[k.id] || BE[k.id].m.length === k.m.length && BE[k.id].o.length === k.o.length));
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] }));
  await Promise.all([["phone", 390, 844], ["wide", 1360, 860]].map(async ([name, w, h]) => {
    const p = await (require("./tap.js")(await b.createBrowserContext())).newPage(), errs = []; p.on("pageerror", e => errs.push(e.message)); await p.setViewport({ width: w, height: h }); await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#play"); await wait(600);
    ok(name + " says it's made up", await p.$eval(".made", e => e.getBoundingClientRect().height > 20)); ok(name + " hides the sections on real players", await p.$eval("#boards", e => !e.getClientRects().length)); if (out) await p.screenshot({ path: `${out}/made-${name}.png` });
    for (let i = 0; i < 8; i++) { for (let t = 0; t < 2 && !(await p.$("#mv")); t++) { await p.evaluate(t => { const e = document.querySelector(`[data-m="${t}"]`).getScreenCTM(); document.getElementById("pitch").dispatchEvent(new MouseEvent("click", { clientX: e.e, clientY: e.f, bubbles: true })); }, t); await wait(450); if (await p.$eval("#play", e => e.disabled)) { await p.keyboard.press("ArrowRight"); } await p.click("#play"); await wait(450); } if (!(await p.$("#mv"))) { ok(name + " moment " + i, false); break; } await p.click("#next"); await wait(100); }
    ok(name + " round ends with a score", /points|Level/.test(await p.$eval("#ask", e => e.textContent))); ok(name + " text is whole", !/undefined|NaN/.test(await p.evaluate(() => document.body.innerText))); if (out) await p.screenshot({ path: `${out}/made-${name}-end.png`, fullPage: true }); ok(name + " no errors " + errs.join("|"), !errs.length);
  }));
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
