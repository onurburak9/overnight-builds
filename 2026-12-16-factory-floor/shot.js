const puppeteer = require('puppeteer');
(async () => {
  const b = await puppeteer.launch({args: ['--no-sandbox']});
  const p = await b.newPage();
  const errs = [];
  p.on('pageerror', e => errs.push(String(e)));
  for (const [w, h, n] of [[1280, 900, 'desk'], [390, 844, 'phone']]) {
    await p.setViewport({width: w, height: h});
    await p.goto('file:///home/user/ovn/factory/index.html', {waitUntil: 'networkidle0', timeout: 30000}).catch(e => errs.push('goto ' + e));
    await p.screenshot({path: `/home/user/ovn/shot/${n}.png`, fullPage: true});
    const sw = await p.evaluate(() => document.documentElement.scrollWidth);
    console.log(n, 'scrollWidth', sw);
  }
  console.log('errors', JSON.stringify(errs));
  await b.close();
})();
