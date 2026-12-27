// node tests/keep.js OUTDIR : recordings and "it's meant" answers survive a reload; practice loop length, lead-in and level. Needs /tmp/up from tests/files.js.
const pp = require(process.env.PP || '/tmp/pp/node_modules/puppeteer'), http = require('http'), fs = require('fs'), path = require('path'), dir = process.argv[2], U = '/tmp/up/';
const type = { html: 'text/html', js: 'text/javascript', mp3: 'audio/mpeg' }, wait = ms => new Promise(r => setTimeout(r, ms)); let bad = 0, n = 0;
const ok = (name, v, more = '') => { n++; if (!v) bad++; console.log(v ? 'ok  ' : 'FAIL', name, v ? '' : JSON.stringify(more)); };
const srv = http.createServer((q, r) => { const f = path.join(dir, q.url === '/' ? 'index.html' : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': type[f.split('.').pop()] || '' }); r.end(fs.readFileSync(f)); }).listen(0);
(async () => {
  const b = await pp.launch({ args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'] }), p = await b.newPage(), errs = []; p.on('pageerror', e => errs.push(e.message)); await p.setViewport({ width: 390, height: 844 });
  const url = `http://localhost:${srv.address().port}/`, idle = () => p.waitForFunction('TTpage.takes.length && !TTpage.busy && TTpage.sum && !document.getElementById("note").textContent', { timeout: 20000 }).then(() => true, () => false);
  const st = () => p.evaluate(() => ({ demo: TTpage.demo, takes: TTpage.takes.map(t => t.name), spots: TTpage.sum?.spots.length, left: TTpage.left?.length, btn: demo.hidden ? '' : demo.textContent, list: spots.innerText })), tap = s => p.evaluate(s => document.querySelector(s).click(), s), up = async (...f) => (await p.$('#add')).uploadFile(...f.map(x => U + x));
  await p.goto(url); await idle(); let s = await st(); ok('first visit shows the example, no "My takes"', s.demo && !s.btn, s);
  await up('memo.m4a', 'clean.wav'); await wait(200); await idle(); const s0 = await st(); ok('own takes replace the example', !s0.demo && s0.takes.join() === 'memo,clean' && s0.btn === 'Show the example', s0);
  await p.reload(); await idle(); s = await st(); ok('own takes are back after a reload, same places', s.takes.join() === 'memo,clean' && s.spots === s0.spots, s);
  await tap('#spots button.s'); await tap('#meant'); s = await st(); ok('a place that is meant leaves the list', s.spots === s0.spots - 1 && s.left === 1 && /it’s on purpose/.test(s.list), s); await p.screenshot({ path: '/tmp/shots/keep.png', fullPage: true });
  await p.reload(); await idle(); s = await st(); ok('and stays out after a reload', s.spots === s0.spots - 1 && s.left === 1, s);
  await up('clean.wav'); await wait(200); await idle(); s = await st(); ok('and when another take is added', s.takes.length === 3 && s.left === 1, s);
  await tap('#spots li.left button'); s = await st(); ok('put back works', s.left === 0 && s.spots === s0.spots, s);
  await tap('#demo'); await wait(300); await idle(); s = await st(); ok('example can be opened, own takes one tap away', s.demo && s.btn === 'My takes' && s.takes.length === 4, s);
  await tap('#spots button.s'); await tap('#meant'); await up('clean.wav'); await wait(200); await idle(); s = await st(); ok('adding from the example keeps the earlier takes', !s.demo && s.takes.length === 4 && s.left === 0, s);
  for (let i = 0; i < 3; i++) { await tap('#takes li:last-child button'); await wait(150); await idle(); } await p.reload(); await idle(); s = await st(); ok('removed takes stay removed', s.takes.join() === 'memo', s);
  await tap('#takes button'); await wait(200); await p.reload(); await idle(); s = await st(); ok('nothing kept: the example again', s.demo && !s.btn, s);
  // the loop itself: catch the buffer the page plays
  await p.evaluate(() => { const o = AudioBufferSourceNode.prototype.start; AudioBufferSourceNode.prototype.start = function (...a) { self.got = { dur: this.buffer.duration, loop: this.loop, off: a[1], sr: this.buffer.sampleRate, d: this.buffer.getChannelData(0) }; return o.apply(this, a); }; });
  for (const rate of [100, 70]) {
    await p.evaluate(r => { document.querySelectorAll('#spots button.s')[1].click(); rate.value = r; loop.click(); }, rate); await p.waitForFunction('TTpage.loop', { timeout: 5000 });
    const g = await p.evaluate(() => { const S = TTpage, s = S.sum.spots[S.sel], d = got.d, e = i => { let m = 0; for (let k = 0; k < 40; k++) m = Math.max(m, Math.abs(d[i + k])); return m; }; return { dur: got.dur, loop: got.loop, rate: S.loopRate, a: S.loop0, seam: Math.max(e(0), e(d.length - 41)), at: S.takes[S.cur] && s.p, cur: S.cur }; });
    ok(`loop at ${rate}%: loops, quiet at the seam`, g.loop && Math.abs(g.rate - rate / 100) < .001 && g.seam < .02, g);
    const want = await p.evaluate(() => { const S = TTpage; return S.used[S.cur].dur; }); ok(`loop at ${rate}%: long enough to hear the lead-in`, g.dur > 4.9 / (rate / 100) - .1 && g.dur < want, g);
  }
  const before = await p.evaluate(() => { const r = TTpage.pos; rate.value = 60; rate.dispatchEvent(new Event('change')); return r; }); await wait(50); await p.waitForFunction('TTpage.loop && TTpage.loopRate === .6', { timeout: 5000 }); const after = await p.evaluate(() => got.off * .6 + TTpage.loop0); ok('a new speed carries on from the same place', Math.abs(before - after) < .15, [before, after]);
  ok('no errors', !errs.length, errs); console.log(`${n - bad}/${n} pass`); await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
