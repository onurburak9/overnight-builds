// node tests/hint.js <folder with node_modules/puppeteer> [screenshot folder]: the hint helps and gives nothing away
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), root = path.join(__dirname, "../page"), K = require(root + "/moments.json").filter(k => !k.gem && !k.by), Core = require(root + "/core.js");
// every moment is served twice, once with another teammate marked as the receiver and the pass ending there: the hint must look the same
const lie = JSON.stringify(require(root + "/moments.json").map(k => { const t = (k.t + 1) % k.m.length; return { ...k, t, to: "Somebody Else", end: k.m[t].slice(0, 2) }; })); let lying = false;
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); if (lying && /moments/.test(f)) return r.end(lie); fs.createReadStream(f).pipe(r); }).listen(0);
let bad = 0; const ok = (n, v) => { if (!v) bad++; console.log(v ? "ok  " : "FAIL", n); };
(async () => {
  const b = await pp.launch({ args: ["--no-sandbox"] }), p = await b.newPage(), errs = []; p.on("pageerror", e => errs.push(e.message)); await p.setViewport({ width: 390, height: 844 });
  const pick = K.filter((_, i) => i % 6 === 0).slice(0, 64), see = {};
  for (const l of [false, true]) { lying = l; see[l] = []; for (let i = 0; i < pick.length; i += 8) {
    const set = pick.slice(i, i + 8), ans = set.map(k => [[...k.m.keys()].find(j => j !== k.t && j !== (k.t + 1) % k.m.length)]);
    for (let at = 0; at < set.length; at++) {
      await p.evaluateOnNewDocument(r => localStorage.setItem("heads-up-round", r), JSON.stringify({ set: "All matches", ids: set.map(k => k.id), at, ans: ans.slice(0, at + 1), key: 1 }));
      await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#tip"); await p.click("#tip");
      see[l].push(await p.evaluate(() => document.getElementById("pitch").innerHTML.replace(/Somebody Else/g, "") + document.getElementById("more").textContent + document.getElementById("pitch").getAttribute("viewBox")));
      if (!l && at === 0) { const T = Core.thumb(set[0]), n = await p.$$eval("[data-tip]", a => a.length), left = T.out.filter((o, j) => j !== ans[0][0]), want = left.filter(o => !o).length || left.length; ok(`${set[0].id} a number for everyone still in it (${n} of ${want})`, n === want && !(await p.$("#tip"))); if (i === 0 && process.argv[3]) await p.screenshot({ path: process.argv[3] + "/hint.png" }); }
    } } }
  ok(`the hint is the same whoever got the ball (${pick.length} moments)`, see[false].every((s, i) => s === see[true][i])); ok("and really shows something", see[false].every(s => /data-tip/.test(s))); ok("no errors " + errs, !errs.length);
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log("FAIL", e.message); process.exit(1); });
