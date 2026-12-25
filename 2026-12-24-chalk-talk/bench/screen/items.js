// The same 80 held-out turns as play_items.js, for a model that sees the board instead of reading a list. Writes touches.json (for render.cjs) and the words.
import fs from 'node:fs'; import { load } from '../score.js'; import { simulate } from '../gen.js';
const D = load('./heldout.jsonl'), out = D.map((d, i) => ({ id: d.id, ball: d.ball, touches: simulate(d, 1000 * i + 7, {}).touches.map(({ ref, ...t }) => t) }));
fs.writeFileSync(new URL('./touches.json', import.meta.url), JSON.stringify(out));
fs.writeFileSync(new URL('./words.txt', import.meta.url), D.map((d) => `${d.id} ball=${d.ball}  ${d.words.join(' ')}`).join('\n') + '\n');
