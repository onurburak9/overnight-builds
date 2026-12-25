const puppeteer = require('puppeteer');
const http = require('http'), fs = require('fs'), path = require('path');
const root = process.argv[2];
const types = {'.html':'text/html','.js':'text/javascript','.csv':'text/csv','.jpg':'image/jpeg','.gif':'image/gif'};
const srv = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]); const f = path.join(root, u === '/' ? 'index.html' : u); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); r.end(b); }); }).listen(8774);
(async () => {
  const b = await puppeteer.launch({ args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const [w, name, dark] of [[1280, 'desk', false], [390, 'dark', true]]) {
    const p = await b.newPage(); await p.setViewport({ width: w, height: 844 });
    if (dark) await p.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'dark' }]);
    await p.evaluateOnNewDocument(() => { window.__spoken = []; const fake = { speaking: false, speak(u) { window.__spoken.push(u.text); this.speaking = true; setTimeout(() => { this.speaking = false; u.onend && u.onend(); }, 200); }, cancel() { this.speaking = false; } }; Object.defineProperty(window, 'speechSynthesis', { value: fake, configurable: true }); });
    const errs = []; p.on('pageerror', e => errs.push(e.message));
    await p.goto('http://localhost:8774/', { waitUntil: 'networkidle0' });
    await p.waitForFunction('window.__avatarReady', { timeout: 20000 });
    await p.click('#ask-box summary');
    await p.type('#ask-q', 'what would it take to get my legs to seven'); await p.click('#ask-f button[type=submit]');
    const a1 = await p.$eval('#ask-a', e => e.textContent), h1 = await p.$eval('#ask-how', e => e.textContent);
    await p.click('#ask-ex [data-q="how was my week"]'); const a2 = await p.$eval('#ask-a', e => e.textContent);
    const rec = await p.$eval('#recap', e => e.textContent);
    await p.click('#ask-hear'); await new Promise(r => setTimeout(r, 400));
    await p.$eval('#ask-q', e => e.value = ''); await p.type('#ask-q', 'whats the weather'); await p.keyboard.press('Enter');
    const a3 = await p.$eval('#ask-how', e => e.textContent);
    await p.$eval('#ask-q', e => e.value = ''); await p.type('#ask-q', 'how are my legs'); await p.keyboard.press('Enter');
    const l0 = await p.$eval('#ask-a', e => e.textContent);
    await p.select('#w-kind', 'Lower Body Day'); await p.click('#wf button[type=submit]'); await new Promise(r => setTimeout(r, 300));
    await p.$eval('#ask-q', e => e.value = ''); await p.type('#ask-q', 'how are my legs'); await p.keyboard.press('Enter');
    const l1 = await p.$eval('#ask-a', e => e.textContent);
    await p.$eval('#t', e => { e.value = 0; e.dispatchEvent(new Event('input')); }); await new Promise(r => setTimeout(r, 200));
    const l2 = await p.$eval('#ask-a', e => e.textContent);
    console.log(name, '| after moving to week 0:', l2);
    console.log(name, '| legs before/after a what-if lower body day:', l0, '/', l1);
    const sw = await p.evaluate(() => document.documentElement.scrollWidth);
    console.log(name, '| take:', a1, '|', h1, '| week matches recap:', a2 === rec, '| spoken matches:', (await p.evaluate(() => window.__spoken[0])) === a2, '|', a3, '| scrollWidth', sw, 'errs', JSON.stringify(errs));
    await (await p.$('#ask-box')).screenshot({ path: `/tmp/shot/ask-${name}.png` });
  }
  await b.close(); srv.close();
})();
