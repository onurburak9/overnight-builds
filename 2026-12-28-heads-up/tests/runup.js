// the run into the freeze: node tests/runup.js <folder with node_modules/puppeteer> <screenshot folder>
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), out = process.argv[3], root = path.join(__dirname, "../page");
const M = JSON.parse(fs.readFileSync(root + "/moments.json")), BE = JSON.parse(fs.readFileSync(root + "/before.json"));
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url.split("?")[0]); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
let bad = 0; const ok = (n, v) => { if (!v) bad++; console.log(v ? "ok  " : "FAIL", n); }, wait = ms => new Promise(r => setTimeout(r, ms));
const withRun = M.filter(m => BE[m.id] && !m.gem && !m.by).sort((a, b) => BE[b.id].dt - BE[a.id].dt), without = M.filter(m => !BE[m.id] && !m.gem && !m.by);
ok("every run-up fits its moment", M.every(m => !BE[m.id] || BE[m.id].m.length === m.m.length && BE[m.id].o.length === m.o.length && BE[m.id].dt >= .8 && BE[m.id].dt <= 3));
ok("every teammate is traced", Object.values(BE).every(b => b.m.every(Boolean)));
ok("nobody runs faster than people do", M.every(m => { const b = BE[m.id]; return !b || [...m.m.map((p, i) => [p, b.m[i]]), ...m.o.map((p, i) => [p, b.o[i]])].every(([p, q]) => !q || Math.hypot(p[0] - q[0], p[1] - q[1]) <= 9 * b.dt + 1.2); }));
(async () => {
  const all = await pp.launch({ args: ["--no-sandbox"] }), url = `http://localhost:${srv.address().port}/`;
  await Promise.all([["phone", 390, 844, true], ["wide", 1360, 860, false]].map(async ([name, w, h, touch]) => {
    const errs = [], open = async (ids, extra = {}, calm) => {
      const b = await all.createBrowserContext(), p = await b.newPage(); p.on("pageerror", e => errs.push(e.message)); await p.setViewport({ width: w, height: h, hasTouch: touch, isMobile: touch }); if (calm) await p.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
      await p.evaluateOnNewDocument(v => { if (!localStorage.getItem("heads-up-round")) localStorage.setItem("heads-up-round", v); }, JSON.stringify({ set: "All matches", ids, at: 0, ans: [], two: false, back: 0, key: 5, ...extra })); await p.goto(url); await p.waitForSelector("[data-m]"); return p;
    };
    const spots = p => p.$$eval("[data-m],[data-o]", a => a.map(e => e.getAttribute("transform")).join("|")), ids = withRun.slice(0, 8).map(m => m.id), dt = BE[ids[0]].dt * 1000;
    let p = await open(ids); const a = await spots(p); await wait(250); const b = await spots(p); if (out) await p.screenshot({ path: `${out}/${name}-runup.png` }); await wait(dt + 500); const c = await spots(p); await wait(200);
    ok(name + " players move, then freeze", a !== b && b !== c && c === await spots(p));
    // the freeze is exactly the picture the game has without a run-up
    const q = await open(ids, {}, true); ok(name + " and freeze where the moment has them", c === await spots(q)); ok(name + " still for reduced motion, no button", !(await q.$("#rerun")));
    ok(name + " it can be run again", !!(await p.$("#rerun"))); await p.click("#rerun"); await wait(300); ok(name + " running again", c !== await spots(p));
    const at = async i => p.$eval(`[data-m="${i}"]`, e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }), tap = async xy => touch ? p.touchscreen.tap(...xy) : p.mouse.click(...xy);
    { const r = await p.$eval('#pitch', e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }); await tap(r); } await wait(120); ok(name + " a tap skips to the freeze and picks nobody", c === await spots(p) && await p.$eval("#play", e => e.disabled));
    const k = M.find(m => m.id === ids[0]), wrong = k.m.findIndex((m, i) => i !== k.t); await tap(await at(wrong)); await wait(500); ok(name + " the next tap picks", !(await p.$eval("#play", e => e.disabled)));
    await p.click("#rerun"); await wait(200); await p.click("#play"); await wait(500); const g = await p.evaluate(() => JSON.parse(localStorage.getItem("heads-up-round")).ans[0]); ok(name + " a guess in mid-run counts once and stops it", g.length === 1 && g[0] >= 0);
    const s1 = await spots(p); await wait(300); ok(name + " a wrong guess doesn't run by itself", s1 === await spots(p));
    p = await open([...without.slice(0, 1).map(m => m.id), ...ids.slice(0, 7)]); const s = await spots(p); await wait(300); ok(name + " a moment without earlier pictures just stands still", s === await spots(p) && !(await p.$("#rerun")));
    p = await open(ids, { clock: true }); await p.mouse.click(5, 5); await wait(400); const full = await p.$eval("#clk i", e => e.style.transform); await wait(dt + 900); const less = await p.$eval("#clk i", e => e.style.transform);
    ok(name + " the clock waits for the freeze", full === "scaleX(1)" && less !== full && !(await p.$("#rerun")));
    p = await open(ids, { two: true, ans: [] }); await wait(dt + 500); ok(name + " two players can run it again", !!(await p.$("#rerun")));
    // skipping by key never guesses; the picture a replay ends on is the whole pitch, also from mid-zoom
    p = await open(ids); await wait(dt + 400); await p.$eval('#pitch', e => e.focus()); await p.keyboard.press("ArrowRight"); const left = () => p.evaluate(() => (JSON.parse(localStorage.getItem("heads-up-round")).ans[0] || []).length);
    for (const key of ["Enter", "Escape", " "]) { await p.focus("#rerun"); await p.keyboard.press("Enter"); await wait(150); const run = await spots(p); await p.keyboard.press(key); await wait(80); ok(`${name} ${key === " " ? "Space" : key} skips without guessing or scrolling`, run !== c && c === await spots(p) && !(await left()) && await p.evaluate(() => scrollY < 5)); }
    const box = () => p.$eval("#pitch", e => e.getAttribute("viewBox")), whole = await box(), k2 = M.find(m => m.id === ids[0]);
    for (let i = 0; i < k2.m.length; i++) { await tap(await at(i)); await wait(90); await p.click("#rerun"); await wait(60); await tap(await at(0)); await wait(450); if (await p.$("#out")) await p.click("#out"); await wait(450); if (await box() !== whole) { ok(name + " view stuck after player " + i, false); break; } if (i === 3) { ok(name + " view never sticks part way", true); break; } }
    // a run nobody can see waits
    p = await open(ids); await p.evaluate(() => scrollTo(0, 1500)); await wait(200); await wait(dt + 600); const off = await spots(p); await p.evaluate(() => scrollTo(0, 0)); await wait(300); ok(name + " the run waits while the pitch is out of sight", off !== c && off !== await spots(p)); await wait(dt + 400); ok(name + " and then plays", c === await spots(p));
    p = await open(["none"]); const first = await p.evaluate(() => JSON.parse(localStorage.getItem("heads-up-round")).ids); ok(name + " a new round opens on a moment that runs", first.length === 8 && new Set(first).size === 8 && !!BE[first[0]]);
    if (touch) { p = await open(ids); await wait(dt + 400); const r = await p.$eval("#rerun", e => e.getBoundingClientRect().bottom); ok(name + " the button is on the first screen", r < h); if (out) await p.screenshot({ path: `${out}/${name}-frozen.png` }); }
    ok(name + " no errors " + errs.join(), !errs.length);
  }));
  await all.close(); srv.close(); console.log(bad ? bad + " failed" : "all fine"); process.exit(bad ? 1 : 0);
})();
