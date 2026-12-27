// node tests/shot.js OUTDIR SHOTS : opens the page at two sizes and both themes, picks a mark, practises.
const pp = require(process.env.PP || '/tmp/pp/node_modules/puppeteer'), http = require('http'), fs = require('fs'), path = require('path');
const [, , dir, out] = process.argv, type = { html: 'text/html', js: 'text/javascript', mp3: 'audio/mpeg' };
(async () => {
  const srv = http.createServer((q, r) => { const f = path.join(dir, q.url === '/' ? 'index.html' : q.url.split('?')[0]); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': type[f.split('.').pop()] || 'application/octet-stream' }); r.end(fs.readFileSync(f)); }).listen(0);
  const url = `http://localhost:${srv.address().port}/`;
  await Promise.all([[1280, 900, 'light'], [390, 844, 'dark'], [390, 844, 'light'], [1280, 900, 'dark']].map(async ([w, h, th]) => {
    const b = await pp.launch({ args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'] }), p = await b.newPage(), errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && !/404|ERR_/.test(m.text()) && errs.push(m.text()));
    await p.setViewport({ width: w, height: h }); await p.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: th }]); const t = Date.now(); await p.goto(url);
    await p.waitForFunction('TTpage.sum && TTpage.sum.maps.length===4', { timeout: 40000 }); const ms = Date.now() - t;
    await p.evaluate(() => document.querySelector('#spots button.s').click()); await new Promise(r => setTimeout(r, 600));
    await p.screenshot({ path: `${out}/${w}${th}.png`, fullPage: true });
    await p.click('#loop'); await new Promise(r => setTimeout(r, 900)); const st = await p.evaluate(() => ({ loop: TTpage.loop, pos: TTpage.pos, cur: TTpage.cur, say: document.getElementById('say').textContent, over: document.documentElement.scrollWidth - innerWidth }));
    console.log(w, th, ms + ' ms', JSON.stringify(st), errs.join(' | ') || 'no errors'); await b.close();
  })); srv.close();
})().catch(e => { console.error(e); process.exit(1); });
