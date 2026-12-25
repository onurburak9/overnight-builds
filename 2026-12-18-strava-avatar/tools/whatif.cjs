// What-if form: km hidden and disabled for kinds that ignore it, so an out-of-range km can't block the form;
// the added chip shows no km for those. Usage: node whatif.cjs <folder>
const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u === '/') u = '/index.html'; fs.readFile(path.join(root, u), (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(u)] || 'application/octet-stream'}); r.end(b); }); }).listen(8772);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage(); await p.setViewport({ width: 390, height: 900 });
  const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error' && !/Failed to load/.test(m.text())) errs.push(m.text()); });
  await p.goto('http://localhost:8772/', { waitUntil: 'networkidle0' });
  await p.waitForFunction('window.__avatarReady');
  await p.select('#w-kind', 'Ride');
  await p.$eval('#w-km', e => { e.value = 400; });
  await p.select('#w-kind', 'Yoga');
  const hidden = await p.$eval('#w-km-l', e => e.hidden), note = await p.$eval('#w-note', e => e.textContent);
  await p.click('#wf button[type=submit]');
  const chips = await p.$eval('#added', e => e.textContent);
  await p.select('#w-kind', 'Hike');
  const note2 = await p.$eval('#w-note', e => e.textContent), shown = await p.$eval('#w-km-l', e => !e.hidden);
  console.log(JSON.stringify({ hidden, note, chips, note2, shown, errs }));
  await b.close(); srv.close();
})();
