const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8773);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const [w, name, dark] of [[1280, 'desk', false], [390, 'dark', true]]) {
    const p = await b.newPage(); await p.setViewport({ width: w, height: 844 });
    if (dark) await p.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'dark' }]);
    await p.evaluateOnNewDocument(() => { window.__spoken = []; const fake = { speaking: false, speak(u) { window.__spoken.push(u.text); this.speaking = true; setTimeout(() => { this.speaking = false; u.onend && u.onend(); }, 200); }, cancel() { this.speaking = false; } }; Object.defineProperty(window, 'speechSynthesis', { value: fake, configurable: true }); });
    const errs = []; p.on('pageerror', e => errs.push(e.message));
    await p.goto('http://localhost:8773/', { waitUntil: 'networkidle0' });
    await p.waitForFunction('window.__avatarReady', { timeout: 20000 });
    await p.click('#recap-box summary'); await p.click('#hear'); const mid = await p.$eval('#hear', e => e.textContent); await new Promise(r => setTimeout(r, 400));
    console.log(name, 'spoken:', await p.evaluate(() => window.__spoken[0]), '| button mid/after:', mid, await p.$eval('#hear', e => e.textContent), 'errs', JSON.stringify(errs));
    await (await p.$('#recap-box')).screenshot({ path: `/tmp/shot/recap-${name}.png` });
  }
  await b.close(); srv.close();
})();
