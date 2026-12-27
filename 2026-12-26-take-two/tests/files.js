// node tests/files.js OUTDIR : own files through the page (m4a, wav, a silent one, another song), one alone, and an 8-minute take at a quarter of the speed.
const pp = require(process.env.PP || '/tmp/pp/node_modules/puppeteer'), http = require('http'), fs = require('fs'), path = require('path'), { execSync } = require('child_process');
const dir = process.argv[2], type = { html: 'text/html', js: 'text/javascript', mp3: 'audio/mpeg' }, U = '/tmp/up'; fs.mkdirSync(U, { recursive: true });
execSync(`cd ${dir}; ffmpeg -v error -y -i take1.mp3 -c:a aac -b:a 64k ${U}/memo.m4a; ffmpeg -v error -y -i take4.mp3 ${U}/clean.wav; ffmpeg -v error -y -f lavfi -i anullsrc=r=44100:cl=mono -t 20 ${U}/silent.wav; cp /tmp/t/b1/00a.wav ${U}/other.wav; echo hello > ${U}/note.mp3; ffmpeg -v error -y -stream_loop 7 -i take4.mp3 -t 480 -b:a 64k ${U}/long.mp3; ffmpeg -v error -y -stream_loop 7 -i take1.mp3 -t 480 -b:a 64k ${U}/long2.mp3`);
(async () => {
  const reqs = [], srv = http.createServer((q, r) => { reqs.push(q.method + ' ' + q.url); const f = path.join(dir, q.url === '/' ? 'index.html' : q.url); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': type[f.split('.').pop()] || '' }); r.end(fs.readFileSync(f)); }).listen(0);
  const run = async (name, files, thr, until) => {
    const b = await pp.launch({ args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'] }), p = await b.newPage(), errs = []; p.on('pageerror', e => errs.push(e.message)); await p.setViewport({ width: 390, height: 844 });
    await p.goto(`http://localhost:${srv.address().port}/`); await p.waitForFunction('TTpage.sum && !TTpage.busy', { timeout: 30000 }); if (thr) { const c = await p.createCDPSession(); await c.send('Emulation.setCPUThrottlingRate', { rate: thr }); }
    await p.evaluate(() => { self.worst = 0; let t = performance.now(); (function f() { const n = performance.now(); self.worst = Math.max(self.worst, n - t); t = n; setTimeout(f, 20); })(); });
    const t = Date.now(); await (await p.$('#add')).uploadFile(...files.map(f => U + '/' + f)); await new Promise(r => setTimeout(r, 300)); await p.waitForFunction(until || '!TTpage.busy && !document.getElementById("note").textContent && TTpage.takes.every(t=>t.ready||t.bad)', { timeout: 100000 }); await new Promise(r => setTimeout(r, 400));
    console.log('==', name, Date.now() - t, 'ms, longest freeze', await p.evaluate('Math.round(worst)'), 'ms', errs.join() || 'no errors'); console.log(await p.evaluate(() => document.getElementById('lead').textContent + ' || ' + [...document.querySelectorAll('#spots li')].map(x => x.innerText.replace(/\n/g, ' ')).join(' | ') + ' || ' + [...document.querySelectorAll('#takes li')].map(x => x.innerText.replace(/\n/g, ' ')).join(' | '))); await b.close();
  };
  await Promise.all([run('m4a and wav', ['memo.m4a', 'clean.wav']), run('one alone', ['memo.m4a']), run('bad files', ['silent.wav', 'note.mp3', 'clean.wav', 'other.wav'])]);
  await run('8 minutes twice, page slowed 4x (the worker is not)', ['long.mp3', 'long2.mp3'], 4);
  console.log('requests other than page files:', reqs.filter(r => !/^GET \/($|app|engine|worker|take\d|favicon)/.test(r)).length); srv.close();
})().catch(e => { console.error(String(e)); process.exit(1); });
