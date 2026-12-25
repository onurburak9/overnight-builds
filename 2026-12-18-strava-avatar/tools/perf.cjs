// Frame cost of render() under 4x CPU throttling, with all traits opened, while stepping the timeline.
const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8770);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage(); await p.setViewport({ width: 390, height: 844 });
  await p.goto('http://localhost:8770/', { waitUntil: 'networkidle0' });
  await p.waitForFunction('window.__avatarReady', { timeout: 20000 });
  const cdp = await p.target().createCDPSession(); await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  for (const open of [false, true, 'ask']) {
    if (open === 'ask') { await p.click('#ask-box summary'); await p.type('#ask-q', 'when were my legs best'); await p.keyboard.press('Enter'); }
    if (open === true) for (const k of ['upper','back','legs','core','engine','endurance']) await p.click(`.trait[data-k=${k}]`);
    const ms = await p.evaluate(() => { const s = document.getElementById('t'); const out = []; for (let i = 0; i < 15; i++) { const t0 = performance.now(); s.value = 10 + i * 3; s.dispatchEvent(new Event('input')); out.push(performance.now() - t0); } out.sort((a, b) => a - b); return { median: out[7].toFixed(0), max: out[14].toFixed(0) }; });
    console.log(open === 'ask' ? 'all open + an Ask "best" question' : open ? 'all traits open' : 'closed', JSON.stringify(ms));
  }
  await b.close(); srv.close();
})();
