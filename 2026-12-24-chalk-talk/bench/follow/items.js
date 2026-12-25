// Follow-up turns (bench/follow/follow.jsonl, by a separate Claude): two ways to write them for a model. now = where the play left everyone,
// stale = what you get if the app keeps describing touches by the starting positions. Finger noise 0.6 ft, one stray in twelve.
import fs from 'node:fs'; import { rng } from '../gen.js'; import { START } from '../../lib/court.js'; import { build } from '../../lib/play.js'; import { followText, turnText } from '../../lib/prompt.js';
const D = fs.readFileSync(new URL('./follow.jsonl', import.meta.url), 'utf8').trim().split('\n').map(JSON.parse), r = rng(424242), n = () => Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(6.2832 * r()); let moved = 0;
const out = { now: [], stale: [] };
for (const d of D) { const last = build(d.base, d.ball).at(-1), pos = last.to; if (d.touches.some((t) => typeof t === 'string' && Math.hypot(pos[t][0] - START[t][0], pos[t][1] - START[t][1]) > 3)) moved++;
  const T = d.touches.map((t, i) => { const p = typeof t === 'string' ? pos[t] : t; return { type: 'tap', t: i, xy: [p[0] + .6 * n(), p[1] + .6 * n()] }; }), w = d.words.split(' ');
  const A = followText(d.base, w, T, pos, last.after), B = A.replace(/After it the players stand.*\n/, '').replace(/touches in order: .*/, turnText([], null, T).trim());
  out.now.push(`${d.id} Ball starts with ${d.ball}.\n${A}`); out.stale.push(`${d.id} Ball starts with ${d.ball}.\n${B}`); }
for (const k in out) fs.writeFileSync(new URL(`./${k}.txt`, import.meta.url), out[k].join('\n\n') + '\n'); console.log(D.length, 'items; a touched player had moved in', moved);
