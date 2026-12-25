// Renders the avatar at two dates and reports the share of canvas pixels that differ.
const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg'};
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u === '/') u = '/index.html'; fs.readFile(path.join(root, u), (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(u)] || 'application/octet-stream'}); r.end(b); }); }).listen(8766);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage(); await p.setViewport({ width: 1280, height: 900 });
  await p.goto('http://localhost:8766/', { waitUntil: 'networkidle0' });
  await p.waitForFunction('window.__avatarReady', { timeout: 20000 });
  const grab = async idx => p.evaluate(i => { const s = document.getElementById('t'); s.value = i; s.dispatchEvent(new Event('input')); const c = document.querySelector('#stage canvas'); const g = document.createElement('canvas'); g.width = 200; g.height = 200; const x = g.getContext('2d'); x.drawImage(c, 0, 0, 200, 200); return Array.from(x.getImageData(0, 0, 200, 200).data); }, idx);
  const max = await p.$eval('#t', e => +e.max);
  const a = await grab(8), z = await grab(max);
  let diff = 0; for (let i = 0; i < a.length; i += 4) if (Math.abs(a[i] - z[i]) + Math.abs(a[i+1] - z[i+1]) + Math.abs(a[i+2] - z[i+2]) > 40) diff++;
  console.log(JSON.stringify({ changedShare: +(diff / (a.length / 4)).toFixed(3) }));
  await p.screenshot({ path: '/tmp/shot/desk-now.png' });
  await b.close(); srv.close();
})();
