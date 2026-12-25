// Steps -> beats that can be drawn and run. A beat holds everything that happens together.
import { START, HOOP, dist } from './court.js';
export function clean(steps) { // keep only what the board can run (a model's answer is data, not trusted)
  const pl = (x) => typeof x === 'string' && Object.hasOwn(START, x), xy = (x) => Array.isArray(x) && x.length === 2 && x.every(Number.isFinite), clamp = ([x, y]) => [Math.min(50, Math.max(0, x)), Math.min(47, Math.max(0, y))];
  return (Array.isArray(steps) ? steps : []).slice(0, 20).map((s) => { if (!s || !['move', 'dribble', 'pass', 'handoff', 'screen', 'shoot', 'mark'].includes(s.act)) return null; const o = { act: s.act }; if (pl(s.who)) o.who = s.who; if (['pass', 'handoff'].includes(s.act)) { if (!pl(s.to)) return null; o.to = s.to; } else if (xy(s.to)) o.to = clamp(s.to); if (pl(s.for)) o.for = s.for; if (s.with_prev === true) o.with_prev = true; if (s.act !== 'mark' && !o.who) return null; if (['move', 'dribble'].includes(s.act) && !o.to) return null; return o; }).filter(Boolean);
}
export function build(steps, ball = 'O1') {
  const pos = structuredClone(START), beats = []; let holder = ball;
  for (const s of steps) {
    const prev = beats.at(-1), join = s.with_prev && prev, b = join ? prev : { from: structuredClone(pos), holder, items: [] };
    const it = { act: s.act, who: s.who, a: s.who ? [...(join && s.act !== 'pass' ? prev.from[s.who] : pos[s.who])] : null };
    if (s.act === 'move' || s.act === 'dribble' || s.act === 'screen') { it.b = s.to ?? (s.for ? beside(pos[s.who], pos[s.for]) : it.a); if (s.for) it.for = s.for; pos[s.who] = [...it.b]; }
    else if (s.act === 'pass' || s.act === 'handoff') { it.to = s.to; if (s.act === 'handoff' && dist(pos[s.who], pos[s.to]) > 4) { const m = beside(pos[s.to], pos[s.who]); it.meet = m; it.from2 = [...pos[s.to]]; pos[s.to] = m; } it.b = [...pos[s.to]]; holder = s.to; }
    else if (s.act === 'shoot') { if (s.to) { it.a0 = it.a; pos[s.who] = [...s.to]; it.a = [...s.to]; } it.b = HOOP; }
    else it.b = s.to ?? (s.who ? pos[s.who] : HOOP);
    b.items.push(it); b.dur = Math.max(b.dur ?? 0, dur(it)); b.to = structuredClone(pos); b.after = holder; if (!join) beats.push(b);
  }
  return beats;
}
const beside = (p, q) => { const d = dist(p, q) || 1, k = Math.max(0, (d - 2.6) / d); return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k]; };
const dur = (it) => (it.act === 'mark' ? 0.9 : it.act === 'pass' ? 0.45 + dist(it.a, it.b) / 60 : it.act === 'shoot' ? 0.9 : 0.4 + dist(it.meet ? it.from2 : it.a, it.b) / 20);
/** Where everyone and the ball are at time t (seconds). */
export function at(beats, t) {
  if (!beats.length) return { pos: structuredClone(START), ball: null, done: true };
  let k = 0; while (k < beats.length - 1 && t > beats[k].dur) t -= beats[k++].dur + 0.12;
  const b = beats[k], u = Math.min(1, Math.max(0, t / b.dur)), e = u * u * (3 - 2 * u), pos = {}; for (const id in b.from) pos[id] = b.from[id].map((v, i) => v + (b.to[id][i] - v) * e);
  let ball = [...pos[b.holder]]; for (const it of b.items) { if (it.act === 'pass') { const p = b.from[it.who]; ball = [0, 1].map((i) => p[i] + (pos[it.to][i] - p[i]) * e); } if (it.act === 'handoff') ball = u > 0.92 ? [...pos[it.to]] : [...pos[it.who]]; if (it.act === 'shoot') ball = [0, 1].map((i) => pos[it.who][i] + (HOOP[i] - pos[it.who][i]) * e); }
  return { pos, ball, beat: k, done: k === beats.length - 1 && u >= 1, marks: b.items.filter((i) => i.act === 'mark').map((i) => i.b), air: b.items.some((i) => i.act === 'shoot' || i.act === 'pass') ? Math.sin(Math.PI * u) : 0 };
}
export const total = (beats) => beats.reduce((a, b) => a + b.dur + 0.12, 0);
export function say(steps) { const nm = (p) => (p[0] === 'X' ? `X${p[1]}` : p[1]), pl = (p) => { const named = [['the rim', [25, 6]], ['the left corner', [3, 3]], ['the right corner', [47, 3]], ['the left wing', [7, 24]], ['the right wing', [43, 24]], ['the left elbow', [17, 19]], ['the right elbow', [33, 19]], ['the left block', [18, 7]], ['the right block', [32, 7]], ['the top', [25, 30]]].map(([n, q]) => [n, dist(p, q)]).sort((a, b) => a[1] - b[1])[0]; return named[1] < 3.5 ? named[0] : p[0] < 18 ? 'the left side' : p[0] > 32 ? 'the right side' : p[1] < 19 ? 'the paint' : 'the space out front'; };
  return steps.map((s) => ({ move: () => `${nm(s.who)} cuts to ${pl(s.to)}`, dribble: () => `${nm(s.who)} drives to ${pl(s.to)}`, pass: () => `${nm(s.who)} passes to ${nm(s.to)}`, handoff: () => `${nm(s.who)} hands off to ${nm(s.to)}`, screen: () => `${nm(s.who)} screens${s.for ? ` for ${nm(s.for)}` : ''}${s.to ? ` at ${pl(s.to)}` : ''}`, shoot: () => `${nm(s.who)} shoots`, mark: () => `mark ${s.who ? nm(s.who) : pl(s.to)}` })[s.act]()); }
