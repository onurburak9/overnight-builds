// node tests/pair.js <folder with node_modules/puppeteer> [screenshot folder]: two people on one phone
const http = require("http"), fs = require("fs"), path = require("path"), pp = require(process.argv[2] + "/node_modules/puppeteer"), out = process.argv[3], root = path.join(__dirname, "../page"), Core = require(root + "/core.js"), M = require(root + "/models.json");
const srv = http.createServer((q, r) => { const f = path.join(root, q.url === "/" ? "index.html" : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "content-type": { ".html": "text/html", ".js": "text/javascript", ".json": "application/json" }[path.extname(f)] }); fs.createReadStream(f).pipe(r); }).listen(0);
let bad = 0; const ok = (n, v) => { if (!v) bad++; console.log(v ? "ok  " : "FAIL", n); }, wait = t => new Promise(r => setTimeout(r, t)), byId = Object.fromEntries(require(root + "/moments.json").map(k => [k.id, k]));
const first = k => { const p = Core.price(M, k).pick; return p.indexOf(Math.max(...p)); };
async function run(b, name, w, h, touch) {
  const p = await b.newPage(), errs = []; p.on("pageerror", e => errs.push(e.message)); await p.setViewport({ width: w, height: h, hasTouch: touch, isMobile: touch });
  const open = async () => { await p.goto(`http://localhost:${srv.address().port}/`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("#acts .go"); }, txt = s => p.$eval(s, e => e.textContent), saved = () => p.evaluate(() => JSON.parse(localStorage.getItem("heads-up-round"))), say = (n, v) => ok(`${name} ${n}`, v), shot = n => out && p.screenshot({ path: `${out}/pair-${name}-${n}.png` });
  const tap = t => p.evaluate(t => { const e = document.querySelector(`[data-m="${t}"]`).getScreenCTM(); document.getElementById("pitch").dispatchEvent(new MouseEvent("click", { clientX: e.e, clientY: e.f, bubbles: true })); }, t), lock = () => p.evaluate(() => document.getElementById("play").click());
  const marks = () => p.evaluate(() => [...document.querySelectorAll("#pitch circle,#pitch path")].filter(e => /--(you|duo|bot)/.test(e.getAttribute("stroke") + e.getAttribute("fill"))).length);
  await p.evaluateOnNewDocument(() => { if (!sessionStorage.on) { localStorage.clear(); sessionStorage.on = 1; } }); await open(); await p.click("#two");
  say("header names both", /Yellow0.*Blue0/.test(await txt(".tally"))); say("no sideways scroll", await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  // what each does, moment by moment: right, wrong, or the same wrong one as the other
  const plan = [[1, 0], [0, 1], [1, 1], [0, 0], [2, 2], [1, 0], [0, 1], [1, 1]]; let want = [0, 0];
  for (let i = 0; i < 8; i++) {
    const r = await saved(), k = byId[r.ids[r.at]], miss = [...k.m.keys()].filter(j => j !== k.t), bot = first(k), pick = plan[i].map((g, s) => g === 1 ? k.t : g === 2 ? miss[0] : miss[s]), f = i % 2, names = ["Yellow", "Blue"];
    say(`${i} the first to guess changes`, (await txt("#ask")).startsWith(names[f] + " first.")); await tap(pick[f]); if (i === 0) { await wait(500); await shot("first"); } say(`${i} button says who is next`, (await txt("#play")) === `Lock it in, pass to ${names[1 - f]}`); await lock(); await wait(450);
    say(`${i} nothing on the pitch gives the first pick away`, await marks() === 0 && (await txt("#ask")).startsWith(names[1 - f] + ", your turn") && await p.$eval("#play", e => e.disabled)); if (i === 0) await shot("second");
    if (i === 1) { await open(); say("a reload between the two guesses keeps the first", (await txt("#ask")).startsWith("Yellow, your turn") && (await saved()).ans[1][1] === pick[1]); }
    await tap(pick[1 - f]); await lock(); const now = await saved(), a = now.ans[i]; say(`${i} both picks kept as made`, a[0] === pick[0] && a[1] === pick[1]);
    pick.forEach((j, s) => want[s] += j === k.t ? bot === k.t ? 1 : 2 : 0);
    const head = await txt("#ask"), said = pick[0] === k.t ? pick[1] === k.t ? "You both had it." : "Yellow had it." : pick[1] === k.t ? "Blue had it." : pick[0] === pick[1] ? "You made the same wrong guess." : "Neither of you had it.";
    say(`${i} says who had it`, head === `It went to ${k.to}. ${said}`); say(`${i} score`, await txt("#ty") === String(want[0]) && await txt("#tb") === String(want[1]));
    if (i === 0 || i === 3) { await wait(4500); await shot("shown" + i); }
    if (i === 5) { await p.evaluate(() => document.querySelector("#gems button").click()); say("a gallery pass is not a two-player moment", /The machine gave it/.test(await txt("#ask"))); await p.click("#next"); say("and comes back to the same place", await txt("#at") === "6 of 8" && await p.$("#mv")); await p.click("#mv"); await p.click("#back"); }
    await p.click("#next");
  }
  say("summary names the winner", await txt("#ask") === (want[0] === want[1] ? `Level, ${want[0]} points each.` : `${want[0] > want[1] ? "Yellow" : "Blue"} wins, ${Math.max(...want)} points to ${Math.min(...want)}.`)); say("and counts", /Yellow named 4 of 8, Blue 4, the machine \d\./.test(await txt("#more")));
  say("list adds up", await p.evaluate(() => [["y", "ty"], ["b", "tb"]].every(([c, e]) => +document.getElementById(e).textContent === [...document.querySelectorAll("#list ." + c)].reduce((s, x) => s + +x.textContent.match(/\d/)[0], 0)))); await wait(300); if (out) await p.screenshot({ path: `${out}/pair-${name}-end.png` });
  await open(); say("a reload keeps the summary", /wins|Level/.test(await txt("#ask")) && await p.$("#again")); await p.click("#list button"); say("a moment opens from the list", await p.$("#mv")); await p.click("#next"); say("and goes back", await p.$("#again"));
  const st = await p.evaluate(() => JSON.parse(localStorage.getItem("heads-up-v2"))); say("your own record is untouched", !st.seen && !st.best && st.duo.length === 8);
  const old = (await saved()).ids; await p.click("#again"); say("another eight brings new moments", !(await saved()).ids.some(i => old.includes(i)) && (await txt("#ask")).startsWith("Yellow first."));
  if (!touch) { await p.evaluate(() => document.getElementById("pitch").focus()); await p.keyboard.press("ArrowRight"); await p.keyboard.press("Enter"); say("works by keyboard", (await txt("#ask")).startsWith("Blue, your turn")); }
  // both rounds are kept: the friend's one with its place and score, and the solo one started now
  await p.click("#two"); await tap(0); const solo = await saved(); await p.click("#two"); say("the two-player round waits", (await txt("#ask")).startsWith(touch ? "Yellow first." : "Blue, your turn"));
  await p.click("#two"); say("and so does the solo one", (await saved()).ids.join() === solo.ids.join());
  // today's eight played with a friend can't be cashed in alone
  await p.click("#two"); await p.select("#set", "Today's eight"); const round = async n => { for (let i = 0; i < 8; i++) { const r = await saved(), t = byId[r.ids[r.at]].t; for (let j = 0; j < n; j++) { await tap(t); await lock(); await wait(j || n < 2 ? 0 : 60); } await p.click("#next"); } };
  await round(2); say("rounds won are counted", !/Rounds won/.test(await txt("#more")) || /Rounds won: Yellow \d, Blue \d\./.test(await txt("#more"))); await p.click("#solo"); await p.select("#set", "Today's eight"); await round(1); const s2 = await p.evaluate(() => JSON.parse(localStorage.getItem("heads-up-v2"))); say("known answers don't count", !Object.keys(s2.seen || {}).length && !s2.best && !/best/.test(await txt("#ask")));
  await p.click("#again"); // a double tap on the guess must not press the button that replaces it
  { const r = await saved(), k = byId[r.ids[r.at]]; await tap(k.t); const q = await p.$eval("#play", e => { const c = e.getBoundingClientRect(); return [c.x + 20, c.y + c.height / 2]; }); for (const ms of [0, 150]) { await wait(ms); touch ? await p.touchscreen.tap(...q) : await p.mouse.click(...q); } await wait(100); say("a double tap stays on the answer", /^Yes, /.test(await txt("#ask")) && await p.$("#mv") && await txt("#at") === "1 of 8"); }
  await p.click("#two"); await p.click("#two"); say("back to playing the machine", /You\d.*Machine\d/.test(await txt(".tally")) && !(await p.evaluate(() => document.body.classList.contains("two")))); say("no errors " + errs, !errs.length); await p.close();
}
(async () => { const b = await pp.launch({ args: ["--no-sandbox"] }); await Promise.all([["phone", 390, 844, true], ["desktop", 1440, 900, false]].map(async a => run(require("./tap.js")(await b.createBrowserContext()), ...a))); await b.close(); srv.close(); process.exit(bad ? 1 : 0); })().catch(e => { console.log("FAIL", e); process.exit(1); });
