const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8771);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const [w, h, name, dark] of [[1280, 900, 'desk', false], [390, 844, 'dark', true]]) {
    const p = await b.newPage(); await p.setViewport({ width: w, height: h }); await p.evaluateOnNewDocument(() => { window.__saved = []; window.claude = { use: n => new Promise(r => setTimeout(() => r(n === 'downloads' ? { save: async q => { window.__saved.push([q.filename, q.data.size]); return { status: 'saved' }; } } : null), 300)) }; });
    if (dark) await p.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'dark' }]);
    const dir = `/tmp/shot/dl-${name}`; fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir);
    const cdp = await p.createCDPSession(); await cdp.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: dir });
    const errs = []; p.on('pageerror', e => errs.push(e.message));
    await p.goto('http://localhost:8771/', { waitUntil: 'networkidle0' });
    await p.waitForFunction('window.__avatarReady', { timeout: 20000 }).catch(() => errs.push('not ready'));
    if (name === 'dark') await p.evaluate(() => { const s = document.getElementById('t'); s.value = 45; s.dispatchEvent(new Event('input')); });
    await p.click('#save'); await new Promise(r => setTimeout(r, 1500));
    console.log(name, await p.evaluate(() => JSON.stringify(window.__saved)), await p.$eval('#save-msg', e => e.textContent), fs.readdirSync(dir), 'errs', JSON.stringify(errs));
    await (await p.$('.when')).screenshot({ path: `/tmp/shot/when-${name}.png` });
  }
  await b.close(); srv.close();
})();
