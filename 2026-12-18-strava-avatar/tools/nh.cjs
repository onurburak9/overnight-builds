const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8769);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const [w, h, name, dark] of [[1280, 900, 'desk', false], [390, 844, 'phone', false], [390, 844, 'dark', true]]) {
    const p = await b.newPage(); await p.setViewport({ width: w, height: h });
    if (dark) await p.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'dark' }]);
    const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
    await p.goto('http://localhost:8769/', { waitUntil: 'networkidle0' });
    await p.waitForFunction('window.__avatarReady', { timeout: 20000 }).catch(() => errs.push('not ready'));
    const el = await p.$('#nh'); await el.screenshot({ path: `/tmp/shot/nh-${name}.png` });
    if (name === 'desk') {
      console.log('lead:', await p.$eval('#nh-lead', e => e.textContent));
      const btns = await p.$$('#nh-list button'); await btns[2].click(); await new Promise(r => setTimeout(r, 300));
      console.log('after click date:', await p.$eval('#date', e => e.textContent), 'sel:', await p.$eval('#nh-list button.sel i', e => e.textContent));
      await p.select('#nh-cd', '0'); console.log('cd0 lead:', await p.$eval('#nh-lead', e => e.textContent));
      await p.select('#fade', '84'); console.log('fade84 lead:', await p.$eval('#nh-lead', e => e.textContent));
      const t0 = Date.now(); for (let i = 0; i < 20; i++) await p.evaluate(i => { const s = document.getElementById('t'); s.value = 40 + i; s.dispatchEvent(new Event('input')); }, i); console.log('20 renders ms', Date.now() - t0);
    }
    console.log(name, 'errors:', JSON.stringify(errs));
  }
  await b.close(); srv.close();
})();
