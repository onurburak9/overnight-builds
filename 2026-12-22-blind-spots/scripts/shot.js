// node scripts/shot.js PUPPETEER_DIR OUT_DIR : page at desktop and phone width, light and dark, with a bug open
const p = require(process.argv[2] + "/node_modules/puppeteer"), http = require("http"), fs = require("fs");
(async () => {
  const s = http.createServer((q, r) => { const f = "." + (q.url === "/" ? "/index.html" : q.url); fs.readFile(f, (e, d) => { r.writeHead(e ? 404 : 200, {"content-type": f.endsWith("html") ? "text/html" : "application/json"}); r.end(d || ""); }); }).listen(0);
  const b = await p.launch({ args: ["--no-sandbox", "--ignore-certificate-errors"] });
  for (const [n, w, dark] of [["desk", 1200, 0], ["phone", 375, 0], ["dark", 1200, 1]]) {
    const g = await b.newPage(); const errs = []; g.on("pageerror", e => errs.push(e.message));
    await g.setViewport({ width: w, height: 900 }); await g.emulateMediaFeatures([{ name: "prefers-color-scheme", value: dark ? "dark" : "light" }]);
    await g.goto(`http://localhost:${s.address().port}/`, { waitUntil: "networkidle2", timeout: 20000 }).catch(e => errs.push(e.message));
    const n0 = await g.$eval("#count", e => e.textContent);
    await g.click("[data-l=mirror]"); const n1 = await g.$eval("#count", e => e.textContent);
    await g.$eval("[data-b=voice_dies_silently]", e => { e.closest("details").open = true; });
    await g.click("[data-b=voice_dies_silently]");
    console.log(n, "|", n0, "|", n1, "| wide by", await g.evaluate(() => document.documentElement.scrollWidth - innerWidth), errs);
    await g.evaluate(() => document.fonts.ready); await new Promise(r => setTimeout(r, 600));
    await g.screenshot({ path: `${process.argv[3]}/${n}.png`, fullPage: true });
    await g.evaluate(() => document.querySelectorAll("details").forEach(e => e.open = false)); await g.screenshot({ path: `${process.argv[3]}/${n}-closed.png`, fullPage: true });
  }
  await b.close(); s.close();
})();
