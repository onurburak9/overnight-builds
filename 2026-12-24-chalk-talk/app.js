import { START, HOOP, dist } from './lib/court.js'; import { tag } from './lib/tag.js'; import { fuse, carry, DEFAULTS } from './lib/fuse.js';
import { resolve } from './lib/resolve.js'; import { parse } from './lib/parse.js'; import { build, at, total, clean, say } from './lib/play.js'; import { turnText, followText, SYSTEM } from './lib/prompt.js'; import { ends } from './lib/turn.js'; import { okPlay, firstJSON, middle } from './lib/check.js';
const $ = (id) => document.getElementById(id), NS = 'http://www.w3.org/2000/svg';
const el = (p, n, a = {}, t) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (t != null) e.textContent = t; p.append(e); return e; };
const Y = (y) => 47 - y, still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const S = { touches: [], words: [], times: null, steps: [], beats: [], fused: null, slots: [], lagPost: null, t0: 0, raf: 0 };

// ---- court ----
const C = $('court'), L = {};
{ const w = 'var(--wood2)'; for (let x = 0; x < 50; x += 4) if ((x / 4) % 2) el(C, 'rect', { x, y: 0, width: 4, height: 47, fill: w, opacity: .55 });
  const g = el(C, 'g', { fill: 'none', stroke: '#fff', 'stroke-width': .35 });
  el(g, 'rect', { x: 17, y: Y(19), width: 16, height: 19, fill: 'var(--key)' }); el(g, 'circle', { cx: 25, cy: Y(19), r: 6 });
  el(g, 'path', { d: `M3 47V${Y(14)}A23.75 23.75 0 0 1 47 ${Y(14)}V47` }); el(g, 'path', { d: `M21 ${Y(5.25)}A4 4 0 0 1 29 ${Y(5.25)}` });
  el(g, 'path', { d: `M19 0A6 6 0 0 0 31 0` }); el(g, 'rect', { x: 0, y: 0, width: 50, height: 47 }); el(g, 'path', { d: `M22 ${Y(4)}H28`, 'stroke-width': .5 }); el(g, 'circle', { cx: 25, cy: Y(5.25), r: .75, stroke: 'var(--off)', 'stroke-width': .4 });
  L.path = el(C, 'g', { fill: 'none', stroke: '#10151b', 'stroke-width': .42, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }); L.touch = el(C, 'g'); L.men = el(C, 'g'); L.ball = el(C, 'circle', { r: .95, fill: '#f57a1f', stroke: '#10151b', 'stroke-width': .22 }); L.num = el(C, 'g', { id: 'nums' }); }
const men = {}; for (const id in START) { const g = el(L.men, 'g'), o = id[0] === 'O'; el(g, 'circle', { r: 1.75, fill: o ? 'var(--off)' : '#fff', stroke: '#10151b', 'stroke-width': .25 }); el(g, 'text', { y: .72, 'text-anchor': 'middle', 'font-size': 2.05, 'font-weight': 600, fill: o ? '#fff' : '#10151b' }, o ? id[1] : id); men[id] = g; }
const place = (st) => { for (const id in st.pos) men[id].setAttribute('transform', `translate(${st.pos[id][0]} ${Y(st.pos[id][1])})`); const b = st.ball ?? st.pos[ball()]; const held = !st.air; L.ball.setAttribute('cx', b[0] + (held ? 1.6 : 0)); L.ball.setAttribute('cy', Y(b[1]) - (held ? -1.3 : 0)); L.ball.setAttribute('r', .95 + (st.air ?? 0) * .5); };
const ball = () => 'O' + $('ball').value;
// S.base: the play so far when a new turn adds to it. Players and ball are then where that play left them.
const stand = () => S.base?.pos ?? START, holds = () => S.base?.holder ?? ball();
const xyOf = (e) => { const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(C.getScreenCTM().inverse()); return [Math.min(50, Math.max(0, p.x)), Math.min(47, Math.max(0, Y(p.y)))]; };
function drawPaths() { L.path.replaceChildren(); const put = (d, a = {}) => el(L.path, 'path', { d, ...a });
  S.beats.forEach((b) => b.items.forEach((it) => { if (!it.a && it.act !== 'mark') return; const [x1, y1] = it.a ?? it.b, [x2, y2] = it.b, l = Math.hypot(x2 - x1, y2 - y1), ux = (x2 - x1) / (l || 1), uy = (y2 - y1) / (l || 1), q = (k, s = 0) => `${(x1 + ux * k - uy * s).toFixed(2)} ${Y(y1 + uy * k + ux * s).toFixed(2)}`;
    if (it.act === 'mark') return el(L.path, 'circle', { cx: x2, cy: Y(y2), r: 2.4, stroke: '#ffd23f', 'stroke-width': .6 }); if (l < 1) return;
    const a = Math.min(1.9, l / 3), z = l - (it.act === 'pass' || it.act === 'handoff' ? 2 : 0); const head = `M${q(z - 1.1, .75)}L${q(z)}L${q(z - 1.1, -.75)}`;
    if (it.act === 'pass' || it.act === 'shoot' || it.act === 'handoff') put(`M${q(a)}L${q(z)}`, { 'stroke-dasharray': it.act === 'shoot' ? '.2 1' : '1.1 .9' }), put(head);
    else if (it.act === 'dribble') { let d = `M${q(a)}`; const n = Math.max(2, Math.round((z - a - 1.2) / 1.1)); for (let k = 1; k <= n; k++) d += `L${q(a + (z - a - 1.2) * k / n, k === n ? 0 : k % 2 ? .6 : -.6)}`; put(d + `L${q(z)}`); put(head); }
    else { put(`M${q(a)}L${q(z)}`); put(it.act === 'screen' ? `M${q(z, 1.5)}L${q(z, -1.5)}` : head, it.act === 'screen' ? { 'stroke-width': .7 } : {}); } })); }
function drawTouches() { L.touch.replaceChildren(); L.num.replaceChildren(); S.touches.forEach((t, i) => { const stray = S.fused && !S.fused.picks.some((p) => p.touch === i), [x, y] = t.xy ?? t.from; if (t.type === 'drag') { const [a, b] = t.from, [c, d] = t.to, l = Math.hypot(c - a, d - b) || 1, u = (c - a) / l, v = (d - b) / l, q = (k, w) => `${c - u * k - v * w} ${Y(d - v * k + u * w)}`; el(L.touch, 'path', { d: `M${a} ${Y(b)}L${c} ${Y(d)}M${q(2.2, 1.6)}L${c} ${Y(d)}L${q(2.2, -1.6)}`, fill: 'none', stroke: '#ffd23f', 'stroke-width': 1, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', opacity: .85 }); } el(L.touch, 'circle', { cx: x, cy: Y(y), r: 2.5, fill: '#ffd23f', opacity: stray ? .2 : .5 }); const nx = x > 46 ? x - 2.4 : x + 2.4, ny = Math.max(1.4, Y(y) - 2.2); el(L.num, 'circle', { cx: nx, cy: ny, r: 1.25, fill: '#ffd23f', stroke: '#10151b', 'stroke-width': .2, opacity: stray ? .5 : 1 }); el(L.num, 'text', { x: nx, y: ny + .62, 'text-anchor': 'middle', 'font-size': 1.75, 'font-weight': 600, fill: '#10151b' }, i + 1); }); }

// ---- touching ----
let down = null; const now = () => (performance.now() - S.t0) / 1000;
C.addEventListener('pointerdown', (e) => { if (S.replaying) return; stop(); down = { t: now(), xy: xyOf(e), id: e.pointerId }; try { C.setPointerCapture(e.pointerId); } catch {} });
C.addEventListener('pointerup', (e) => { if (!down || e.pointerId !== down.id) return; const p = xyOf(e); newPlay(); S.touches.push(dist(p, down.xy) > 3 ? { type: 'drag', t: down.t, t2: now(), from: down.xy, to: p } : { type: 'tap', t: down.t, xy: down.xy }); down = null; touched(); });
C.addEventListener('pointercancel', () => (down = null));
// a finger that starts on a player draws; one that starts on the floor can scroll the page up or down
C.addEventListener('touchstart', (e) => { const p = xyOf(e.changedTouches[0]); if (Object.values(stand()).some((q) => dist(p, q) < 4)) e.preventDefault(); }, { passive: false });
// keys: arrows move a ring (Shift for bigger steps), 1 to 5 jump to a player, Enter or Space touches
const K = el(C, 'circle', { r: 2.2, fill: 'none', stroke: '#10151b', 'stroke-width': .35, 'stroke-dasharray': '.9 .6', visibility: 'hidden' }); let kp = [25, 19];
const ring = () => { K.setAttribute('cx', kp[0]); K.setAttribute('cy', Y(kp[1])); K.setAttribute('visibility', 'visible'); };
C.addEventListener('blur', () => K.setAttribute('visibility', 'hidden'));
C.addEventListener('keydown', (e) => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key], n = e.shiftKey ? 5 : 1; if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (d) kp = [Math.min(50, Math.max(0, kp[0] + n * d[0])), Math.min(47, Math.max(0, kp[1] + n * d[1]))]; else if (/^[1-5]$/.test(e.key)) kp = [...stand()['O' + e.key]]; else if (e.key === 'Enter' || e.key === ' ') { if (S.replaying || e.repeat) return e.preventDefault(); stop(); newPlay(); S.touches.push({ type: 'tap', t: now(), xy: [...kp] }); touched(); } else return;
  e.preventDefault(); ring(); });
const note = (t) => ($('note').textContent = t);
const touched = () => { S.fused = null; S.stale = true; drawTouches(); told(); };
function newPlay() { if (!S.sample && !S.done) return; const old = { touches: S.touches, words: S.words, times: S.times, text: $('text').value, steps: S.steps, base: S.base, ball: $('ball').value, sample: S.sample, done: S.done, slots: S.slots, fused: S.fused }; fresh(); S.old = old; }
function bringBack() { const o = S.old; fresh(); Object.assign(S, { touches: o.touches, words: o.words, times: o.times, base: o.base, sample: o.sample, slots: o.slots }); $('ball').value = o.ball; $('ball').disabled = !!o.base; $('text').value = o.text; S.fused = o.fused; if (o.steps.length) show(o.steps); S.done = o.done; note('Here is the last play again.'); }
const told = () => note(`${S.touches.length} ${S.touches.length === 1 ? 'touch' : 'touches'} so far. ${S.listening ? 'Keep talking.' : 'Type or say the play, then Draw it.'}${S.old && S.touches.length === 1 ? ' Undo touch brings the last play back.' : ''}`);
function fresh() { S.reading = null; S.base = null; S.old = null; S.stale = false; $('ball').disabled = false; $('add').disabled = true; $('claude').disabled = false; S.touches = []; S.fused = null; S.beats = []; S.steps = []; S.sample = null; S.done = false; $('steps').replaceChildren(); $('line').replaceChildren(); $('gets').textContent = ''; drawPaths(); drawTouches(); place({ pos: START }); pressed(null); }
function addTo() { if (!S.steps.length) return; stop(); S.reading = null; $('claude').disabled = false; S.base = { steps: S.steps, pos: structuredClone(S.beats.at(-1).to), holder: S.beats.at(-1).after }; S.touches = []; S.fused = null; S.sample = null; S.done = false; S.times = null; S.old = null; $('ball').disabled = true; S.t0 = performance.now(); $('text').value = ''; $('line').replaceChildren(); $('gets').textContent = ''; $('add').disabled = true; pressed(null); drawTouches(); place({ pos: S.base.pos, ball: S.base.pos[S.base.holder] }); note(`Now say what comes next. Everyone stands where the play left them.${S.sampleFn ? ' To change an earlier step, say it and press Let Claude read it.' : ' The board can only add steps, not change earlier ones.'}`); }
$('add').onclick = addTo;

// ---- words -> play ----
const split = (s) => s.toLowerCase().replace(/[’]/g, "'").replace(/[^a-z0-9' ]+/g, ' ').split(/\s+/).filter(Boolean);
function draw(run = true) {
  S.words = split($('text').value); if (!S.words.length) return note('Say or type the play first.');
  const timed = S.times && S.times.length === S.words.length;
  S.slots = tag(S.words).map((s) => ({ ...s, t: timed ? S.times[s.w] : s.w }));
  S.fused = fuse(S.slots, S.touches, { useTime: !!timed, lagPost: S.lagPost ?? undefined, pos: stand() });
  let refs = resolve(S.slots, S.fused.picks, holds(), S.words); const first = S.base || S.sample ? null : starter(refs); let said = '';
  if (first && first !== ball()) { if (S.ballSet) said = `${ball()[1]} has the ball, so I drew it that way. Change “Ball starts with” if ${first[1]} should.`; else { $('ball').value = first[1]; refs = resolve(S.slots, S.fused.picks, holds(), S.words); said = `The ball starts with ${first[1]}, since you had ${first[1]} play it first.`; } }
  const got = parse(S.words, refs, holds()); show([...(S.base?.steps ?? []), ...got], refs); S.done = true; keep();
  const gone = S.touches.map((_, i) => i + 1).filter((i) => !S.fused.picks.some((p) => p.touch === i - 1)), bare = S.slots.find((x, i) => S.fused.picks[i].touch == null && /^(here|there)$/.test(S.words[x.w])), q = refs.find((r) => r.ask);
  const hints = [said, bare && `“${S.words[bare.w]}” has no touch.`, gone.length && `Touch ${gone.join(' and ')} matched no word.`, !bare && !gone.length && q && `I’m not sure which touch “${S.words[q.w]}” means.`, got.length && S.words.filter((w) => DO.test(w)).length > got.length && `I may have missed a step. The board’s own rules get about half of plays whole${S.sampleFn ? ', so try Let Claude read it' : ''}.`].filter(Boolean).join(' ');
  if (got.length) { note(hints); if (run) play(); } else note(hints || 'I heard the words but no play in them. Try “he cuts here” with two touches.');
}
const DO = /^(pass|passes|cuts?|screens?|shoots?|goes|rolls?|drives?|kicks|hits|pops|slides|dribbles|gets|flares?|flash|flashes|hands)$/;
/** The player who was touched or named right before the first pass, shot or drive: they must have the ball. */
function starter(refs) { const v = S.words.findIndex((w) => /^(pass|passes|shoots?|drives?|dribbles?|kicks|throws|swings|feeds|hands|lobs)$/.test(w)); const r = refs.filter((r) => r.kind === 'player' && r.w < v && v - r.w <= 2 && !S.slots[r.slot].obj).at(-1); return v > 0 && r && r.how !== 'back' && r.value?.[0] === 'O' && !S.words.slice(0, r.w).some((w) => DO.test(w)) ? r.value : null; }
const asks = (words, touches) => `Ball starts with ${ball()}.\n${S.base ? followText(S.base.steps, words, touches, S.base.pos, S.base.holder) : turnText(words, null, touches)}`;
function show(steps, refs) { S.stale = false; S.steps = steps; S.beats = build(steps, ball()); $('steps').replaceChildren(...say(steps).map((t) => { const li = document.createElement('li'); li.textContent = t; return li; })); drawPaths(); drawTouches(); if (refs) drawLine(refs); $('gets').textContent = asks(S.words, S.touches); $('add').disabled = !steps.length; place({ pos: START }); }
function drawLine(refs) { const V = $('line'); V.replaceChildren(); const timed = S.times && S.times.length === S.words.length, n = S.words.length, byW = new Map(S.slots.map((s, i) => [s.w, i])); const w0 = V.parentElement.clientWidth; let X = [], W;
  if (timed) { const t0 = Math.min(S.times[0], ...S.touches.map((t) => t.t)) - .2, t1 = Math.max(S.times.at(-1) + .6, ...S.touches.map((t) => t.t2 ?? t.t)) + .3; W = Math.max(w0, (t1 - t0) * 95); const f = (t) => 14 + (t - t0) / (t1 - t0) * (W - 60); X = S.times.map(f); S.touches.forEach((t) => (t.x = f(t.t))); } else { let x = 6; for (const w of S.words) { X.push(x); x += w.length * 8.4 + 12; } W = Math.max(w0, x); S.touches.forEach((t, i) => (t.x = 20 + (i + .5) / S.touches.length * (Math.min(W, x) - 40))); }
  V.setAttribute('width', W); V.setAttribute('viewBox', `0 0 ${W} 150`); let lastEnd = -9, row = 0; const YS = [];
  S.words.forEach((w, i) => { row = X[i] < lastEnd ? 1 - row : 0; YS[i] = 24 + row * 20; lastEnd = X[i] + w.length * 8 + 6; el(V, 'text', { x: X[i], y: YS[i], 'font-size': 16, 'font-weight': byW.has(i) ? 600 : 400, fill: byW.has(i) ? 'var(--ink)' : 'var(--soft)' }, w); });
  S.fused.picks.forEach((p, i) => { if (p.touch == null) return; const s = S.slots[i], t = S.touches[p.touch], x1 = X[s.w] + 8, y1 = YS[s.w] + 6, x2 = p.part === 'end' && timed ? t.x + 26 : t.x; el(V, 'path', { d: `M${x1} ${y1}C${x1} ${y1 + 34} ${x2} 78 ${x2} 108`, fill: 'none', stroke: p.ask ? 'var(--off)' : 'var(--key)', 'stroke-width': 2.5, 'stroke-dasharray': p.ask ? '4 4' : 'none' }); });
  S.touches.forEach((t, i) => { const used = S.fused.picks.some((p) => p.touch === i); el(V, 'circle', { cx: t.x, cy: 120, r: 13, fill: '#ffd23f', opacity: used ? 1 : .35 }); el(V, 'text', { x: t.x, y: 125, 'text-anchor': 'middle', 'font-size': 14, 'font-weight': 600, fill: '#10151b' }, i + 1); if (!used) el(V, 'text', { x: t.x, y: 147, 'text-anchor': 'middle', 'font-size': 13, fill: 'var(--soft)' }, 'stray'); }); }
function stop() { cancelAnimationFrame(S.raf); [...$('steps').children].forEach((l) => l.classList.remove('now')); }
function play() { stop(); if (!S.beats.length) return note('Nothing to run yet.'); const T = total(S.beats), t0 = performance.now(), of = []; S.beats.forEach((b, i) => b.items.forEach(() => of.push(i))); if (still) return place(at(S.beats, T + 1)); const f = () => { const s = at(S.beats, (performance.now() - t0) / 1000); place(s); [...$('steps').children].forEach((l, i) => l.classList.toggle('now', !s.done && of[i] === s.beat)); if (!s.done) S.raf = requestAnimationFrame(f); }; f(); }
$('go').onclick = () => { if (S.replaying) return; draw(); if (S.auto && S.words.length) claudeReads(); }; $('run').onclick = () => { if (S.replaying) return; S.beats.length && !(S.stale && $('text').value.trim()) ? play() : draw(); }; $('clear').onclick = () => { fresh(); $('ball').value = '1'; S.ballSet = false; place({ pos: START }); $('text').value = ''; S.times = null; note(''); };
$('undo').onclick = () => { if (S.replaying) return; if (S.old && S.touches.length <= 1) return bringBack(); if (!S.touches.length) return note('No touches to undo.'); S.touches.pop(); S.done = false; S.sample = null; pressed(null); S.stale = true; S.fused = null; drawTouches(); note(`${S.touches.length} ${S.touches.length === 1 ? 'touch' : 'touches'} left.`); };
$('text').addEventListener('input', () => { S.times = null; S.stale = true; if (S.sample) { const v = $('text').value; fresh(); $('text').value = v; } }); $('ball').onchange = () => { S.ballSet = true; if (S.steps.length) draw(false); else place({ pos: START }); };

// ---- samples ----
const pressed = (i) => [...$('samples').children].forEach((b, k) => b.setAttribute('aria-pressed', k === i));
const samples = await (await fetch('samples.json')).json();
samples.forEach((d, i) => { const b = document.createElement('button'); b.textContent = d.text; if (d.hint) { const h = document.createElement('small'); h.textContent = d.hint; b.append(document.createElement('br'), h); } b.setAttribute('aria-pressed', 'false'); b.onclick = () => replay(i); $('samples').append(b); });
function replay(i, quick) { const d = samples[i]; fresh(); $('ball').value = d.ball[1]; place({ pos: START }); pressed(i); S.sample = d; $('text').value = quick ? d.text : ''; const end = () => { S.touches = structuredClone(d.touches); S.times = d.times; $('text').value = d.text; S.replaying = false; draw(!quick); };
  if (quick || still) return end(); S.replaying = true; const t0 = performance.now(), tk = (S.token = {}); const f = () => { if (S.token !== tk || S.sample !== d) return (S.replaying = false); const t = (performance.now() - t0) / 1000; $('text').value = d.words.filter((_, k) => d.times[k] <= t).join(' '); const n = d.touches.filter((x) => x.t <= t); if (n.length !== S.touches.length) { S.touches = structuredClone(n); drawTouches(); } if (t > d.times.at(-1) + .7 && n.length === d.touches.length) return end(); requestAnimationFrame(f); }; f(); }

// ---- microphone: the browser gives no word times, so each word gets the moment it first appeared ----
const Rec = self.SpeechRecognition ?? self.webkitSpeechRecognition;
if (Rec) { $('mic').hidden = false; let r = null; $('mic').onclick = () => { if (S.listening) return r.stop(); if (!S.base || S.done) fresh(); else { S.touches = []; drawTouches(); } $('text').value = ''; S.t0 = performance.now(); r = new Rec(); r.lang = 'en-US'; r.interimResults = true; r.continuous = true; let seen = []; 
    r.onstart = () => { S.listening = true; $('mic').classList.add('on'); $('mic').textContent = 'Done'; note('Talk and touch. Press Done at the end.'); };
    r.onresult = (e) => { const w = split([...e.results].map((x) => x[0].transcript).join(' ')), t = now(); const T = w.map((_, i) => seen[i] ?? null); let k = T.findIndex((x) => x == null); if (k >= 0) { const from = k ? T[k - 1] : t - .25 * w.length, m = w.length - k; for (let j = k; j < w.length; j++) T[j] = Math.max(from + .05, t - .3 - .22 * (w.length - 1 - j)); } seen = T; S.times = T; $('text').value = w.join(' '); };
    r.onerror = (e) => note(e.error === 'no-speech' ? 'I heard nothing.' : 'Voice input isn’t available here. Type the play and touch the board.'); r.onend = () => { S.listening = false; $('mic').classList.remove('on'); $('mic').textContent = 'Talk'; if ($('text').value) { draw(); if (S.auto) claudeReads(); } }; try { r.start(); } catch { note('Voice input isn’t available here. Type the play and touch the board.'); } }; }

// ---- Claude's reading: on a click, and after that by itself for each new play in this visit ----
async function claudeReads() {
  const words = split($('text').value); if (!words.length || !S.sampleFn) return; const run = (S.reading = {}), t0 = performance.now(), touches = structuredClone(S.touches);
  $('claude').disabled = true; note('The board drew its guess. Claude is reading it now…');
  try {
    const a = await S.sampleFn.json(`${SYSTEM}\n\n${asks(words, touches)}`, { cache: false }); if (S.reading !== run) return;
    const steps = clean(a?.steps), sec = ((performance.now() - t0) / 1000).toFixed(1), ask = typeof a?.ask === 'string' ? a.ask.slice(0, 160) : ''; S.auto = true;
    if (!steps.length) return note(ask ? `Claude asks: ${ask}` : 'Claude found no play in that.');
    const agree = JSON.stringify(say(steps)) === JSON.stringify(say(S.steps)); if (!agree) { show(steps); play(); }
    note(`${agree ? 'Claude read it the same way' : 'Claude read it differently, so this is Claude’s version'} (${sec} s).${ask ? ` Claude asks: ${ask}` : ''}`);
  } catch (e) { if (S.reading === run) note(e?.code === 'rate_limited' ? 'Claude is busy. Try again in a minute.' : 'Claude couldn’t read it this time, so this is the board’s own version.'); } finally { $('claude').disabled = false; }
}
(async () => { S.sampleFn = await self.claude?.use?.('sample').catch(() => null); if (!S.sampleFn) return; $('claude').hidden = false; $('live').hidden = false; $('claude').onclick = () => { if (!S.done) draw(false); claudeReads(); }; })();

// ---- the live test: only on a click, one request at a time, stops on the first refusal ----
let ac = null; $('stop').onclick = () => ac?.abort();
$('time').onclick = async () => {
  if (ac || !S.sampleFn) return; const mineAc = (ac = new AbortController()), N = $('liveNote'), body = $('liveT').tBodies[0]; $('time').disabled = true; $('stop').hidden = false; body.replaceChildren(); $('liveT').hidden = false; let end = '';
  try {
    const items = await (await fetch('live.json')).json();
    for (const [tier, name] of [['quick', 'Small'], ['default', 'Standard']]) {
      const tr = body.insertRow(), cell = Array.from({ length: 5 }, () => tr.insertCell()), first = [], whole = []; let ok = 0, ask = 0, n = 0; cell[0].textContent = name;
      for (const it of items) { N.textContent = `${name} model, play ${n + 1} of ${items.length}…`; const t0 = performance.now(); let f = null;
        const a = await S.sampleFn(`${SYSTEM}\n\nBall starts with ${it.ball}.\n${it.text}`, { modelTier: tier, cache: false, signal: mineAc.signal, onText: ({ text }) => { if (f == null && text.includes('{')) f = (performance.now() - t0) / 1000; } });
        const s = (performance.now() - t0) / 1000, j = firstJSON(a.text ?? ''); n++; ok += okPlay(clean(j?.steps), it.want); if (typeof j?.ask === 'string' && j.ask) ask++; whole.push(s); if (f != null) first.push(f);
        cell[1].textContent = `${ok} of ${n}`; cell[2].textContent = ask; cell[3].textContent = first.length ? middle(first).toFixed(1) + ' s' : 'n/a'; cell[4].textContent = middle(whole).toFixed(1) + ' s'; } }
    end = 'Done. Times are the middle of the ten and include the trip through claude.ai, so a direct connection should be faster. Ten plays is a small sample.';
  } catch (e) { end = mineAc.signal.aborted ? 'Stopped.' : e?.code === 'rate_limited' ? 'Claude is busy, so I stopped. Try again in a minute.' : 'Claude couldn’t answer, so I stopped.'; } finally { N.textContent = end; $('time').disabled = false; $('stop').hidden = true; ac = null; }
};

// ---- the viewer's own plays: kept in this browser only, copied out by hand ----
let mine = []; try { mine = JSON.parse(localStorage.getItem('chalk.mine')) ?? []; if (!Array.isArray(mine)) mine = []; } catch {}
function keep() { if (S.base || S.sample || !S.touches.length || !S.words.length) return; const r = (x) => (typeof x === 'number' ? Math.round(x * 100) / 100 : x), t0 = Math.min(S.touches[0].t, S.times?.[0] ?? Infinity); const o = { spoken: !!S.times, ball: ball(), words: S.words, times: S.times?.map((t) => r(t - t0)) ?? null, touches: S.touches.map((t) => ({ type: t.type, t: r(t.t - t0), ...(t.xy ? { xy: t.xy.map(r) } : { t2: r(t.t2 - t0), from: t.from.map(r), to: t.to.map(r) }) })), board: S.steps }; const k = JSON.stringify([o.words, o.touches]); if (mine.length && JSON.stringify([mine.at(-1).words, mine.at(-1).touches]) === k) mine.pop(); mine.push(o); mine = mine.slice(-50); try { localStorage.setItem('chalk.mine', JSON.stringify(mine)); } catch {} count(); }
function count() { $('mine').hidden = !mine.length; $('mineN').textContent = `${mine.length} of your own so far, kept in this browser. Paste them into our chat and I can test on real touches.`; }
$('copy').onclick = async () => { try { await navigator.clipboard.writeText(mine.map((x) => JSON.stringify(x)).join('\n')); note('Copied.'); } catch { note('Copying was refused by the browser.'); } }; count();

// ---- numbers ----
const R = await (await fetch('results.json')).json();
const bars = (id, rows) => $(id).replaceChildren(...rows.map((r) => { const d = document.createElement('div'), mk = (t, x) => { const e = document.createElement(t); if (x != null) e.textContent = x; return e; }; d.className = 'bar' + (r.hi ? ' hi' : ''); const i = mk('i'), b = mk('b'); b.style.width = (r.of ? 100 * r.n / r.of : r.pct) + '%'; i.append(b); d.append(mk('span', r.name), i, mk('span', r.of ? r.n : Math.round(r.pct) + '%')); return d; }));
bars('plays', R.plays); bars('joins', R.joins); bars('plays2', R.plays2); bars('order', R.order); bars('pay', R.pay); bars('cover', R.cover); bars('cut', R.cut); bars('half', R.half);
$('again').textContent = `I ran the list and the numbered picture twice. The list got 75 and ${R.list2}, the picture 73 and ${R.again}: close, and too few runs to separate them. In the 40 order plays, a picture without numbers made Claude ask every time instead of guess.`;
$('glow').textContent = `The mark also has to be there when a frame is taken. LiveKit sends one frame a second while you talk and fewer in silence. If marks flash for 0.6 seconds, the model sees every touch in only ${R.glow.flash}% of turns. Marks that stay until the turn ends give ${R.glow.stay}%. Sending an extra frame right after each touch gives ${R.glow.ours}%, even with the short flash. In a LiveKit room on one machine, short flashes got 6 of 24 touches through and either fix got all 24. If your video runs half a second behind, both fixes lose some, so use them together.`;
$('finding').textContent = `With clean touches, exact times got all 80 and the plain list 77. With lost, stray and badly timed touches, the list got 146 of 160 and times 140. Over all ${R.times.n} pairs, times changed the score by ${String(R.times.diff).replace('-', '\u2212')} points (95% range ${String(R.times.lo).replace('-', '\u2212')} to ${R.times.hi}), so they aren’t worth the work. On a second subject, touching furniture on a floor plan, the list got all 40 sentences right.`;
// ---- who talks when: a touch in the silence ----
function drawTurn() {
  const v = (i) => Number($(i).value), f = v('tF'), gap = v('tW'), d = v('tD'), h = v('tH'), open = !!$('tO').value, word = f + gap, V = $('turn'), W = V.clientWidth, s1 = (x) => x.toFixed(1) + ' s'; if (!W) return;
  $('oF').textContent = s1(f); $('oW').textContent = s1(gap); $('oD').textContent = s1(d); $('oH').textContent = s1(h);
  const rows = [['LiveKit’s default', ends(.3, 0, [f])], [`${s1(d)} of silence, no hold`, d], [`${s1(d)}, and touches hold`, ends(d, h, [f])], [open ? `Touches hold, ${s1(d)} because of “to”` : 'Touches hold, 0.3 s: it sounds finished', ends(open ? d : .3, h, [f])]], T = Math.max(word * 1.35 + .6, ...rows.map((r) => r[1] + 1)), L0 = 74, X = (t) => L0 + t / T * (W - L0 - 8);
  V.replaceChildren(); V.setAttribute('viewBox', `0 0 ${W} 298`); const tx = (x, y, t, a = {}) => el(V, 'text', { x, y, 'font-size': 15, fill: '#fff', ...a }, t), box = (x, y, w, c, t, k = '#10151b') => { el(V, 'rect', { x, y, width: Math.max(4, w), height: 28, rx: 3, fill: c }); if (t) tx(x + 8, y + 19, t, { fill: k, 'font-weight': 600 }); };
  box(0, 8, L0, '#fff', open ? 'goes to' : 'screens'); box(X(word), 8, Math.min(60, W - X(word)), '#fff', 'there'); el(V, 'line', { x1: L0, x2: X(word), y1: 22, y2: 22, stroke: '#ffffff88', 'stroke-width': 2, 'stroke-dasharray': '2 5' }); el(V, 'circle', { cx: X(f), cy: 22, r: 12, fill: '#ffd23f', stroke: '#10151b' });
  el(V, 'line', { x1: X(word), x2: X(word), y1: 40, y2: 294, stroke: '#ffffff66' });
  rows.forEach(([n, e], i) => { const y = 50 + i * 62, cut = e < word; tx(0, y + 14, n); el(V, 'rect', { x: L0, y: y + 30, width: X(Math.min(e, word)) - L0, height: 10, fill: '#ffffff38' }); if (cut) box(X(e), y + 21, Math.min(104, W - X(e)), '#d62b1f', 'agent cuts in', '#fff'); else box(X(word), y + 21, Math.min(92, W - X(word)), '#ffd23f', 'hears it all'); });
  const e = rows[2][1]; $('turnSay').textContent = e >= word ? `The agent waits and hears the whole sentence. If you had nothing more to say, it would answer ${s1(e)} after your voice stopped.` : f >= d ? `The finger lands after the turn has ended, so the hold can’t help. The agent cuts in at ${s1(e)}.` : `The hold runs out ${s1(word - e)} too early. The agent cuts in at ${s1(e)}.`;
  if (e >= word && rows[3][1] < word) $('turnSay').textContent += ` The cheaper setting in the last row cuts in at ${s1(rows[3][1])}.`;
}
for (const i of ['tF', 'tW', 'tD', 'tH', 'tO']) $(i).addEventListener('input', drawTurn); const turnSize = new ResizeObserver(drawTurn); turnSize.observe($('turn').parentElement);
place({ pos: START }); replay(0, true); self.chalk = { S, addTo, draw, replay, fresh, claudeReads };
