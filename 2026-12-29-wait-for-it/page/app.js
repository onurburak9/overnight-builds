const $ = i => document.getElementById(i), esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), sec = x => x.toFixed(1) + ' s';
const DEF = { use: 'livekit', lo: .3, hi: 2.5, slow: [], hold: 2.5, hold2: 4, stop: false, L: .7, thr: .25, lag: .5 };
let BEST = { use: 'livekit', lo: .3, hi: 2.5, slow: ['address', 'phone number'], hold: 2.5, hold2: 4, stop: true, L: .7, thr: .25, lag: .5 };
let T = [], C = [], cur = 0, tap = null, playing = false, over = false, raf = 0, results = {}, state = { ...DEF, slow: [] };
const audio = new Audio(); audio.preload = 'auto';
const setOf = s => ({ use: s.use, lo: s.lo, hi: s.hi, hold: s.hold, hold2: s.hold2, stop: s.stop, thr: s.thr === .25 ? THR : s.thr, lag: s.lag, slow: new Set(s.slow) });

// ---- the call
function rivals(c) {
  const t = T[c.turn], at = (n, s) => { const r = play(t, setOf(s), s.L); return { n, marks: r.said.map(x => ({ t: x.sound + c.zero, what: x.what })), wait: r.delay + s.L, cut: r.cut >= 0 }; };
  return [at('LiveKit, as it comes', DEF), at('LiveKit + what was asked', BEST), at('Half a second of silence', { ...DEF, use: 'silence', lo: .5 }),
    { n: 'The person on the call', marks: [{ t: c.human, what: 'answer' }] }];
}
function you(c) {
  if (tap === null) return { n: 'You', marks: [] };
  const w = c.words.filter(x => x.t), end = w[w.length - 1].b, later = w.find(x => x.a > tap), inside = w.find(x => x.a <= tap && x.b > tap + .15);
  return { n: 'You', marks: [{ t: tap, what: later || inside ? 'cut' : 'answer' }], cut: !!(later || inside), wait: tap - end };
}
function strip() {
  const c = C[cur], box = $('strip'), W = Math.max(300, box.clientWidth), H = over ? 330 : 128, rv = over ? rivals(c) : [], yo = you(c), rows = over ? [yo, ...rv] : [];
  const end = Math.max(c.dur, ...rows.flatMap(r => r.marks.map(m => m.t + .4))), X = t => t / end * W, now = over ? end : audio.currentTime || 0, n = c.peaks.caller.length, bw = Math.max(1, X(.04) - .6);
  let s = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="The call as two sound tracks, the agent and the caller, with marks where each one would have started to talk">`;
  const track = (p, y, h, col) => { for (let i = 0; i < n; i++) { const t = i * .04; if (t > now) break; const v = Math.max(1.5, p[i] * h); s += `<rect x="${X(t).toFixed(1)}" y="${(y - v / 2).toFixed(1)}" width="${bw.toFixed(1)}" height="${v.toFixed(1)}" fill="${col}"/>`; } };
  s += `<text x="0" y="12" font-size="13">Agent</text><text x="0" y="66" font-size="13">Caller</text>`; track(c.peaks.agent, 32, 34, 'var(--mute)'); track(c.peaks.caller, 88, 44, 'var(--ink)');
  if (!over && playing) s += `<line x1="${X(now)}" x2="${X(now)}" y1="14" y2="116" stroke="var(--red)" stroke-width="2"/>`;
  if (!over && tap !== null) s += `<line x1="${X(tap)}" x2="${X(tap)}" y1="14" y2="116" stroke="var(--blue)" stroke-width="3"/>`;
  rows.forEach((r, i) => { const y = 146 + i * 38;
    s += `<line x1="0" x2="${W}" y1="${y + 20}" y2="${y + 20}" stroke="var(--line)"/><text x="0" y="${y + 6}" font-size="14" ${i ? '' : 'font-weight="700"'}>${r.n}${r.marks.length ? '' : ': no tap'}</text>`;
    for (const m of r.marks) { const x = X(m.t), col = m.what === 'cut' ? 'var(--red)' : m.what === 'dropped' ? 'none' : 'var(--blue)';
      s += `<circle cx="${x}" cy="${y + 20}" r="8" fill="${col}" ${m.what === 'dropped' ? 'stroke="var(--mute)" stroke-width="2"' : ''}/>`; if (m.what === 'cut') s += `<path d="M${x - 4} ${y + 16}l8 8m0-8l-8 8" stroke="var(--card)" stroke-width="2"/>`; } });
  box.innerHTML = s + '</svg>'; $('key').hidden = !over;
}
function tick() { strip(); if (playing) raf = requestAnimationFrame(tick); }
function start() {
  const c = C[cur]; tap = null; over = false; audio.src = c.file; audio.currentTime = 0;
  audio.play().then(() => { playing = true; $('go').textContent = 'Reply now'; $('go').classList.add('hot'); $('verdict').textContent = 'Tap when it is your turn. The call plays on, so you will hear if you were early.'; tick(); }).catch(() => { $('verdict').textContent = 'The sound could not start. Try the button once more.'; });
}
function hit() {
  if (!playing) return start(); if (tap !== null) return;
  if (audio.currentTime < C[cur].zero) { $('verdict').textContent = 'The caller has not started yet. Keep listening.'; return; }
  tap = audio.currentTime; $('go').disabled = true; $('go').textContent = 'You spoke here'; $('verdict').textContent = 'Got it. Listen to the rest.';
}
function finish() {
  playing = false; over = true; cancelAnimationFrame(raf); const c = C[cur], y = you(c), [lk, held] = rivals(c); if (tap !== null) results[cur] = { cut: y.cut, wait: y.wait, lk: lk.cut, lkw: lk.wait };
  const L = lk.cut ? 'LiveKit as it comes would have jumped in too early.' : `LiveKit as it comes would have answered after ${sec(lk.wait)}.`, H = held.cut === lk.cut && Math.abs(held.wait - lk.wait) < .15 ? ' Knowing what was asked changes nothing here.' : held.cut ? ' Knowing what was asked, still too early.' : ` Knowing what was asked, it answers after ${sec(held.wait)}.`;
  $('verdict').textContent = (tap === null ? 'You never replied. ' : y.cut ? 'You jumped in too early. ' : `You answered ${sec(Math.max(0, y.wait))} after the last word. `) + L + H;
  $('go').disabled = false; $('go').classList.remove('hot'); $('go').textContent = 'Play it again'; strip(); tally();
}
function tally() { const r = Object.values(results); $('tally').textContent = r.length ? `Jumped in too early: you ${r.filter(x => x.cut).length}, LiveKit ${r.filter(x => x.lk).length}, of ${r.length} played` : `${C.length} calls`; }
function pick(i) { audio.pause(); cancelAnimationFrame(raf); playing = false; over = false; tap = null; cur = (i + C.length) % C.length; audio.removeAttribute('src'); $('go').disabled = false; $('go').classList.remove('hot'); $('go').textContent = `Play call ${cur + 1}`;
  $('verdict').textContent = `The agent asks: “${C[cur].ask.split(' ').slice(-10).join(' ')}”`; [...$('dots').children].forEach((b, k) => b.setAttribute('aria-current', k === cur)); strip(); }
audio.addEventListener('ended', finish);
$('go').onclick = hit; $('next').onclick = () => pick(cur + 1);
addEventListener('keydown', e => { if (e.code === 'Space' && !/INPUT|SELECT|BUTTON|A/.test(e.target.tagName)) { e.preventDefault(); if (!e.repeat) hit(); } });

// ---- the lab
let KINDS = [], curve = {}, defPt = {};
function setCtl() { for (const k of ['use', 'lo', 'hi', 'hold', 'hold2', 'L', 'thr', 'lag']) $(k).value = state[k]; [...$('slow').children].forEach(b => b.setAttribute('aria-pressed', state.slow.includes(b.dataset.k))); $('stop').setAttribute('aria-pressed', state.stop); draw(); }
function base(L, lag) { const key = L + '|' + lag; if (!curve[key]) { curve[key] = []; for (let d = Math.max(.26, lag); d <= 3.01; d += d < 1 ? .08 : .2) { const r = score(T, { use: 'silence', lo: d }, L); curve[key].push([r.mean, r.cut]); } defPt[key] = score(T, setOf({ ...DEF, lag }), L); } return { c: curve[key], d: defPt[key] }; }
const numWait = r => { const d = [...r.by.address.d, ...r.by['phone number'].d]; return d.reduce((a, b) => a + b, 0) / d.length; };
function draw() {
  $('loO').textContent = state.lo.toFixed(2) + ' s'; $('hiO').textContent = $('holdO').textContent = ''; $('hiO').textContent = sec(state.hi); $('holdO').textContent = state.slow.length ? sec(state.hold) : 'pick a question first'; $('hold2O').textContent = state.slow.length ? sec(Math.max(state.hold, state.hold2)) : ''; $('hold2Box').hidden = state.use === 'silence'; $('hold2').disabled = !state.slow.length; $('LO').textContent = sec(state.L); $('lagO').textContent = sec(state.lag); $('thrO').textContent = state.thr.toFixed(2); $('thrBox').hidden = state.use !== 'livekit'; $('hiBox').hidden = state.use === 'silence'; $('hold').disabled = !state.slow.length; $('stop').disabled = !state.slow.some(k => k === 'address' || k === 'phone number');
  const r = score(T, setOf(state), state.L), { c, d } = base(state.L, state.lag), W = Math.max(300, $('chart').clientWidth), H = Math.min(420, W * .72), m = { l: 34, r: 14, t: 28, b: 44 }, xm = 3, ym = Math.ceil(c[0][1] / 5) * 5, X = v => m.l + Math.min(v, xm) / xm * (W - m.l - m.r), Y = v => H - m.b - v / ym * (H - m.t - m.b);
  let s = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="How often the agent starts before the caller has finished, per 100 answers, against the average wait before the agent decides to reply"><text x="0" y="13" font-size="14">Agent jumps in early, per 100 answers</text>`;
  for (let v = 0; v <= ym; v += 5) s += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${m.l - 8}" y="${Y(v) + 4}" font-size="13" text-anchor="end">${v}</text>`;
  for (let v = 0; v <= xm; v += .5) s += `<text x="${X(v)}" y="${H - m.b + 18}" font-size="13" text-anchor="middle">${v}</text>`;
  s += `<text x="${W - m.r}" y="${H - 6}" font-size="14" text-anchor="end">Average wait before it decides to reply, seconds</text><path d="${c.map((p, i) => (i ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join('')}" fill="none" stroke="var(--mute)" stroke-width="3"/>`;
  const k = c[Math.floor(c.length * .72)]; s += `<text x="${X(k[0])}" y="${Y(k[1]) - 12}" font-size="14">silence only</text>`;
  const same = Math.hypot(X(r.mean) - X(d.mean), Y(r.cut) - Y(d.cut)) < 14; if (!same) s += `<circle cx="${X(d.mean)}" cy="${Y(d.cut)}" r="7" fill="var(--bg)" stroke="var(--ink)" stroke-width="2.5"/><text x="${X(d.mean) - 13}" y="${Y(d.cut) + 5}" font-size="14" text-anchor="end">defaults</text>`;
  s += `<circle cx="${X(r.mean)}" cy="${Y(r.cut)}" r="11" fill="var(--blue)"/><text x="${X(r.mean) + 17}" y="${Y(r.cut) + 5}" font-size="16" font-weight="700">${same ? 'LiveKit’s defaults' : 'yours'}</text></svg>`;
  $('chart').innerHTML = s;
  $('nums').innerHTML = [[r.cut.toFixed(1), 'answers per 100 where the agent jumps in early'], [r.mean.toFixed(2) + ' s', 'average wait, all answers'], [r.slow.toFixed(0) + '%', 'of callers wait over 1.5 s'], [numWait(r).toFixed(2) + ' s', 'average wait after an address or phone question']].map(x => `<div><b>${x[0]}</b><span>${x[1]}</span></div>`).join('');
}
for (const k of ['lo', 'hi', 'hold', 'hold2', 'L', 'thr', 'lag']) $(k).oninput = e => { state[k] = +e.target.value; draw(); };
$('stop').onclick = () => { state.stop = !state.stop; setCtl(); };
$('use').onchange = e => { state.use = e.target.value; draw(); };
$('def').onclick = () => { state = { ...DEF, slow: [] }; setCtl(); }; $('best').onclick = () => { state = { ...BEST, slow: [...BEST.slow] }; setCtl(); };

// the numbers in the text come from the same replay as the chart
function prose() {
  const d = score(T, setOf(DEF), .7), b = score(T, setOf(BEST), .7), pc = x => (100 * x.by.address.cut / x.by.address.n).toFixed(0), num = r => [...r.by.address.d, ...r.by['phone number'].d], w = num(b), long = w => Math.round(100 * w.filter(x => x > 2.4).length / w.length), late = t => { const w = t.s.filter(x => x[2]); return w.some((x, i) => i && x[0] - w[i - 1][1] > 2); }, S = T.filter(t => !late(t));
  const v = { dcut: d.cut.toFixed(1), bcut: b.cut.toFixed(1), dshort: score(S, setOf(DEF), .7).cut.toFixed(1), bshort: score(S, setOf(BEST), .7).cut.toFixed(1), dadr: pc(d), badr: pc(b), dnum: numWait(d).toFixed(1), bnum: numWait(b).toFixed(1), full: long(w), dfull: long(num(d)), half: Math.round(100 * w.filter(x => x < .6).length / w.length) };
  document.querySelectorAll('[data-v]').forEach(e => { e.textContent = v[e.dataset.v]; });
}
// ---- what was asked
function asks() {
  const by = {}; for (const t of T) { const w = t.s.filter(x => x[2]), b = by[t.k] || (by[t.k] = [0, 0]); b[0]++; if (w.some((x, i) => i && x[0] - w[i - 1][1] > 1)) b[1]++; }
  KINDS = Object.entries(by).map(([k, [n, c]]) => ({ k, n, p: 100 * c / n })).sort((a, b) => b.p - a.p);
  $('asks').innerHTML = KINDS.map(x => `<div class="ask ${x.p > 30 ? 'long' : ''}"><span>${esc(x.k[0].toUpperCase() + x.k.slice(1))}</span><div><div class="bar" style="width:${x.p}%"></div></div><b>${x.p.toFixed(0)}%</b></div>`).join('');
  $('slow').innerHTML = KINDS.filter(x => x.k !== 'other').map(x => `<button type="button" data-k="${esc(x.k)}" aria-pressed="false">${esc(x.k)}</button>`).join('');
  $('slow').onclick = e => { const k = e.target.dataset.k; if (!k) return; state.slow = state.slow.includes(k) ? state.slow.filter(x => x !== k) : [...state.slow, k]; setCtl(); };
}
// ---- real recognisers: typed in from results/real_words.txt and results/digits.txt
const rows = (id, R) => { $(id).innerHTML = R.map(([n, p, long]) => `<div class="ask ${long ? 'long' : ''}"><span>${n}</span><div><div class="bar" style="width:${p}%"></div></div><b>${p}%</b></div>`).join(''); };
rows('ears', [['LiveKit’s defaults', 46, 1], ['Typed by a person', 15], ['Kroko', 16], ['Nemotron', 17], ['Parakeet', 15]]);
rows('pairs', [['Kroko, no pair', 87], ['Kroko, a pair', 61, 1], ['Nemotron, no pair', 78], ['Nemotron, a pair', 53, 1], ['Parakeet, no pair', 71], ['Parakeet, a pair', 68]]);
Promise.all(['turns.json', 'clips.json'].map(f => fetch(f).then(r => { if (!r.ok) throw f; return r.json(); }))).then(([t, c]) => {
  T = t; C = c; $('dots').innerHTML = C.map((_, i) => `<button type="button" aria-label="Call ${i + 1}">${i + 1}</button>`).join(''); [...$('dots').children].forEach((b, i) => b.onclick = () => pick(i));
  asks(); prose(); pick(0); tally(); setCtl(); new ResizeObserver(() => { if (!playing) strip(); draw(); }).observe(document.body);
}).catch(e => { $('verdict').textContent = 'The calls could not be loaded. Reload the page to try again.'; console.error(e); });
