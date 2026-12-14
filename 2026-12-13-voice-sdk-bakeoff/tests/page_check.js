// Headless check of index.html: no script errors, every control works, no sideways scroll on a phone.
// Run: NODE_PATH=/tmp/pp/node_modules node tests/page_check.js [outdir]
const puppeteer = require('puppeteer');
const path = require('path');
const fs = require('fs');

(async () => {
  const out = process.argv[2] || path.join(__dirname, '..', 'shots');
  fs.mkdirSync(out, { recursive: true });
  const file = 'file://' + path.resolve(__dirname, '..', 'index.html');
  const browser = await puppeteer.launch({ args: ['--no-sandbox'] });
  const fails = [];
  const ok = (c, m) => { if (!c) fails.push(m); };
  for (const [name, w, h] of [['desktop', 1280, 900], ['phone', 360, 780]]) {
    for (const theme of ['light', 'dark']) {
      const page = await browser.newPage();
      const errs = [];
      page.on('pageerror', e => errs.push(String(e)));
      page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
      await page.setViewport({ width: w, height: h });
      await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: theme }]);
      await page.goto(file, { waitUntil: 'load', timeout: 30000 }).catch(() => {});
      ok(errs.length === 0, `${name}/${theme}: errors ${errs.join(' | ')}`);
      const rows = await page.$$eval('#rows .row', r => r.length);
      ok(rows === 10, `${name}/${theme}: ${rows} rows, want 10`);
      const biCells = await page.$$eval('#bi tr', trs => trs.map(t => [...t.cells].filter(c => c.textContent.trim()).length));
      ok(biCells.length === 7 && biCells.every(n => n === 5), `${name}: barge-in table cells ${biCells.join(',')}, want 7 rows x 5`);
      const first = await page.$eval('#rows .val', e => e.textContent);
      await page.click('#st-p90');
      const p90 = await page.$eval('#rows .val', e => e.textContent);
      ok(first !== p90, `${name}: p90 toggle changed nothing`);
      await page.click('#sc-s05');
      const half = await page.$eval('#rows .val', e => parseFloat(e.textContent));
      ok(half > 150 && half < 330, `${name}: half-delay value ${half}`);
      await page.click('#sc-s1'); await page.click('#st-median');
      await page.select('#turn', '1');
      const t1 = await page.$eval('#rows .val', e => parseFloat(e.textContent));
      ok(t1 > 400 && t1 < 700, `${name}: turn 2 value ${t1}`);
      const got = await page.$$eval('#rows .got', g => g.map(x => x.textContent));
      ok(got.length === 10 && got.every(t => /Sunny|Text to TTS/.test(t)), `${name}: turn text lines ${got.length}`);
      await page.select('#turn', 'all');
      const bi = await page.$$eval('#bi tr', r => r.length);
      ok(bi === 7, `${name}: barge-in rows ${bi}`);
      const stg = await page.$$eval('#stg tr', r => r.length);
      ok(stg === 10, `${name}: stage rows ${stg}`);
      const split = await page.$eval('#rows .val', e => e.textContent);
      ok(/framework/.test(split), `${name}: no framework split: ${split}`);
      const cm = await page.$$eval('#concepts tbody tr', r => r.length);
      ok(cm >= 12, `${name}: concept rows ${cm}`);
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      ok(wide <= 1, `${name}/${theme}: page ${wide}px wider than screen`);
      await page.screenshot({ path: path.join(out, `${name}-${theme}.png`), fullPage: false });
      if (theme === 'light') await page.screenshot({ path: path.join(out, `${name}-full.png`), fullPage: true });
      await page.close();
    }
  }
  await browser.close();
  if (fails.length) { console.error('FAIL\n' + fails.join('\n')); process.exit(1); }
  console.log('page check: all passed');
})();
