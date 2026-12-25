const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8766);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage(); await p.setViewport({ width: 390, height: 844 });
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto('http://localhost:8766/', { waitUntil: 'networkidle0' });
  await p.waitForFunction('window.__avatarReady', { timeout: 20000 });
  const out = {};
  for (const k of ['legs', 'engine', 'endurance', 'upper']) {
    await p.click(`.trait[data-k=${k}]`);
    out[k] = await p.$eval(`.trait[data-k=${k}] .why`, e => e.textContent);
  }
  const t0 = Date.now(); await p.click('#play'); await new Promise(r => setTimeout(r, 1500)); await p.click('#play');
  out.playOk = await p.$eval('#t', e => e.value);
  const el = await p.$('.trait[data-k=legs]'); await el.screenshot({ path: '/tmp/shot/route-legs.png' });
  console.log(JSON.stringify(out, null, 1), 'errs', JSON.stringify(errs));
  await b.close(); srv.close();
})();
