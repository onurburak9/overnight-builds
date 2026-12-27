{
const $ = id => document.getElementById(id), NS = 'http://www.w3.org/2000/svg';
const el = (t, a = {}, ...c) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); e.append(...c); return e; };
const mk = (t, p = {}, ...c) => { const e = Object.assign(document.createElement(t), p); e.append(...c); return e; };
const clock = t => { t = Math.max(0, Math.round(t)); return Math.floor(t / 60) + ':' + String(t % 60).padStart(2, '0'); };
const secs = t => (t < 9.95 ? (Math.round(t * 10) / 10) : Math.round(t)) + ' s';
const S = { takes: [], sum: null, sel: null, cur: 0, pos: 0, demo: true, loop: false, busy: 0 };
let ctx, src, t0, jobs = new Map(), jn = 0, uid = 0, seq = 0, turn = 0, gen = 0;   // seq: summaries, turn: practice, gen: example loads
const waits = new Map();
const drop = t => { if (held?.t === t) held = null; waits.get(t.id)?.[1](new Error('gone')); waits.delete(t.id); W.postMessage({ drop: t.id }); };
const W = new Worker('worker.js');
W.onmessage = ({ data: m }) => {
  if (m.job) { const j = jobs.get(m.job); jobs.delete(m.job); m.error ? j[1](new Error(m.error)) : j[0](m); return; }
  const t = S.takes.find(x => x.id === m.id), w = waits.get(m.id);
  if (t && m.progress != null) { t.state = 'Listening, ' + Math.round(m.progress * 100) + '%'; if (t.say) t.say.textContent = t.state; }
  if (w && (m.done || m.error)) { waits.delete(m.id); w[m.error ? 1 : 0](m.error ? new Error('Something went wrong reading this one.') : m); }
};
const ask = (m, tr) => new Promise((a, b) => { m.job = ++jn; jobs.set(m.job, [a, b]); W.postMessage(m, tr || []); });
const audio = () => ctx ||= new (window.AudioContext || window.webkitAudioContext)();
const live = () => S.takes.filter(t => t.ready), used = () => S.sum ? S.used : [], T = i => used()[i];   // used: the takes in the picture

const apple = async b => { if (!b) return false; const s = new TextDecoder('latin1').decode(await b.arrayBuffer()); return /^(FORM....AIF|caff)/s.test(s) || s.slice(4, 8) === 'ftyp' && s.includes('alac'); };
async function mono(t, buf) {                              // to 11025 Hz for listening. buf: the browser's own copy, if it will do
  const n = Math.ceil(t.len * 11025), o = new OfflineAudioContext(1, n, 11025), s = o.createBufferSource(); if (!buf) { buf = o.createBuffer(1, t.pcm.length, t.sr); buf.copyToChannel(samples(t, 0, t.pcm.length), 0); } s.buffer = buf; s.connect(o.destination); s.start(); return (await o.startRendering()).getChannelData(0);
}
// A take is held as one channel of 16-bit sound, a quarter of what the browser's own copy of a stereo file takes (phones close pages that use too much);
// only the one being played is turned back.
const upside = buf => { const A = buf.getChannelData(0), B = buf.getChannelData(1); let a = 0, m = 0; for (let i = 0; i < A.length; i += 97) { a += A[i] * A[i]; m += (A[i] + B[i]) ** 2; } return m < a * .05; };      // the second channel is the first turned upside down (some adapters do this): together they'd be silence
async function pack(t, buf) {
  const N = buf.length, x = new Int16Array(N), n = buf.numberOfChannels, C = Array.from({ length: n === 2 && upside(buf) ? 1 : n }, (_, c) => buf.getChannelData(c)), A = C[0], B = C[1] || A, k = 32767 / Math.min(n, 2);
  for (let i = 0; i < N;) { const e = Math.min(N, i + 3e5); for (; i < e; i++) { let v = C.length < 3 ? (A[i] + B[i]) * 16383.5 : C.reduce((a, c) => a + c[i], 0) * k; x[i] = v > 32767 ? 32767 : v < -32768 ? -32768 : v; } await new Promise(r => setTimeout(r)); }      // a few seconds of sound a step, so the page stays awake
  t.pcm = x; t.sr = buf.sampleRate; t.len = buf.duration;
}
const wav = t => { const n = t.pcm.length * 2, b = new ArrayBuffer(44 + n), v = new DataView(b), w = (o, x) => [...x].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0))); w(0, 'RIFF'); v.setUint32(4, 36 + n, true); w(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, t.sr, true); v.setUint32(28, t.sr * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data'); v.setUint32(40, n, true); new Int16Array(b, 44).set(t.pcm); return b; };      // what is kept of a video or a very large file: its sound
// The same recording under another name, or saved again in another format: its loudness, tenth of a second by tenth, is the same.
const louds = t => t.loud ||= (h => Float32Array.from({ length: Math.floor(t.pcm.length / h) }, (_, i) => { let s = 0; for (let j = i * h, e = j + h; j < e; j += 3) s += Math.abs(t.pcm[j]); return s; }))(Math.round(t.sr / 10));
const alikeSound = (o, t) => { const A = louds(o), B = louds(t); let best = 0; for (let d = -2; d <= 2; d++) { let n = 0, a = 0, b = 0, aa = 0, bb = 0, ab = 0; for (let i = 2; i < Math.min(A.length, B.length) - 2; i++) { const x = A[i], y = B[i + d]; n++; a += x; b += y; aa += x * x; bb += y * y; ab += x * y; } best = Math.max(best, (n * ab - a * b) / Math.sqrt((n * aa - a * a) * (n * bb - b * b) + 1e-9)); } return best > .985; };
const samples = (t, a, n) => { const y = new Float32Array(n); for (let i = 0; i < n; i++) y[i] = (t.pcm[a + i] || 0) / 32767; return y; };
let held; const sound = t => { if (held?.t !== t) { held = null; const n = t.pcm.length, b = audio().createBuffer(1, n, t.sr); for (let i = 0; i < n; i += 1e5) b.copyToChannel(samples(t, i, Math.min(1e5, n - i)), 0, i); held = { t, b }; } return held.b; };      // in small pieces, so it takes no second copy
// An iPhone's silent switch mutes sound made by a page unless the page says it is playing music.
const session = type => { try { if (navigator.audioSession && !(mr && type === 'playback')) navigator.audioSession.type = type; } catch {} };
// The screen stays on while something plays or records: hands are on the guitar, and a dark phone stops both.
let lock, asked = false; async function awake() { const on = !!(src || S.wait || mr); if (!on) { lock?.release().catch(() => {}); lock = null; return; } if (lock || asked || !navigator.wakeLock) return; asked = true; try { const l = await navigator.wakeLock.request('screen'); lock = l; l.addEventListener('release', () => { if (lock === l) lock = null; }); } catch {} asked = false; if (!(src || S.wait || mr)) awake(); }
document.addEventListener('visibilitychange', () => { if (!document.hidden) awake(); });
// ---- kept between visits, in this browser only: your recordings, and places you said are meant
// Phones drop the store's connection when the page has been away, so it is opened again when that shows.
let box, full = false; const store = () => box ||= new Promise(r => { try { const q = indexedDB.open('take-two', 1); q.onupgradeneeded = () => { q.result.createObjectStore('takes', { autoIncrement: true }); q.result.createObjectStore('kv'); }; q.onsuccess = () => { q.result.onclose = () => box = null; r(q.result); }; q.onerror = () => r(null); } catch { r(null); } });
async function inBox(name, mode, fn, again) {
  const d = await store(); if (!d) return null; let x; try { x = d.transaction(name, mode); } catch { if (again) return null; box = null; return inBox(name, mode, fn, true); }
  return new Promise(r => { try { const q = fn(x.objectStore(name)); full = false; x.oncomplete = () => r(q.result); x.onerror = x.onabort = () => { full = (q.error || x.error)?.name === 'QuotaExceededError'; r(null); }; } catch (e) { full = e.name === 'QuotaExceededError'; r(null); } });
}
const saved = async () => await inBox('takes', 'readonly', s => s.getAllKeys()) || [], one = async id => ({ id, ...await inBox('takes', 'readonly', s => s.get(id)) });      // one recording at a time: all of them at once is too much for a phone
// A recording made here is written down every few seconds while it runs. If the page was closed in the middle, this finds it.
async function rescue() { const v = await inBox('kv', 'readonly', s => s.get('part')); if (!v || Date.now() - v.t < 15000) return; if (await inBox('takes', 'readwrite', s => s.add({ name: v.name + ', cut short', data: v.data })) != null) await inBox('kv', 'readwrite', s => s.delete('part')); }
const boot = rescue().then(saved).then(async L => { if (!await store()) $('kept').textContent = 'Your own recordings stay on this device. This browser doesn’t let the page keep them, so they’re gone when you close it.'; S.kept = L.length; return L; });
const own = () => S.demo ? [] : S.takes.filter(t => t.blob).map(t => ({ id: t.key, name: t.name, blob: t.blob }));     // takes that couldn't be kept: held until the page closes
async function mine() {
  stop(); forget(); S.want1 = null; const my = ++gen; S.takes.forEach(drop); S.takes = []; S.sum = null; S.sel = null; S.demo = false; draw(); lists(); const K = [...await saved(), ...(S.mem || [])]; if (my !== gen) return;
  S.busy++; for (const x of K) { const r = typeof x === 'object' ? x : await one(x); let d = null; try { d = r.data || await r.blob.arrayBuffer(); } catch {} if (my !== gen) break; await add(r.name, d, true, r); if (my !== gen) break; } if (!--S.busy) await update();
}
async function add(name, data, own = true, rec) {                 // rec: one that was kept before
  if (own && S.demo) { S.demo = false; gen++; S.takes.forEach(drop); S.takes = []; S.sum = null; S.sel = null; stop(); draw(); lists(); }
  const t = { id: ++uid, name, state: 'Opening', ready: false, key: rec?.id ?? 'x' + Math.random(), blob: rec ? (typeof rec.id === 'number' ? null : rec.blob) : new Blob([data]) }, fresh = own && !rec; S.takes.push(t); S.busy++; takes();
  try {
    if (!data) throw new Error(rec ? 'This kept recording can’t be read any more. Remove it and add the file again.' : 'This file couldn’t be opened. If it’s in the cloud, download it first, then add it again.');
    let buf; try { buf = await audio().decodeAudioData(data); } catch { throw new Error(await apple(t.blob) ? 'This is an Apple format (lossless, AIFF or CAF) that only Safari reads. Open this page in Safari, or save it as an mp3 or a compressed voice memo.' : 'This browser can’t read that file. A voice memo, mp3 or wav works.'); }
    if (buf.duration < 5) throw new Error('Too short to read: it needs at least 5 seconds.');
    if (buf.duration > 1200) throw new Error('Too long: up to 20 minutes works.');
    await pack(t, buf); const x = await mono(t, buf.numberOfChannels === 1 || buf.numberOfChannels === 2 && !upside(buf) ? buf : null); buf = null; let pk = 0; for (let i = 0; i < x.length; i += 7) pk = Math.max(pk, Math.abs(x[i]));
    if (pk < .003) throw new Error('This recording is silent, or close to it.');
    const m = await new Promise((a, b) => { if (!S.takes.includes(t)) throw new Error('gone'); waits.set(t.id, [a, b]); W.postMessage({ add: t.id, x: x.slice() }); });
    if (m.notes < 8) throw new Error('I can’t hear enough notes in this one.');
    const twin = own && S.takes.find(o => o !== t && o.ready && Math.abs(o.len - t.len) < .3 && alikeSound(o, t)); if (twin) throw new Error(`This is the same recording as “${twin.name.length > 40 ? twin.name.slice(0, 38) + '…' : twin.name}”, so it isn’t counted twice.`);
    t.dur = m.dur; t.ready = true; t.state = '';
    if (fresh) { S.want1 = null; const big = t.blob.size > t.pcm.length * 2.4, bytes = big ? wav(t) : await t.blob.arrayBuffer(), k = await inBox('takes', 'readwrite', s => s.add({ name, data: bytes })); if (k != null) { if (S.takes.includes(t)) { t.key = k; t.blob = null; } else inBox('takes', 'readwrite', s => s.delete(k)); } else if (await store()) t.state = full ? 'Not kept for next time: there’s no room in this browser.' : 'Not kept for next time: this browser didn’t save it.'; }
  } catch (e) { t.state = e.message; t.bad = true; if (e.message !== 'gone' && t.say) t.say.textContent = t.state; }
  S.busy--; takes(); if (!S.busy) await update();
}
async function update() {
  const L = live(), my = ++seq; $('note').textContent = '';
  if (!L.length) { stop(); S.sum = null; S.sel = null; draw(); lists(); return; }
  $('note').textContent = 'Lining up'; const { songs } = await ask({ songs: L.map(t => t.id) }); if (my !== seq) return;
  const G = S.groups = songs.map(g => g.map(i => L[i])), last = L[L.length - 1], pals = G.filter(g => g.length > 1), chosen = G.find(g => g.includes(S.want1)), mineG = chosen || pals.find(g => g.includes(last)) || pals[pals.length - 1];      // the song asked for, or the newest take's
  const U = !mineG ? L : chosen || mineG.includes(last) ? mineG : [...mineG, last];                                                    // a lone new take stays in the picture, said to be another song
  const { sum } = await ask({ sum: U.map(t => t.id) }); if (my !== seq) return;
  $('note').textContent = ''; stop(); S.sel = null; S.all = false; S.used = U; S.sum = sum; S.marks = sum.spots; sort(); S.cur = sum.ref; S.pos = sum.span[sum.ref][0]; draw(); lists();
}

// ---- places: song time (the reference take's clock) to a take's own clock
const toTake = (k, p) => { const m = S.sum.maps[k]; return m ? m[Math.max(0, Math.min(m.length - 1, Math.round(p / S.sum.step)))] : p; };
const toSong = (k, t) => { const m = S.sum.maps[k]; if (!m) return t; let b = 0, d = 1e9; for (let i = 0; i < m.length; i++) { const e = Math.abs(m[i] - t); if (e < d) { d = e; b = i; } } return b * S.sum.step; };

// Places you said are meant. Each answer remembers the moment in every take that was there, and what it covers:
// a hold up to about that long, or going back about that far. Something new at the same place still gets its mark.
S.meant = []; const big = e => e.len || e.back, isHold = e => e.kind !== 'restart';
const keep = fn => inBox('kv', 'readwrite', s => { const q = s.get('meant'); q.onsuccess = () => s.put(fn(q.result || []), 'meant'); return q; });      // read and write in one go, so two tabs don't undo each other
const placed = (m, s) => m.at.some(([key, t, hit]) => { const k = used().findIndex(x => x.key === key); return k >= 0 && !S.sum.odd.includes(k) && (s.items.some(e => e.take === k && (Math.abs(e.at - t) < 1.5 || Math.abs(e.end - t) < .8)) || !hit && Math.abs(toSong(k, t) - s.p) < 2); });
const covers = (m, e) => (isHold(e) ? Math.max(m.hold, m.back) : m.back) * 1.6 + .3 >= big(e);
function sort() {
  S.left = []; if (S.sum.different) return; const show = [];
  for (const s of S.marks) { const M = S.meant.filter(m => placed(m, s)), out = s.items.filter(e => M.some(m => covers(m, e))), on = s.items.filter(e => !out.includes(e)), part = items => ({ ...s, items, takes: [...new Set(items.map(e => e.take))].sort(), size: Math.max(...items.map(big)) }); if (on.length) show.push(part(on)); if (out.length) S.left.push({ ...part(out), M }); }
  const n = used().length - S.sum.odd.length, K = used().map((_, k) => k).filter(k => !S.sum.odd.includes(k)).pop();      // what the newest take still has comes first, then what older ones had, then what the newest plays straight through
  for (const s of show) s.rank = s.doubt ? 4 : s.shared ? 2 : n < 2 || s.takes.includes(K) ? 0 : since(s) ? 3 : 1;
  S.sum.spots = show.sort((a, b) => a.rank - b.rank || b.takes.length - a.takes.length || b.size - a.size);
}
const redo = () => { stop(); S.sel = null; sort(); draw(); lists(); };
function meant(s) {
  const top = h => Math.max(0, ...s.items.filter(e => isHold(e) === h).map(big)), m = { id: Math.random(), hold: top(true), back: top(false), at: used().map((t, k) => { if (S.sum.odd.includes(k)) return null; const e = s.items.find(x => x.take === k); return [t.key, e ? e.at : toTake(k, s.p), !!e]; }).filter(Boolean) };
  S.meant.push(m); const k = m.at.filter(a => typeof a[0] === 'number'); if (k.length) keep(v => [...v, { ...m, at: k }]); redo();
}
// Places you practised, so that the next take can answer for them. Same way of finding a place again as above.
S.done = [];
function practised(s, rate) {      // rate: the fastest so far. from: where a climbing loop started
  if (S.demo) return; const last = used()[used().length - 1].key, at = used().map((t, k) => { if (S.sum.odd.includes(k)) return null; const e = s.items.find(x => x.take === k); return [t.key, e ? e.at : toTake(k, s.p), !!e]; }).filter(Boolean);
  const same = S.done.find(m => m.last === last && placed(m, s)), had = s.items.filter(e => used()[e.take].key === last).map(e => [e.kind === 'restart', big(e)]), m = { id: same?.id || Math.random(), last, rate, from: S.from, at, had }; S.done = [...S.done.filter(x => x !== same), m].slice(-40);
  if (typeof last === 'number') inBox('kv', 'readwrite', o => { const q = o.get('done'); q.onsuccess = () => o.put([...(q.result || []).filter(x => x.id !== m.id), { ...m, at: at.filter(a => typeof a[0] === 'number') }].slice(-40), 'done'); return q; });
}
const songOf = m => { for (const [key, t] of m.at) { const k = used().findIndex(x => x.key === key); if (k >= 0 && !S.sum.odd.includes(k)) return toSong(k, t); } return null; };
const lastDone = s => S.sum && [...S.done].reverse().find(m => placed(m, s));
// what the newest take says about the places practised just before it
function answers() {
  const L = used(), k = L.length - 1; if (S.demo || k < 1 || S.sum.odd.includes(k)) return [];
  const M = S.done.filter(m => m.last !== L[k].key && L.some(t => t.key === m.last) && songOf(m) != null); if (!M.length) return []; const last = M[M.length - 1].last; if (L.findIndex(t => t.key === last) !== k - 1) return [];
  return M.filter(m => m.last === last).map(m => { const p = songOf(m), s = S.sum.spots.find(s => !s.shared && !s.doubt && placed(m, s)), e = s?.items.filter(e => e.take === k); const then = e?.length === 1 && m.had?.length === 1 && m.had[0][0] === (e[0].kind === 'restart') ? ` In the take before it was ${secs(m.had[0][1])}.` : '';
    return `You practised ${song(s ? s.p : p)} at ${Math.round(m.rate * 100)}%. ` + (e?.length ? `The new take ${e.map(what).join(', then ')} there.${then}` : S.sum.spots.some(s => s.doubt && placed(m, s) && s.takes.includes(k)) ? 'The new take may still have something there, but it’s one of the less sure ones.' : plays(k, p) ? 'Nothing is marked there in the new take.' : 'The new take doesn’t have that part.'); });
}
function back(s) { const gone = s.M.map(m => m.id); S.meant = S.meant.filter(m => !gone.includes(m.id)); keep(v => v.filter(m => !gone.includes(m.id))); redo(); }
// longest stretch of a take with nothing marked in it
function stretch(k) { const [a, b] = S.sum.span[k], c = [a, ...S.sum.spots.flatMap(s => s.shared || s.doubt ? [] : s.items.filter(e => e.take === k).map(e => e.at)).sort((x, y) => x - y), b]; let m = [a, a]; for (let i = 1; i < c.length; i++) if (c[i] - c[i - 1] > m[1] - m[0]) m = [c[i - 1], c[i]]; return m; }

// ---- words
const what = e => e.kind === 'restart' ? `goes back about ${secs(Math.max(.5, e.back))} and plays it again${e.maybe ? `, or take ${e.against + 1} leaves that out` : ''}` : e.kind === 'longer' ? `${e.busy ? 'slows down here, by' : 'waits'} ${secs(e.len)}${e.busy ? '' : ' longer'}${used().length - S.sum.odd.length === 2 ? (e.busy ? ' against take ' : ' than take ') + (used().findIndex((_, j) => j !== e.take && !S.sum.odd.includes(j)) + 1) : ''}` : e.kind === 'skip' ? `leaves out about ${secs(e.len)}` : `waits ${secs(e.len)} longer than usual`;
function spotText(s) {
  const n = used().length - (S.sum.odd?.length || 0), it = s.items;
  if (s.shared) return `Every take waits here, about ${secs(s.size)}. It may be how the song goes. If so, press “It’s on purpose”.`;
  if (n === 1) return `The music ${what(it[0])}.`;
  return s.takes.map(k => `Take ${k + 1} ${it.filter(e => e.take === k).map(what).join(', then ')}.`).join(' ');
}
const partial = k => { const c = S.sum?.cover?.[k], r = S.sum?.span[S.sum.ref]; return !!c && k !== S.sum.ref && (c[0] > r[0] || c[1] < r[1]) && c; };      // where in the song a take of only part of it is
const plays = (k, p) => { const c = partial(k); if (c && (p < c[0] - .5 || p > c[1] + .5)) return false; const [a, b] = S.sum.span[k], t = toTake(k, p); return t > a - .5 && t < b + .5 && toTake(k, p + 2) - toTake(k, p - 2) > 1; };      // does take k have this part of the song at all?
// how many of the newest takes in a row play this place with nothing marked there
function since(s) { let c = 0; for (let k = used().length - 1; k >= 0; k--) { if (s.takes.includes(k)) break; if (!S.sum.odd.includes(k) && plays(k, s.p)) c++; } return c; }
function often(s) {
  const L = used().map((_, k) => k).filter(k => !S.sum.odd.includes(k) && (s.takes.includes(k) || plays(k, s.p))), n = L.length; if (n < 3) return '';
  if (s.shared) return 'in every take'; if (s.takes.length === 1) return s.takes[0] === L[n - 1] ? 'new in the last take' : `only in take ${s.takes[0] + 1}`;
  const c = since(s); return `in ${s.takes.length} of ${n} takes` + (c ? c === 1 ? ', not in the last one' : `, not in the last ${c}` : '');
}
const song = p => clock(p - S.sum.span[S.sum.ref][0]);

// ---- the picture: each take is a string, lined up by the music
let head, X = p => p;
function draw() {
  const N = $('neck'), sum = S.sum, L = used(), w = N.clientWidth || 800, f = document.activeElement?.dataset?.k; N.textContent = ''; if (!sum || !L.length) { head = null; show(); $('say').textContent = S.takes.length ? (S.takes.every(t => t.bad) ? 'Nothing I can read yet. The reason is next to each file, under Takes.' : 'Listening to your recordings.') : 'Add one recording to see where it holds. Add two or more to compare them.'; return; }
  const em = Math.max(1, Math.min(2, parseFloat(getComputedStyle(document.documentElement).fontSize) / 16)), gap = (L.length > 6 ? 40 : 62) * (1 + (em - 1) * .5), top = 30, h = top + L.length * gap + 26 * em, [a, b] = sum.span[sum.ref], svg = el('svg', { viewBox: `0 0 ${w} ${h}`, height: h, role: 'group', 'aria-label': 'Takes lined up by the music' });
  X = p => 2 + (p - a) / (b - a) * (w - 4);
  for (let t = 0, st = (b - a) / w < .12 ? 10 : 30; t <= b - a; t += (b - a) > 150 ? 60 : st) { svg.append(el('line', { x1: X(a + t), x2: X(a + t), y1: top - 8, y2: h - 20 * em, stroke: 'var(--line)', 'stroke-opacity': .45 })); if (X(a + t) < w - 34) { const q = el('text', { x: X(a + t) + 4, y: h - 6, fill: 'var(--on)', 'font-size': 13 * em }); q.textContent = clock(t); svg.append(q); } }
  L.forEach((t, k) => {
    const y = top + gap * (k + .62), g = el('g', { class: 'lane' }), lab = el('text', { x: 10, y: y - 19 }), odd = sum.odd?.includes(k);
    lab.textContent = `${k + 1}  ${t.name.length > 34 ? t.name.slice(0, 32) + '…' : t.name}${odd ? ' (sounds like another song)' : ''}`;
    // a string swings where that take spends extra time
    const ev = sum.spots.flatMap(s => s.shared || s.doubt ? [] : s.items.filter(e => e.take === k && e.kind !== 'skip').map(e => [s.p, Math.min(4, e.len || e.back)]));
    const cv = !odd && partial(k), x0 = cv ? Math.max(0, X(cv[0])) : 0, x1 = cv ? Math.min(w, X(cv[1])) : w; let d = ''; for (let x = x0; x <= x1; x += 2) { const p = a + (x - 2) / (w - 4) * (b - a); let am = 0; for (const [q, z] of ev) { const u = Math.abs(X(q) - x) / (12 + 7 * z); if (u < 1) am += (5 + 2.6 * z) * Math.cos(u * Math.PI / 2) ** 2; } d += (d ? 'L' : 'M') + x.toFixed(1) + ' ' + (y + Math.min(15, am) * Math.sin(x * .55)).toFixed(1); }
    g.append(el('rect', { x: 0, y: y - 18, width: w, height: 36, fill: 'transparent' }), el('path', { d, fill: 'none', stroke: odd ? 'var(--line)' : 'var(--on)', 'stroke-width': 3.4 - Math.min(2, k * .45), 'stroke-dasharray': odd ? '3 6' : 'none', 'stroke-linejoin': 'round' }), lab);
    g.addEventListener('click', e => { if (odd) return; const p = a + (e.clientX - N.getBoundingClientRect().left - 2) / (w - 4) * (b - a); if (cv && (p < cv[0] - 1 || p > cv[1] + 1)) return; S.sel = null; S.cur = k; S.pos = Math.max(0, toTake(k, p)); play(); });
    svg.append(g);
  });
  sum.spots.forEach((s, i) => s.items.forEach(e => {
    const y = top + gap * (e.take + .62), g = el('g', { class: 'dot', tabindex: 0, role: 'button', 'aria-label': `${song(s.p)}, take ${e.take + 1} ${what(e)}`, 'data-s': i, 'data-k': e.take + '@' + e.at });
    g.append(el('circle', { cx: X(s.p), cy: y, r: 22, fill: 'transparent' }), el('circle', { class: 'r', cx: X(s.p), cy: y, r: s.takes.length > 1 ? 9 : 6.5, fill: s.takes.length > 1 ? 'var(--mark)' : 'var(--wine)', stroke: 'var(--mark)', 'stroke-width': s.doubt ? 1.5 : 2.5, 'stroke-dasharray': s.doubt ? '2 4' : 'none' }));
    const go = v => { v.stopPropagation(); pick(i, e.take); }; g.addEventListener('click', go); g.addEventListener('keydown', v => { if (v.key === 'Enter' || v.key === ' ') { v.preventDefault(); go(v); } }); svg.append(g);
  }));
  head = el('line', { y1: top - 8, y2: h - 20 * em, stroke: 'var(--mark)', 'stroke-width': 2.5, 'pointer-events': 'none' }); svg.append(head); N.append(svg); if (f) [...N.querySelectorAll('.dot')].find(d => d.dataset.k === f)?.focus({ preventScroll: true }); place(); show();
}
const place = () => { if (head && S.sum) { const p = toSong(S.cur, S.pos), x = X(p), k = $('seek'), [a, b] = S.sum.span[S.sum.ref]; head.setAttribute('x1', x); head.setAttribute('x2', x); if (document.activeElement !== k || src) { k.max = b - a; k.value = p - a; } k.setAttribute('aria-valuetext', song(p) + ' into the song, take ' + (S.cur + 1)); } };

function pick(i, k, sound = true) {
  const s = S.sum.spots[i], e = s.items.find(x => x.take === k) || s.items[0]; S.sel = i; S.after = false; S.cur = e.take; stop(); const d = lastDone(s); if (d) setRate(d.from || Math.round(d.rate * 100)); else unclimb(); S.pos = Math.max(0, e.at - (e.kind === 'restart' ? 2.5 : 2)); if (sound) play(); show();
}
function show() {
  const s = S.sel != null && S.sum ? S.sum.spots[S.sel] : null, L = used(), say = $('say'); for (const i of ['play', 'seekbox', 'key']) $(i).hidden = !S.sum; $('key').hidden ||= L.length < 3; $('less').hidden = !S.sum?.spots.some(s => s.doubt); if (!S.sum) { for (const i of ['swap', 'loop', 'ratebox', 'climbbox', 'meant']) $(i).hidden = true; return; }
  say.textContent = ''; if (s) say.append(mk('b', { textContent: `${song(s.p)} into the song. ` }), spotText(s)); else say.textContent = S.sum.different ? 'These sound like different songs, so there’s nothing to compare.' : L.length > 1 ? 'Tap a string to listen from there. Tap a mark to hear that place.' : 'Tap the string to listen from there.';
  if (s) say.append(S.wait ? ' Getting the loop ready.' : S.loop ? (s.takes.includes(S.cur) ? ` Looping take ${S.cur + 1}.` : ` Looping take ${S.cur + 1}, which runs straight through here.`) : src ? ` Playing take ${S.cur + 1}.` : '');
  if (S.after && s && !S.loop && !S.wait && !src) say.append(' Now play the whole song once at full speed, then record a new take. It will say what changed here.');
  $('swap').hidden = L.length - (S.sum.odd?.length || 0) < 2 || !s && !src && !S.moved1; $('loop').hidden = $('meant').hidden = !s; $('ratebox').hidden = $('climbbox').hidden = !s; $('loop').setAttribute('aria-pressed', !!(S.loop || S.wait)); $('loop').textContent = S.loop || S.wait ? 'Stop practising' : 'Practise this spot';
  $('play').textContent = src || S.wait ? 'Stop' : 'Play'; document.querySelectorAll('#spots button.s').forEach((b, i) => b.setAttribute('aria-current', i === S.sel)); place();
}

// ---- sound
function stop() { if (src) { src.onended = null; try { src.stop(); } catch {} src = null; } S.loop = false; S.wait = false; S.want = null; turn++; setTimeout(awake); }
function start(buf, off, dur, loop) {
  if (src) { src.onended = null; src.stop(); } session('playback'); const c = audio(); c.resume(); src = c.createBufferSource(); src.buffer = buf; src.loop = !!loop; src.connect(c.destination); src.start(0, off); t0 = c.currentTime - off;
  const me = src; src.onended = () => { if (src === me) { src = null; awake(); show(); } }; awake(); tick(me);
}
function play() { const t = T(S.cur); if (!t) return; stop(); start(sound(t), Math.min(S.pos, t.len - .1)); show(); }
function tick(me) { if (!me || src !== me) return; const n = audio().currentTime - t0; S.pos = S.loop ? S.loop0 + Math.min(S.loopLen, n % src.buffer.duration) * S.loopRate : n; place(); requestAnimationFrame(() => tick(me)); }
// a loop that climbed starts again from where it started, not from full speed
const setRate = v => { $('rate').value = v; $('rate').oninput(); }, unclimb = () => { if (S.from) setRate(S.from); S.from = null; };
async function practise(own, again) {                   // own: loop this take; otherwise one that runs straight through here. again: the next time round, a little faster
  const s = S.sum?.spots[S.sel]; if (!s) return; const was = !again && own != null && own === S.want ? S.pos : null; if (again) setRate(+$('rate').value + 5);
  else if (!$('climb').checked) S.from = null; else { if (own == null && $('rate').value > 95) setRate(75); if (!(own != null && S.from && Math.abs(S.loopRate * 100 - $('rate').value) < 1)) S.from = +$('rate').value; }
  stop(); session('playback'); audio().resume(); const my = turn; S.wait = true; if (!again) show(); let k = own ?? S.sum.maps.findIndex((m, j) => !s.takes.includes(j) && !S.sum.odd?.includes(j) && plays(j, s.p)); if (k < 0) k = S.cur; S.want = k;
  const tk = T(k), c = toTake(k, s.p), e = s.items.find(x => x.take === k), a = Math.max(0, (e ? e.at : c) - 3), b = Math.min(tk.len, (e ? e.end + (e.back || 0) : c) + 3), rate = +$('rate').value / 100;
  const sr = tk.sr, x = samples(tk, Math.round(a * sr), Math.round((b - a) * sr));
  const { y } = await ask({ slow: x, sr, rate }, [x.buffer]); if (my !== turn) return; S.wait = false; const f = Math.round(.015 * sr); for (let i = 0; i < f; i++) { y[i] *= i / f; y[y.length - 1 - i] *= i / f; }
  const o = audio().createBuffer(1, y.length + Math.round(1.5 * sr), sr); o.copyToChannel(y, 0); S.cur = k; S.loop = true; S.loop0 = a; S.loopRate = rate; S.loopLen = y.length / sr; practised(s, rate); start(o, was == null ? 0 : Math.max(0, Math.min(o.duration - .01, (was - a) / rate)), 0, !($('climb').checked && rate < 1)); show();
  if (!src.loop) src.onended = () => practise(k, true);
}

// ---- lists
function lists() {
  takes(); const U = $('spots'), sum = S.sum; U.textContent = ''; const lead = $('lead'); lead.textContent = ''; $('sample').hidden = $('eg').hidden = !S.demo; $('demo').hidden = S.demo && !S.kept; $('demo').textContent = S.demo ? 'My takes' : 'Show the example'; if (!sum) return;
  if (sum.different) { lead.textContent = 'These recordings don’t sound like the same song, so there’s nothing to line up.' + (Math.min(...used().map(t => t.dur)) < .75 * Math.max(...used().map(t => t.dur)) ? ' If the short one is part of the same song, a part of 30 seconds or more is easier to place.' : ''); return; }
  const n = used().length, k = n - 1, c = sum.odd.includes(k) ? null : stretch(k), full = c && c[1] - c[0] > (sum.span[k][1] - sum.span[k][0]) * .97;
  const s1 = sum.spots[0], ans = answers(); $('ans').textContent = ''; for (const a of ans) $('ans').append(mk('p', { textContent: a }));
  if (s1 && s1.rank < 2) lead.append(`Start with ${song(s1.p)}. `); else if (c && n > 1) lead.append(sum.spots.some(s => s.shared) && !sum.spots.some(s => s.doubt && s.takes.includes(k)) ? `Take ${k + 1}${sum.odd.length ? '' : ', the newest,'} has nothing that the other${n - sum.odd.length > 2 ? 's don’t' : ' doesn’t'} have too. ` : `Nothing ${S.left?.length ? 'else ' : ''}marked${sum.spots.some(s => s.doubt && s.takes.includes(k)) ? ' for sure' : ''} in take ${k + 1}${sum.odd.length ? '' : ', the newest'}. `);
  if (c && !full && c[1] - c[0] > 8 && s1?.rank < 2 && toSong(k, c[1]) > toSong(k, c[0]) + 5) lead.append(`The longest run in take ${k + 1} with nothing marked is ${song(toSong(k, c[0]))} to ${song(toSong(k, c[1]))}.`);
  if (n === 1) lead.append(' One take only shows where the music waits. Add a second to see where you went back or took longer.');
  const more = sum.spots.length > 5 && !S.all; let rank = 0; sum.spots.slice(0, more ? 5 : 99).forEach((s, i) => { const o = often(s); if (s.rank > 1 && s.rank !== rank) U.append(mk('li', { className: 'h' }, mk('b', { textContent: s.rank === 2 ? 'Every take waits here' : s.rank === 4 ? n - sum.odd.length === 2 ? 'Less sure: a short wait can just be how you played it' : 'Less sure: only some takes show it' : 'Not marked in your last take' }))); rank = s.rank; U.append(mk('li', {}, mk('button', { className: 's', onclick: () => { pick(i, s.takes[s.takes.length - 1]); if ($('say').getBoundingClientRect().top < 0) $('board').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); } }, mk('b', { textContent: clock(s.p - sum.span[sum.ref][0]) + (o ? ', ' + o : '') }), mk('br'), spotText(s)))); });
  if (more) U.append(mk('li', {}, mk('button', { className: 'q', textContent: `Show ${sum.spots.length - 5} more`, onclick: () => { S.all = true; lists(); } })));
  if (S.left?.length) { U.append(mk('li', {}, mk('b', { textContent: 'Left out, because it’s on purpose' }))); for (const s of S.left) U.append(mk('li', { className: 'left' }, mk('span', { className: 'n' }, mk('b', { textContent: song(s.p) + ' ' }), spotText(s)), mk('button', { className: 'q', textContent: 'Put back', ariaLabel: 'Put back ' + song(s.p), onclick: () => { back(s); $('spotsh').focus(); } }))); }
}
const pitched = i => { const r = i >= 0 && S.sum?.pitch?.[i], l = i >= 0 && S.sum?.loose?.[i] ? 'Only roughly like the other' + (used().length > 2 ? 's' : ' one') + ', maybe from singing or different strumming. About half of its marks may be wrong. ' : ''; const c = i >= 0 && partial(i); return (c ? `Only part of the song: ${song(c[0])} to ${song(c[1])}. ` : '') + l + (r ? `About ${Math.abs(r)} semitone${Math.abs(r) > 1 ? 's' : ''} ${r > 0 ? 'higher' : 'lower'} than take ${S.sum.ref + 1}. Lined up all the same.` : ''); };
const other = t => !!t.ready && S.sum && !S.busy && (!used().includes(t) || S.sum.odd.includes(used().indexOf(t)));
function takes() {
  const U = $('takes'); U.textContent = ''; const L = used();
  for (const t of [...S.takes].sort((a, b) => other(a) - other(b))) { const i = L.indexOf(t); U.append(mk('li', { className: other(t) ? 'o' : '' }, mk('span', { className: 'n' }, mk('b', { textContent: (i >= 0 ? i + 1 + '  ' : '') + t.name }), t.say = mk('div', { className: 'small', textContent: t.state || (other(t) ? 'Sounds like another song.' : pitched(i)) })), mk('span', { textContent: t.dur ? clock(t.dur) : '' }), other(t) && !S.sum.different && S.groups.some(g => g[0] === t) ? mk('button', { className: 'q', textContent: 'Show this song', ariaLabel: 'Show the song of ' + t.name, onclick: () => { S.want1 = t; update().then(() => $('spotsh').focus()); } }) : '', mk('button', { className: 'q', textContent: 'Remove', ariaLabel: 'Remove ' + t.name, onclick: async () => { const at = S.takes.indexOf(t); if (at < 0) return; S.takes = S.takes.filter(x => x !== t); forget(); if (t.ready && !S.demo) S.gone = { t, at }; else drop(t); if (S.want1 === t) S.want1 = null; if (typeof t.key === 'number') { const g = S.gone; inBox('takes', 'readwrite', s => { const q = s.get(t.key); q.onsuccess = () => { if (g) g.rec = q.result; s.delete(t.key); }; return q; }); } if (used().includes(t)) { stop(); S.sum = null; S.sel = null; draw(); lists(); } else takes(); if (!S.busy) update(); (S.gone ? $('undo') : $('add')).focus(); } }))); }
  $('undobox').hidden = !S.gone; if (S.gone) $('undosay').textContent = `Removed ${S.gone.t.name.length > 40 ? S.gone.t.name.slice(0, 38) + '…' : S.gone.t.name}. `;
}
const forget = () => { if (S.gone) { drop(S.gone.t); S.gone = null; } };
$('undo').onclick = async () => { const g = S.gone; if (!g) return; S.gone = null; S.takes.splice(g.at, 0, g.t); if (g.rec) inBox('takes', 'readwrite', s => s.put(g.rec, g.t.key)); takes(); if (!S.busy) await update(); $('add').focus(); };

$('add').onchange = async e => { const f = [...e.target.files].sort((a, b) => a.lastModified - b.lastModified); e.target.value = ''; if (!f.length) return; S.busy++; await boot; if (S.demo && S.kept) await mine(); for (const x of f) await add(x.name.replace(/\.\w+$/, ''), await x.arrayBuffer().catch(() => null)); if (!--S.busy) update(); };
// ---- recording in the page, where the viewer allows it
let mr, asking;
if (navigator.mediaDevices?.getUserMedia && window.MediaRecorder) $('rec').hidden = false;
$('rec').onclick = async () => {
  if (mr) { mr.stop(); return; } if (asking) return; asking = true; stop(); show(); session('play-and-record'); let st, tm;
  const off = () => { clearInterval(tm); st?.getTracks().forEach(t => t.stop()); mr = null; asking = false; session('playback'); awake(); $('rec').textContent = 'Record a take'; $('rec').removeAttribute('aria-pressed'); };
  try {
    st = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }); const bits = [], from = Date.now(), name = () => 'Recording ' + (S.demo ? (S.kept || 0) + 1 : S.takes.length + 1); let wrote = from, cut = '', busy = null; mr = new MediaRecorder(st);
    mr.ondataavailable = e => { bits.push(e.data); if (mr && Date.now() - wrote > 5000) { wrote = Date.now(); busy = new Blob(bits).arrayBuffer().then(data => inBox('kv', 'readwrite', s => s.put({ t: Date.now(), name: name(), data }, 'part'))); } };
    mr.onstop = async () => {      // kept first, listened to after: this is the only copy there is
      off(); S.busy++; await busy; if (S.demo && S.kept) await mine(); const data = await new Blob(bits).arrayBuffer(), nm = name(); let k = null; if (bits.length) k = await inBox('takes', 'readwrite', s => s.add({ name: nm, data })); inBox('kv', 'readwrite', s => s.delete('part'));
      S.want1 = null; await add(nm, data, true, k != null ? { id: k } : undefined); if (!--S.busy) await update(); if (cut) $('note').textContent = cut;
    };
    for (const t of st.getAudioTracks()) t.onmute = t.onended = () => { if (mr?.state === 'recording') { cut = 'The recording stopped when the phone took the microphone away. What there was is kept.'; mr.stop(); } };
    mr.start(1000); tm = setInterval(() => { $('rec').textContent = 'Stop recording, ' + clock((Date.now() - from) / 1000); }, 500); $('rec').textContent = 'Stop recording'; $('rec').setAttribute('aria-pressed', true); asking = false; awake();
  } catch { off(); $('note').textContent = 'The microphone isn’t available here. Record with your phone’s voice memo app and add the file.'; }
};
$('play').onclick = () => { if (src || S.wait) { S.after ||= S.want != null; unclimb(); stop(); show(); } else play(); };
$('swap').onclick = () => {                               // from a mark: the same mark; after listening on: the music playing now
  if (!S.sum) return; const p = toSong(S.cur, S.pos), n = used().length, s = S.sel != null ? S.sum.spots[S.sel] : null, at = s && Math.abs(p - s.p) < 5; let k = S.want ?? S.cur; const k0 = k, q = s && (at || S.want != null) ? s.p : p; do k = (k + 1) % n; while (k !== k0 && (S.sum.odd?.includes(k) || !(s && s.takes.includes(k)) && !plays(k, q))); if (k === k0) { $('note').textContent = 'No other take has this part.'; return; }
  if (S.want != null) { practise(k); return; }
  const e = at && s.items.find(x => x.take === k); S.cur = k; if (s && !at) S.sel = null; S.pos = Math.max(0, e ? e.at - 2 : at ? toTake(k, s.p) - 2 : toTake(k, p)); play();
};
$('seek').oninput = () => { if (!S.sum) return; S.sel = null; S.moved1 = true; S.pos = Math.max(0, toTake(S.cur, +$('seek').value + S.sum.span[S.sum.ref][0])); src ? play() : (place(), show()); };
$('loop').onclick = () => { if (S.want != null) { S.after = true; unclimb(); stop(); show(); } else practise(); };
$('rate').oninput = () => { $('rateout').textContent = $('rate').value + '%'; $('rate').setAttribute('aria-valuetext', $('rate').value + ' percent'); }; $('climb').onchange = () => { if ($('climb').checked && $('rate').value > 95) setRate(75); if (S.want != null) practise(S.want); }; $('rate').onchange = () => { if (S.want != null) practise(S.want); };
async function example() { forget(); S.want1 = null; S.mem = S.demo ? S.mem : own(); stop(); const my = ++gen; S.takes.forEach(drop); S.sum = null; draw(); S.takes = []; S.demo = true; S.kept = (await saved()).length + (S.mem?.length || 0); if (my !== gen) return; lists(); await Promise.all([1, 2, 3, 4].map(async (i) => { const d = await (await fetch(`take${i}.mp3`)).arrayBuffer(); return [i, d]; })).then(async L => { if (my !== gen) return; S.busy++; await Promise.all(L.map(([i, d]) => add(['Monday', 'Tuesday', 'Thursday', 'Sunday'][i - 1], d, false, { id: 'demo' + i }))); if (!--S.busy) await update(); }); }
$('demo').onclick = () => S.demo ? mine() : example();
$('meant').onclick = () => { const s = S.sum?.spots[S.sel]; if (s) { meant(s); $('say').textContent = `${song(s.p)} is left out from now on. You can put it back under Places to look at.`; $('spotsh').focus({ preventScroll: true }); } };
let rw = 0; new ResizeObserver(() => { const w = $('neck').clientWidth; if (w !== rw) { rw = w; draw(); } }).observe($('neck'));
window.TTpage = S; window.TToften = often; window.TTwhat = what; window.TTtest = { practised, answers, songOf, toTake }; (async () => { S.meant = await inBox('kv', 'readonly', s => s.get('meant')) || []; S.done = await inBox('kv', 'readonly', s => s.get('done')) || []; const L = await boot; if (gen || S.takes.length || S.busy) return; L.length ? await mine() : await example(); })().catch(() => { $('note').textContent = 'The example didn’t load. You can still add recordings.'; });
}
