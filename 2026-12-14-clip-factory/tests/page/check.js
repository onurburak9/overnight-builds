// Headless page check: loads the page, checks re-rank on slider move and no horizontal overflow at 390 px.
const puppeteer = require('puppeteer');
(async () => {
  const url = process.argv[2], outDir = process.argv[3];
  const browser = await puppeteer.launch({ args: ['--no-sandbox'] });
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  const res = {};
  for (const [name, w, h] of [['desktop', 1280, 900], ['phone', 390, 844]]) {
    await page.setViewport({ width: w, height: h });
    await page.goto(url, { waitUntil: 'networkidle0' });
    await page.waitForSelector('.clip');
    res[name + '_overflow'] = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
    await page.screenshot({ path: `${outDir}/${name}.png`, fullPage: false });
  }
  const before = await page.$$eval('.clip h3', els => els.map(e => e.textContent).join('|'));
  await page.$eval('#w-novelty', el => { el.value = '-0.4'; el.dispatchEvent(new Event('input')); });
  await page.$eval('#w-hook', el => { el.value = '0.4'; el.dispatchEvent(new Event('input')); });
  const after = await page.$$eval('.clip h3', els => els.map(e => e.textContent).join('|'));
  res.reranks = before !== after;
  res.clips = await page.$$eval('.clip', e => e.length);
  res.live = await page.$eval('#live', e => e.textContent);
  res.bench_rows = await page.$$eval('#bench tr', e => e.length);
  res.budget_points = await page.$$eval('#budget circle', e => e.length);
  res.misses_text = await page.$eval('#misses', e => e.textContent.length > 0);
  await page.$eval('#budget', el => el.scrollIntoView());
  await page.screenshot({ path: `${outDir}/budget_phone.png`, fullPage: false });
  res.errors = errors;
  console.log(JSON.stringify(res));
  await browser.close();
  // v9 (review fix): fail loudly instead of only logging
  const bad = [];
  if (res.desktop_overflow || res.phone_overflow) bad.push('horizontal overflow');
  if (!res.reranks) bad.push('slider move did not change the ranking');
  if (!res.clips) bad.push('no clips');
  if (res.bench_rows < 2) bad.push('benchmark table empty');
  if (errors.length) bad.push('page errors: ' + errors.join('; '));
  if (bad.length) { console.error('PAGE CHECK FAILED: ' + bad.join(', ')); process.exit(1); }
  console.log('PAGE CHECK OK');
})().catch(e => { console.error('PAGE CHECK FAILED: ' + e.message); process.exit(1); });
