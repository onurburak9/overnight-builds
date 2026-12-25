const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8772);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage(); await p.setViewport({ width: 390, height: 844 });
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto('http://localhost:8772/', { waitUntil: 'networkidle0' });
  await p.waitForFunction('window.__avatarReady', { timeout: 20000 });
  const seen = [];
  for (let i = 0; i < 80; i++) { await p.keyboard.press('Tab'); const id = await p.evaluate(() => { const a = document.activeElement; return a.id || (a.closest('#nh-list') ? 'nh-btn' : a.closest('#big') ? 'big-chip' : a.closest('#traits') ? 'trait' : a.tagName); }); if (seen[seen.length - 1] !== id) seen.push(id); if (id === 'nh-btn') break; }
  console.log('tab path:', seen.join(' > '));
  const before = await p.$eval('#date', e => e.textContent);
  await p.keyboard.press('Enter'); await new Promise(r => setTimeout(r, 300));
  console.log('focus after:', await p.evaluate(() => document.activeElement.closest('#nh-list') ? 'nh button ' + document.activeElement.dataset.i : document.activeElement.tagName)); console.log('enter on first nh button:', before, '->', await p.$eval('#date', e => e.textContent));
  const r = await p.evaluate(() => { const b = document.querySelector('#nh-list button'); const x = b.getBoundingClientRect(); return [x.width, x.height]; });
  console.log('button size', r, 'errs', JSON.stringify(errs));
  await b.close(); srv.close();
})();
