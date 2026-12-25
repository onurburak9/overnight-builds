const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u === '/') u = '/index.html'; fs.readFile(path.join(root, u), (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(u)] || 'application/octet-stream'}); r.end(b); }); }).listen(8771);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage(); await p.setViewport({ width: 1280, height: 900 });
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto('http://localhost:8771/', { waitUntil: 'networkidle0' });
  await p.waitForFunction('window.__avatarReady');
  const legs = () => p.$eval('.trait[data-k=legs] .n', e => +e.textContent);
  const l0 = await legs();
  await p.select('#w-kind', 'Ride'); await p.click('#wf button[type=submit]');
  const l1 = await legs();
  const delta = await p.$eval('.trait[data-k=legs] .delta', e => e.textContent);
  await p.click('#w-clear'); const l2 = await legs();
  await p.click('#play'); await new Promise(r => setTimeout(r, 1200)); const v1 = await p.$eval('#t', e => +e.value); await p.click('#play');
  await p.$eval('#t', e => { e.value = 20; e.dispatchEvent(new Event('input')); });
  await p.click('#ghost'); const tag = await p.$eval('#tag', e => e.textContent);
  await p.click('#big button'); const v2 = await p.$eval('#t', e => +e.value);
  // keyboard: Tab through and record focus order of a few controls
  await p.focus('#play'); const order = [];
  for (let i = 0; i < 4; i++) { await p.keyboard.press('Tab'); order.push(await p.evaluate(() => document.activeElement.id || document.activeElement.className || document.activeElement.tagName)); }
  console.log(JSON.stringify({ l0, l1, delta, l2, playMovedTo: v1, tag, bigDayJump: v2, order, errs }));
  await b.close(); srv.close();
})();
