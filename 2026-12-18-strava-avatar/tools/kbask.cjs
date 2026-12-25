const puppeteer = require('puppeteer'); const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2]; const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8779);
(async () => { const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage(); await p.setViewport({ width: 390, height: 844 }); await p.goto('http://localhost:8779/', { waitUntil: 'networkidle0' }); await p.waitForFunction('window.__avatarReady', { timeout: 20000 });
  await p.focus('#ask-box summary'); await p.keyboard.press('Enter'); const seq = [];
  for (let i = 0; i < 4; i++) { await p.keyboard.press('Tab'); seq.push(await p.evaluate(() => document.activeElement.id || document.activeElement.textContent.slice(0, 20))); }
  await p.focus('#ask-q'); await p.keyboard.type('whats slipping'); await p.keyboard.press('Enter');
  const a = await p.$eval('#ask-a', e => e.textContent); const lab = await p.$eval('label[for=ask-q]', e => e.textContent);
  const sz = await p.$$eval('#ask-ex button', bs => bs.map(x => Math.round(x.getBoundingClientRect().height)));
  console.log('tab after opening:', seq.join(' > '), '| enter answer:', a.slice(0, 60), '| label:', lab, '| chip heights', [...new Set(sz)]);
  await b.close(); srv.close(); })();
