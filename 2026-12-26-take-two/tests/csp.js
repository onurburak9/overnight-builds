// node tests/csp.js OUTDIR : the page in a sandboxed frame under a content policy like the artifact host's: own files, blob and data only.
const pp = require(process.env.PP || '/tmp/pp/node_modules/puppeteer'), http = require('http'), fs = require('fs'), path = require('path');
const dir = process.argv[2], type = { html: 'text/html', js: 'text/javascript', mp3: 'audio/mpeg' };
const csp = "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src data: blob:; media-src data: blob:; worker-src 'self' blob:; connect-src 'self'";
(async () => {
  const srv = http.createServer((q, r) => {
    if (q.url === '/frame') { r.writeHead(200, { 'content-type': 'text/html' }); return r.end('<iframe sandbox="allow-scripts allow-same-origin" style="width:100%;height:900px" src="/"></iframe>'); }
    const f = path.join(dir, q.url === '/' ? 'index.html' : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); }
    r.writeHead(200, { 'content-type': type[f.split('.').pop()] || '', 'content-security-policy': csp }); r.end(fs.readFileSync(f)); }).listen(0);
  const b = await pp.launch({ args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'] }), p = await b.newPage(), errs = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && !/fonts\.g|ERR_|404/.test(m.text() + m.location().url) && errs.push(m.text()));
  await p.goto(`http://localhost:${srv.address().port}/frame`); let bad = 0; const ok = (n, v, x = '') => { console.log(v ? 'ok  ' : 'FAIL', n, x); bad += !v; };
  const f = p.frames().find(x => x.url().endsWith('/')); 
  await f.waitForFunction(() => /Start with/.test(document.querySelector('#lead').textContent), { timeout: 40000 }).catch(() => 0);
  ok('example lined up', await f.$eval('#lead', e => /0:45/.test(e.textContent)), await f.$eval('#lead', e => e.textContent));
  await f.evaluate(() => document.querySelector('.spots button.s').click()); await new Promise(r => setTimeout(r, 1500));
  ok('a place plays', await f.$eval('#play', e => e.textContent === 'Stop'));
  await f.click('#loop'); await new Promise(r => setTimeout(r, 1500));
  ok('practice loop runs', await f.$eval('#loop', e => e.getAttribute('aria-pressed') === 'true'), await f.$eval('#say', e => e.textContent));
  await (await f.$('#add')).uploadFile('/tmp/up/clean.wav', '/tmp/up/memo.m4a');
  await f.waitForFunction(() => document.querySelectorAll('.takes .o, .takes li').length === 2 && /take/.test(document.querySelector('#lead').textContent), { timeout: 40000 }).catch(() => 0);
  await new Promise(r => setTimeout(r, 2500));
  ok('own files read', await f.$eval('#takes', e => /clean/.test(e.textContent) && /memo/.test(e.textContent) && !/Listening|can’t/.test(e.textContent)), await f.$eval('#takes', e => e.textContent));
  await p.reload(); await new Promise(r => setTimeout(r, 6000)); const g = p.frames().find(x => x.url().endsWith('/'));
  ok('kept after a reload', await g.$eval('#takes', e => /clean/.test(e.textContent)));
  ok('no errors', !errs.length, errs.join(' | '));
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
