// Write timed words + touches as text for a model. One simulated speaker per sentence. node bench/llm_items.js heldout seed0 -> bench/llm/
import fs from 'node:fs'; import { load, goldSlots } from './score.js'; import { simulate } from './gen.js';
const f = process.argv[2] ?? 'heldout', seed0 = +(process.argv[3] ?? 7); const cond = JSON.parse(process.argv[4] ?? '{}'), tag2 = process.argv[5] ?? ''; const data = load(`./${f}.jsonl`); const A = [], B = [];
data.forEach((d, di) => { const sim = simulate(d, 1000 * di + seed0, cond), g = goldSlots(d); const ask = new Set(g.map((s) => s.w));
  const kind = g.map((s) => `${s.w}:${s.word}(${s.kinds[0]})`).join(' ');
  const pt = (p) => `(${p[0].toFixed(1)},${p[1].toFixed(1)})`;
  const T = (t, i) => t.type === 'drag' ? `#${i} drag ${pt(t.from)}->${pt(t.to)}` : `#${i} ${t.type} ${pt(t.xy)}`;
  A.push(`${d.id} ball=${d.ball}\n  words: ${d.words.map((w, i) => `${i}:${w}@${sim.heard[i].toFixed(2)}`).join(' ')}\n  touches: ${sim.touches.map((t, i) => `${T(t, i)}@${t.t.toFixed(2)}${t.t2 ? '-' + t.t2.toFixed(2) : ''}`).join(' ; ')}\n  resolve: ${kind}`);
  B.push(`${d.id} ball=${d.ball}\n  words: ${d.words.map((w, i) => `${i}:${w}`).join(' ')}\n  touches in order: ${sim.touches.map(T).join(' ; ')}\n  resolve: ${kind}`); });
fs.mkdirSync(new URL('./llm/', import.meta.url), { recursive: true });
fs.writeFileSync(new URL(`./llm/${f}${tag2}_timed.txt`, import.meta.url), A.join('\n')); fs.writeFileSync(new URL(`./llm/${f}${tag2}_order.txt`, import.meta.url), B.join('\n'));
