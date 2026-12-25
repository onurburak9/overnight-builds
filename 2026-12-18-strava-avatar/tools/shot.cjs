const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.md':'text/plain'};
const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0]) === '/' ? 'index.html' : decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8765);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const [w, h, name] of [[1280, 900, 'desk'], [390, 844, 'phone']]) {
    const p = await b.newPage(); await p.setViewport({ width: w, height: h });
    const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
    await p.goto('http://localhost:8765/', { waitUntil: 'networkidle0' });
    await p.waitForFunction('window.__avatarReady', { timeout: 20000 }).catch(() => errs.push('not ready'));
    await p.screenshot({ path: `/tmp/shot/${name}.png`, fullPage: true });
    if (name === 'desk') {
      await p.evaluate(() => { const s = document.getElementById('t'); s.value = 45; s.dispatchEvent(new Event('input')); });
      await p.screenshot({ path: '/tmp/shot/desk-2025.png' });
      console.log('title2025', await p.$eval('#title', e => e.textContent));
    }
    console.log(name, 'title:', await p.$eval('#title', e => e.textContent), 'errors:', JSON.stringify(errs));
  }
  await b.close(); srv.close();
})();
