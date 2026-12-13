// Smoke test for index.html: loads the page in jsdom, runs its scripts, and checks
// that the headline figures render, presets switch, and the pin A compare works.
// Run: cd test && npm install && npm test
import { readFileSync } from 'node:fs';
import { JSDOM, VirtualConsole } from 'jsdom';

const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8')
  .replace(/<link[^>]+fonts\.g[^>]*>/g, ''); // no network in tests
const errors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', e => errors.push(e.message));
const dom = new JSDOM(html, {
  runScripts: 'dangerously', pretendToBeVisual: true, url: 'http://localhost/', virtualConsole: vc,
  beforeParse(w) { w.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} }; },
});
const { document: d, window: w } = dom.window;
await new Promise(r => setTimeout(r, 300));

let fails = 0;
const check = (ok, msg) => { console.log((ok ? 'ok   ' : 'FAIL ') + msg); if (!ok) fails++; };
const ms = id => Number((d.getElementById(id)?.textContent || '').replace(/[^0-9.]/g, ''));

check(errors.length === 0, 'no script errors' + (errors.length ? ': ' + errors.join('; ') : ''));
const p50 = ms('f50'), p90 = ms('f90'), p99 = ms('f99');
check(p50 > 0 && p50 <= p90 && p90 <= p99, `p50 <= p90 <= p99 (${p50}, ${p90}, ${p99})`);
const btns = [...d.querySelectorAll('#presets button')];
check(btns.length >= 3, `${btns.length} presets`);
const s2s = btns.find(b => /speech/i.test(b.textContent));
if (s2s) { s2s.click(); await new Promise(r => setTimeout(r, 50)); check(ms('f50') < p50, `speech to speech median ${ms('f50')} is below ${p50}`); }
btns[0].click();
d.getElementById('pina').click();
const slider = d.querySelector('#sliders input[type=range]');
slider.value = String(Number(slider.value) + 300);
slider.dispatchEvent(new w.Event('input', { bubbles: true }));
await new Promise(r => setTimeout(r, 50));
check(/[+−-]\s*\d/.test(d.getElementById('ab').textContent), 'pinned A shows a change after a slider move');
const links = [...d.querySelectorAll('a[href^="#"]')];
check(links.length > 0 && links.every(a => d.getElementById(a.getAttribute('href').slice(1))), `${links.length} jump links all land on an element`);
process.exit(fails ? 1 : 0);
