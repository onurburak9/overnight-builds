// Random taps, typing and clock jumps; looks for errors and for boards that break the page's own promises. NODE_PATH=... node tests/monkey.js [steps] [seed] [ms a day file may take]
const pp = require('puppeteer'), http = require('http'), fs = require('fs'), path = require('path'), root = path.join(__dirname, '../out'), STEPS = +process.argv[2] || 250, SEED = +process.argv[3] || 1, SLOW = +process.argv[4] || 0;
const srv = http.createServer((q, r) => { const f = q.url.split('?')[0]; fs.readFile(path.join(root, f === '/' ? 'index.html' : f), (e, b) => { r.statusCode = e ? 404 : 200; r.setHeader('content-type', f.endsWith('.js') ? 'text/javascript' : f.endsWith('.json') ? 'application/json' : 'text/html'); setTimeout(() => r.end(b), /day-/.test(f) ? SLOW * Math.random() : 0); }); }).listen(0);
(async () => {
  const b = await pp.launch({ args: ['--no-sandbox'] }), url = `http://localhost:${srv.address().port}/`; let bad = 0;
  await Promise.all([0, 1, 2, 3].map(async k => {
    const c = await b.createBrowserContext(), p = await c.newPage(), errs = []; p.on('pageerror', e => errs.push(e.message)); await p.setRequestInterception(true); p.on('request', r => r.url().startsWith(url) ? r.continue() : r.abort()); await p.setViewport({ width: k % 2 ? 390 : 1280, height: 850 });
    await p.evaluateOnNewDocument(`{const D=Date;let o=+(localStorage.getItem('off')||${Date.parse('2026-12-26T15:00:00Z') + k * 30 * 36e5}-D.now());window.jump=h=>{o+=h*36e5;localStorage.setItem('off',o);document.dispatchEvent(new Event('visibilitychange'))};Date=class extends D{constructor(...a){a.length?super(...a):super(D.now()+o)}static now(){return D.now()+o}}}`);
    await p.goto(url); await p.waitForSelector('#films li'); const log = [];
    for (let i = 0; i < STEPS && !errs.length; i++) {
      const r = await p.evaluate(async seed => {
        window.__s ??= seed; const rnd = n => (window.__s = window.__s * 48271 % 2147483647) % n, pick = L => L[rnd(L.length)], vis = [...document.querySelectorAll('button,select,input,summary')].filter(x => x.offsetParent && !x.disabled);
        const what = rnd(100); let did; const st = ['14 St-Union Sq', 'Delancey', 'Canal St', 'Steinway', 'nowhere', ''];
        if (what < 3) { const h = rnd(5) + 1; jump(h); did = `jump ${h}h`; }
        else { const x = pick(vis); did = `${x.tagName} ${x.id || x.dataset && Object.entries(x.dataset).join(' ') || ''} ${x.textContent.slice(0, 20)}`;
          if (x.tagName === 'SELECT') { x.value = pick([...x.options]).value; x.dispatchEvent(new Event('change', { bubbles: true })); }
          else if (x.tagName === 'INPUT' && x.type !== 'checkbox') { x.value = x.type === 'time' ? `${String(10 + rnd(13)).padStart(2, 0)}:${rnd(2) ? '00' : '30'}` : x.type === 'number' ? String(rnd(61)) : x.type === 'search' ? pick(['the', 'godard', 'zz', '']) : pick(st); x.dispatchEvent(new Event('input', { bubbles: true })); x.dispatchEvent(new Event('change', { bubbles: true })); if (x.form && rnd(2)) x.form.requestSubmit(); }
          else x.click(); }
        await new Promise(r => setTimeout(r, 15)); const v = JSON.parse(localStorage.getItem('double-feature-1') || '{}'), wrong = [];
        if (/didn’t load/.test(document.getElementById('sub').textContent)) wrong.push(document.getElementById('sub').textContent);
        if (/undefined|NaN|Infinity|\[object/.test(document.body.innerText)) wrong.push('odd text: ' + document.body.innerText.match(/.{30}(undefined|NaN|Infinity|\[object).{20}/s)?.[0]);
        if (document.documentElement.scrollWidth > innerWidth) wrong.push('sideways scroll'); if ((v.want || []).length > 14) wrong.push('list over 14');
        const on = Object.values(v.picks || {}).flat(); if ((v.placed || []).some(id => !on.includes(id))) wrong.push('placed but not on the board');
        const keys = on.filter(id => (v.placed || []).includes(id)).map(id => id.split('_').at(-1)); if (new Set(keys).size < keys.length) wrong.push('a planned film twice'); return { did, wrong };
      }, SEED * 100 + k + 7);
      log.push(r.did); if (r.wrong.length || errs.length) { bad++; console.log(`run ${k} step ${i}:`, r.wrong.join(' | '), errs.join(' | '), '\n  after', log.slice(-6).join('  >  ')); break; }
      if (i % 90 === 89) { await p.reload(); await p.waitForSelector('#films li'); }
    }
    console.log(`run ${k}: ${log.length} steps`);
  }));
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
