// What does it cost when the agent answers half a sentence? Each held-out sentence is cut before one touched "he / here / there" (seeded pick),
// the touches go to the half their word is in. Writes joined.txt (one turn), two.txt (two turns, no reply between) and half.txt (first half alone).
// CUT2=1 cuts somewhere else and writes half2.txt and so on.
// After a blind reader has answered half.txt (out_half.jsonl), `node items.js talked` writes talked.txt: first half, that reply, second half.
import fs from 'node:fs'; import { load } from '../score.js'; import { simulate, rng } from '../gen.js'; import { touchText } from '../../lib/prompt.js'; 
const at = (f) => new URL(f, import.meta.url), R = rng(process.env.CUT2 ? 78 : 77), POINT = /^(he|him|she|her|this|that|here|there|these|those)$/;
const list = (T, k = 0) => `touches in order: ${T.map((t, i) => touchText(t, i + k)).join('; ') || 'none'}`;
export const items = load('./heldout.jsonl').map((d, i) => {
  const T = simulate(d, 1000 * i + 7, {}).touches.sort((a, b) => a.t - b.t), can = d.refs.filter((r) => r.tap && r.w > 0 && POINT.test(d.words[r.w])); if (!can.length) return null;
  const c = can[Math.floor(R() * can.length)].w, wordOf = (t) => (t.ref < 0 ? null : d.refs[t.ref].w); let k = T.findIndex((t) => wordOf(t) != null && wordOf(t) >= c); if (k < 0) k = T.length;
  return { id: d.id, ball: d.ball, cut: c, a: d.words.slice(0, c).join(' '), b: d.words.slice(c).join(' '), A: T.slice(0, k), B: T.slice(k), T };
}).filter(Boolean);
if (process.argv[1]?.endsWith('items.js')) {
  const w = (f, g) => fs.writeFileSync(at(process.env.CUT2 ? f.replace('.txt', '2.txt') : f), items.map((x) => `${x.id}  ball starts with ${x.ball}\n${g(x)}`).join('\n') + '\n');
  w('joined.txt', (x) => `  user: ${x.a} ${x.b} [${list(x.T)}]`);
  w('two.txt', (x) => `  user: ${x.a} [${list(x.A)}]\n  user: ${x.b} [${list(x.B)}]`);
  w('half.txt', (x) => `  user: ${x.a} [${list(x.A)}]`);
  if (process.argv[2] === 'talked') { const H = new Map(fs.readFileSync(at(process.env.CUT2 ? 'out_half2.jsonl' : 'out_half.jsonl'), 'utf8').trim().split('\n').map(JSON.parse).map((x) => [x.id, x])); w('talked.txt', (x) => { const { steps, ask } = H.get(x.id); return `  user: ${x.a} [${list(x.A)}]\n  you: ${JSON.stringify({ steps, ask })}\n  user: ${x.b} [${list(x.B)}]`; }); }
  console.log(items.length, 'sentences');
}
