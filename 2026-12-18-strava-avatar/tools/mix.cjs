const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8768);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const [w, scheme] of [[1280, 'light'], [390, 'light'], [390, 'dark']]) {
    const p = await b.newPage(); await p.setViewport({ width: w, height: 900 });
    await p.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: scheme }]);
    const errs = []; p.on('pageerror', e => errs.push(e.message));
    await p.goto('http://localhost:8768/', { waitUntil: 'networkidle0' });
    await p.waitForFunction('window.__avatarReady', { timeout: 20000 });
    const bars = await p.$$('#mix-chart .bar');
    await bars[13].hover(); await new Promise(r => setTimeout(r, 200));
    const tip = await p.$eval('#mix-tip', e => e.textContent);
    const el = await p.$('#mix'); await el.screenshot({ path: `/tmp/shot/mix-${w}-${scheme}.png` });
    await bars[13].click(); await new Promise(r => setTimeout(r, 400));
    const date = await p.$eval('#date', e => e.textContent); const sel = await p.$$eval('#mix-chart .bar.sel', a => a.map(g => g.dataset.m)); console.log('sel', sel);
    console.log(w, scheme, 'bars', bars.length, 'tip:', tip, '| date after click:', date, 'errs', JSON.stringify(errs));
    await p.close();
  }
  await b.close(); srv.close();
})();
