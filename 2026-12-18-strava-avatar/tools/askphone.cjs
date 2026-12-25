// Ask box at 390 px: month, totals and range answers, the Heard-as line, no overflow. Usage: node askphone.cjs <folder>
const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u === '/') u = '/index.html'; fs.readFile(path.join(root, u), (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(u)] || 'application/octet-stream'}); r.end(b); }); }).listen(8773);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage(); await p.setViewport({ width: 390, height: 900 });
  const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error' && !/Failed to load/.test(m.text())) errs.push(m.text()); });
  await p.goto('http://localhost:8773/', { waitUntil: 'networkidle0' });
  await p.waitForFunction('window.__avatarReady');
  await p.click('#ask-box summary');
  const out = [];
  for (const q of ['how were my legs in june', 'how far did i ride this month', 'how did my legs change from june to august', 'how are my abs and lats', 'how are my biceps', 'how are my glutes']) {
    await p.$eval('#ask-q', e => { e.value = ''; }); await p.type('#ask-q', q); await p.keyboard.press('Enter');
    out.push([await p.$eval('#ask-how', e => e.textContent), await p.$eval('#ask-a', e => e.textContent)]);
  }
  const box = await p.$('#ask-box'); await box.screenshot({ path: '/tmp/shot/askphone.png' });
  const sw = await p.evaluate(() => document.documentElement.scrollWidth);
  console.log(JSON.stringify({ out, sw, errs }, null, 1));
  await b.close(); srv.close();
})();
