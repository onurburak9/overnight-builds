// 40 turns where only the order of the touches settles the play: two of the same kind of touch, spots and players drawn at random so
// no basketball sense helps. Written from templates (not by a blind author), so this tests order and nothing else.
import fs from 'node:fs'; import { rng } from '../gen.js'; import { START, dist } from '../../lib/court.js'; import { touchText } from '../../lib/prompt.js';
const r = rng(20261225), pick = (a) => a[Math.floor(r() * a.length)], O = ['O1', 'O2', 'O3', 'O4', 'O5'], norm = () => Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(6.2832 * r());
const spots = (n) => { const s = []; while (s.length < n) { const p = [4 + Math.floor(42 * r()), 4 + Math.floor(36 * r())]; if (s.every((q) => dist(p, q) > 7) && Object.values(START).every((q) => dist(p, q) > 4.5)) s.push(p); } return s; };
const men = (n, not) => { const m = O.filter((o) => o !== not), out = []; while (out.length < n) out.push(m.splice(Math.floor(r() * m.length), 1)[0]); return out; };
const mv = (who, to, w) => ({ act: 'move', who, to, ...(w ? { with_prev: true } : {}) });
const K = [
  (b) => { const [a, c] = men(2, b); return ['he screens for him', [a, c], [{ act: 'screen', who: a, for: c }]]; },
  (b) => { const [a] = men(1, b), [p, q] = spots(2); return ['he goes here then there', [a, p, q], [mv(a, p), mv(a, q)]]; },
  (b) => { const [a, c] = men(2, b), [p, q] = spots(2); return ['he goes here and he goes there', [a, p, c, q], [mv(a, p), mv(c, q)]]; },
  (b) => { const [a, c] = men(2, b), [p] = spots(1); return ['he sets a screen for him right here', [a, c, p], [{ act: 'screen', who: a, for: c, to: p }]]; },
  (b) => { const [a] = men(1, b), [p, q] = spots(2); return ['he goes here no sorry here', [a, p, q], [mv(a, q)]]; },
  (b) => { const [a, c] = men(2, b), [p, q] = spots(2); return ['him to here and him to here then he comes back to there', [a, p, c, q, c, spots(1)[0]], null]; },
  (b) => { const [a, c, d] = men(3, b); return ['he screens for him then he screens for him', [a, c, d, a], [{ act: 'screen', who: a, for: c }, { act: 'screen', who: d, for: a }]]; },
  (b) => { const [a, c] = men(2, b), [p, q, s] = spots(3); return ['he goes here then he goes here then he goes here', [a, p, c, q, a, s], [mv(a, p), mv(c, q), mv(a, s)]]; }];
const D = [], T = [], order = [], shuf = [];
for (let i = 0; i < 40; i++) { const ball = pick(O); let [text, t, ans] = K[i % 8](ball); if (!ans) ans = [mv(t[0], t[1]), mv(t[2], t[3]), mv(t[4], t[5])]; const id = 'o' + String(i + 1).padStart(2, '0');
  const at = t.map((x, k) => { const p = typeof x === 'string' ? START[x] : x; return { type: 'tap', t: k, xy: [p[0] + .6 * norm(), p[1] + .6 * norm()] }; });
  D.push({ id, ball, words: text.split(' '), answer: ans, touches: t.length }); T.push({ id, ball, touches: at });
  const L = at.map((x, k) => touchText(x, k)); order.push(`${id} ball=${ball}\n  ${text}\n  touches in order: ${L.join('; ')}`); const S = L.map((x) => x.replace(/^#\d+ /, '')).map((x) => [r(), x]).sort((a, b) => a[0] - b[0]).map((x) => x[1]); shuf.push(`${id} ball=${ball}\n  ${text}\n  touches, order lost: ${S.join('; ')}`); }
const w = (f, s) => fs.writeFileSync(new URL(f, import.meta.url), s); w('./hard.jsonl', D.map((d) => JSON.stringify(d)).join('\n') + '\n'); w('./hard_touches.json', JSON.stringify(T)); w('./hard_order.txt', order.join('\n') + '\n'); w('./hard_shuffled.txt', shuf.join('\n') + '\n'); w('./hard_words.txt', D.map((d) => `${d.id} ball=${d.ball}  ${d.words.join(' ')}`).join('\n') + '\n');
