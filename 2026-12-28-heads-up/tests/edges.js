// node tests/edges.js <folder with node_modules/puppeteer>: leaving things half way, reloading, and the keyboard
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), root = path.join(__dirname, "../page");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
let bad = 0; const ok = (n, v) => { if (!v) bad++; console.log(v ? "ok  " : "FAIL", n); }, wait = t => new Promise(r => setTimeout(r, t)), byId = Object.fromEntries(require(root + "/moments.json").map(k => [k.id, k]));
(async () => {
  const b = require("./tap.js")(await pp.launch({ args: ["--no-sandbox"] })), p = await b.newPage(), errs = []; p.on("pageerror", e => errs.push(e.message)); await p.setViewport({ width: 1440, height: 900 });
  const open = async () => { await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#acts .go"); }, txt = s => p.$eval(s, e => e.textContent), saved = () => p.evaluate(() => JSON.parse(localStorage.getItem("heads-up-round")));
  // answer the moment on show, rightly or wrongly
  const play = async good => { const r = await saved(), k = byId[r.ids[r.at]], n = [...k.m.keys()].filter(i => i !== k.t); for (const t of good ? [k.t] : n.slice(0, 2)) await p.evaluate(t => { const e = document.querySelector(`[data-m="${t}"]`).getScreenCTM(); document.getElementById("pitch").dispatchEvent(new MouseEvent("click", { clientX: e.e, clientY: e.f, bubbles: true })); document.getElementById("play").click(); }, t); };
  const round = async good => { for (let i = 0; i < 8; i++) { await play(good); await p.click("#next"); } }, faded = () => p.$eval("#pitch", e => e.classList.contains("run"));
  await open(); await play(false); await p.click("#next"); await play(true); const mid = await txt(".tally"), where = await txt("#where"); await open();
  ok("a reload keeps the round, the score and the place", await txt(".tally") === mid && await txt("#where") === where && await txt("#at") === "2 of 8"); await p.click("#next");
  for (let i = 2; i < 7; i++) { await play(false); await p.click("#next"); } await play(false); await p.click("#run"); for (let t = 0; t < 30 && !(await faded()); t++) await wait(100);
  ok("the replay was running", await faded()); await p.click("#next"); ok("the summary is never left faded", !(await faded()) && !!(await p.$("#again")));
  await p.evaluate(() => document.querySelectorAll("#gems button")[0].click()); await p.evaluate(() => document.querySelectorAll("#gems button")[1].click()); await p.click("#next"); ok("two gallery passes in a row still lead back to the summary", !!(await p.$("#again")));
  await open(); ok("a reload keeps the summary", !!(await p.$("#again")));
  await p.focus("nav a"); await p.keyboard.press("Enter"); await wait(100); ok("Enter on a link leaves the game alone", !!(await p.$("#again")));
  await p.click("#daily"); await play(true); await p.click("#next"); const day = await txt("#where"); await open(); ok("today's eight survives a reload", await txt("#where") === day && await p.$eval("#set", e => e.value) === "Today's eight");
  for (let i = 1; i < 8; i++) { await play(true); await p.click("#next"); } ok("a clean round is the best", /16 points .*Your best round yet\./.test(await txt("#ask")));
  await p.select("#set", "All matches"); await p.select("#set", "Today's eight"); await round(false); ok("a worse go at the same eight is not", /Your best is 16\./.test(await txt("#ask"))); await open(); ok("nor after a reload", /Your best is 16\./.test(await txt("#ask")));
  await p.evaluate(() => { const r = JSON.parse(localStorage.getItem("heads-up-round")); r.day--; localStorage.setItem("heads-up-round", JSON.stringify(r)); }); await open(); ok("yesterday's eight is not today's", await p.$eval("#set", e => e.value) === "All matches" && await txt("#at") === "1 of 8");
  await p.evaluate(() => document.getElementById("pitch").focus()); await p.keyboard.press("ArrowRight"); await p.focus("#play"); await p.keyboard.press("ArrowRight"); await p.keyboard.press("ArrowRight"); ok("the keyboard keeps its place while choosing", await p.evaluate(() => document.activeElement.id) === "play");
  await p.keyboard.press("Enter"); if (await p.$("#play")) { await p.evaluate(() => document.getElementById("pitch").focus()); await p.keyboard.press("ArrowRight"); await p.focus("#play"); await p.keyboard.press("Enter"); } ok("and lands on Next moment after the answer", await p.evaluate(() => document.activeElement.id) === "next");
  await p.evaluate(() => { localStorage.setItem("heads-up-round", "{broken"); }); await open(); ok("a damaged save starts a fresh round", await txt("#at") === "1 of 8"); ok("no errors " + errs, !errs.length);
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
