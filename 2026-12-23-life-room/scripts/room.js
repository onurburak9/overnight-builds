// node scripts/sheet.js FILE FROM TO TURNS OUT : contact sheet of poses
const p = require(process.env.PUPPETEER || "puppeteer"), http = require("http"), fs = require("fs"), path = require("path"), root = path.join(__dirname, "..");
(async () => { const [file, a, b, turns, out, cols] = process.argv.slice(2);
  const s = http.createServer((q, r) => fs.readFile(root + q.url.split("?")[0], (e, d) => { r.writeHead(e ? 404 : 200, { "content-type": q.url.endsWith("html") ? "text/html" : q.url.endsWith("js") ? "text/javascript" : "application/json" }); r.end(d || ""); })).listen(0);
  const br = await p.launch({ args: ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] }), g = await br.newPage(); g.on("pageerror", e => console.log("ERR", e.message)); g.on("console", m => console.log(m.text()));
  await g.setViewport({ width: 1600, height: 900 }); await g.goto(`http://localhost:${s.address().port}/scripts/room.html`); if (cols) await g.evaluate(c => { o.style.gridTemplateColumns = `repeat(${c},1fr)`; }, cols);
  console.log(await g.evaluate((f, a, b, t) => go(a, b), 0, +a, +b, 0)); await g.screenshot({ path: out, fullPage: true }); await br.close(); s.close(); })();
